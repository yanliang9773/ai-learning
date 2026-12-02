"""W6 第四课：rerank —— 在检索和生成之间加一道「资料到底能不能用」的判断。

为什么需要它：
  向量检索是「bi-encoder」——问题和资料各自编码成向量，最后算一次点积。
  快，但粗：它只能判断「语义像不像」，判断不了「资料里到底有没有答案」。
  所以「商品保修多久」会命中退款段（0.56），因为都属售后话题。

  rerank 是「先召回、再精排」的第二阶段：
    ① 召回：向量检索取 top-k 候选（快，允许不精准）
    ② 精排：把问题和每一段资料放一起交给模型读，逐段判断能不能回答（慢，但准）
    ③ 只把判「能」的段落交给生成模型

本脚本同时做两件事：
  · 跑 rerank 流程
  · 用带标准答案的小评估集，量化「无 rerank / 有 rerank」的命中率

用法：
    python .\week06\04_rerank.py           # 对比表 + 命中率（会调用若干次聊天模型）
    python .\week06\04_rerank.py --ask     # 额外做一次交互式问答
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv
from openai import OpenAI

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
load_dotenv(ROOT / ".env")

SF_KEY = (os.getenv("SF_API_KEY") or "").strip()
SF_BASE = (os.getenv("SF_BASE_URL") or "https://api.siliconflow.cn/v1").rstrip("/")
EMBED_MODEL = (os.getenv("EMBED_MODEL") or "").strip()
CHAT_MODEL = os.getenv("MODEL_NAME")

if not SF_KEY or not EMBED_MODEL:
    sys.exit("❌ .env 缺 SF_API_KEY 或 EMBED_MODEL")
if not os.getenv("OPENAI_API_KEY"):
    sys.exit("❌ .env 缺 OPENAI_API_KEY（rerank 判断要用聊天模型）")

chat = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=os.getenv("OPENAI_BASE_URL"))
EMB_HEADERS = {"Authorization": f"Bearer {SF_KEY}", "Content-Type": "application/json"}


# ── 第一部分：召回（和 03 相同的向量检索）────────────────
def load_passages() -> tuple[Path, list[str]]:
    path = BASE / "faq.txt"
    text = path.read_text(encoding="utf-8-sig")
    return path, [p.strip() for p in text.split("\n\n") if p.strip()]


def embed(texts: list[str]) -> np.ndarray:
    r = requests.post(f"{SF_BASE}/embeddings", headers=EMB_HEADERS,
                      json={"model": EMBED_MODEL, "input": texts}, timeout=60)
    if r.status_code != 200:
        sys.exit(f"❌ embedding 失败 HTTP {r.status_code}: {r.text[:200]}")
    data = sorted(r.json()["data"], key=lambda d: d["index"])
    return np.array([d["embedding"] for d in data], dtype=np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def retrieve_embed(query: str, passages: list[str], matrix: np.ndarray, top_k: int = 3):
    """召回阶段：按向量相似度取前 top_k 段。"""
    qv = embed([query])[0]
    scored = [(cosine(qv, matrix[i]), passages[i]) for i in range(len(passages))]
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:top_k]


# ── 第二部分：精排（本课新增的核心）─────────────────────
def judge(question: str, passage: str) -> bool:
    """问模型：这段资料能不能回答这个问题？

    prompt 设计要点（这就是 rerank 的全部手艺）：
      · 任务极窄：只判断，不要它回答
      · 输出极简：只要一个字，便于程序解析
      · 默认从严：「只有资料里明确包含答案才输出能」——宁可漏，不可编
      · temperature=0：判断任务不需要创造性
    """
    '''
    prompt = f"""判断下面这段资料能否回答给定的问题。
只输出一个字：「能」或「否」，不要任何解释。
只有资料里明确包含答案时才输出「能」；只是话题相关但没给出答案，输出「否」。

问题：{question}
资料：{passage}"""
    '''
    prompt = f"""判断下面这段资料是否包含回答问题所需的信息。
只要资料里有能用来回答问题的内容（表述不必和问题完全对应），就输出「能」。
如果资料只是话题相近、但没提供任何可用于回答的信息，输出「否」。
只输出一个字：「能」或「否」，不要解释。

问题：{question}
资料：{passage}"""
    
    r = chat.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=4,
    )
    out = (r.choices[0].message.content or "").strip()
    return out.startswith("能")


def rerank(question: str, candidates: list[tuple[float, str]]) -> tuple[list, list]:
    """精排阶段：逐段判断，返回 (保留的段落, 判断明细)。

    注意判断是「逐段一次调用」——简单、可解释，但候选多时调用次数会涨。
    真实系统会用专门的 reranker 模型（一次算完所有候选）；也
    可以把多段打包成一次请求让模型给编号——留作练习。
    """
    kept, detail = [], []
    for score, passage in candidates:
        ok = judge(question, passage)
        detail.append((title_of(passage), score, ok))
        if ok:
            kept.append((score, passage))
    return kept, detail


def title_of(passage: str) -> str:
    return passage.split("】")[0].replace("【", "") if "】" in passage else passage[:4]


# ── 第三部分：小评估集（这才能算出「命中率」）────────────
EXPECTED = {
    "现货付款后多久寄出？": {"段": "发货", "可答": True},
    "商家什么时候把商品发出来？": {"段": "发货", "可答": True},
    "退货之后多久能拿到钱？": {"段": "退款", "可答": True},
    "商品保修多久？": {"段": None, "可答": False},
    "退货运费由谁承担？": {"段": "退款", "可答": False},   # 话题相关，但没答案
}


def final_ok(kept: list, expected: dict) -> bool:
    """最终交付的资料是否合适。
    可答=True  → 必须保留且含期望段落（否则模型答不了）
    可答=False → 必须为空（否则模型可能编）
    """
    titles = [title_of(p) for _, p in kept]
    if expected["可答"]:
        return expected["段"] in titles
    return len(titles) == 0


def hit(actual_title: str | None, expected: dict) -> bool:
    want = expected["段"]
    if want is None:
        return actual_title is None
    return actual_title == want


def main() -> None:
    path, passages = load_passages()
    print(f"faq.txt {len(passages)} 段 ｜ embedding: {EMBED_MODEL} ｜ 判断模型: {CHAT_MODEL}")
    matrix = embed(passages)

    print("\n" + "=" * 96)
    print(f"{'问题':<22}{'无rerank 首选':<20}{'有rerank 保留':<20}{'判断明细':<30}")
    print("=" * 96)

    n_plain = n_rerank = 0
    for q, expected in EXPECTED.items():
        # 无 rerank：不过滤，等于把向量第 1 名直接交给生成模型
        kept_plain = retrieve_embed(q, passages, matrix, top_k=1)
        t1 = title_of(kept_plain[0][1])
        n_plain += final_ok(kept_plain, expected)

        # 有 rerank：召回 3 段 → 逐段判断 → 保留判「能」的
        cands = retrieve_embed(q, passages, matrix, top_k=3)
        kept, detail = rerank(q, cands)
        t2 = title_of(kept[0][1]) if kept else None
        n_rerank += final_ok(kept, expected)

        detail_str = " ".join(f"{n}:{'能' if ok else '否'}" for n, _, ok in detail)
        print(f"{q:<22}{t1:<20}{(t2 or '（无资料）'):<20}{detail_str:<30}")

    print("=" * 96)
    total = len(EXPECTED)
    print(f"检索层命中率：无 rerank {n_plain}/{total}  ｜  有 rerank {n_rerank}/{total}")
    print("""
判读：
 · "商品保修多久"这一行 —— 无 rerank 会给出发货段（假命中）；有 rerank 应变成（无资料）。
 · 命中率的差距，就是 rerank 这一层的价值，用数字说话。
 · 注意"退货运费由谁承担"：rerank 只能保证「这段话和问题有关」，
   保证不了「这段话里有答案」——那仍是生成层要兜的事。
""")

    if "--ask" in sys.argv:
        q = input("请输入你的问题：").strip()
        if not q:
            return
        cands = retrieve_embed(q, passages, matrix, top_k=3)
        kept, detail = rerank(q, cands)
        print("\n判断明细：")
        for name, score, ok in detail:
            print(f"  {name:<8} {score:.4f}  {'能' if ok else '否'}")

        if not kept:
            print("\n⛔ 精排判定：没有资料能回答这个问题 → 不调用生成模型")
            return

        context = "\n\n".join(p for _, p in kept)
        prompt = f"""仅根据下面资料回答问题。
如果资料不足，请回答「资料中没有说明」，不要猜测。
请注明资料来源。

问题：{q}

资料来源：{path.name}
资料原文：
{context}
"""
        
        r = chat.chat.completions.create(
            model=CHAT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        print("\nAI >", r.choices[0].message.content)


if __name__ == "__main__":
    main()
