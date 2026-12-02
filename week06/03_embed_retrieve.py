"""W6 第三课：真 embedding 检索 —— 和字符 n-gram 版做同一批问题的对比。

前置：
  1. .env 已填 SF_API_KEY / SF_BASE_URL / EMBED_MODEL
  2. 02_vector_retrieve.py 的交互部分已包进 if __name__ == "__main__"

用法：
    python .\week06\03_embed_retrieve.py            # 只跑对比表（不花聊天 token）
    python .\week06\03_embed_retrieve.py --ask      # 对比后再交互式问答
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
load_dotenv(ROOT / ".env")

SF_KEY = (os.getenv("SF_API_KEY") or "").strip()
SF_BASE = (os.getenv("SF_BASE_URL") or "https://api.siliconflow.cn/v1").rstrip("/")
EMBED_MODEL = (os.getenv("EMBED_MODEL") or "").strip()

if not SF_KEY:
    sys.exit("❌ .env 里没有 SF_API_KEY")
if not EMBED_MODEL:
    sys.exit("❌ .env 里没有 EMBED_MODEL（跑 _probe_sf.py 确认模型名）")

H = {"Authorization": f"Bearer {SF_KEY}", "Content-Type": "application/json"}


def load_passages() -> tuple[Path, list[str]]:
    path = BASE / "faq.txt"
    text = path.read_text(encoding="utf-8-sig")
    return path, [p.strip() for p in text.split("\n\n") if p.strip()]


def embed(texts: list[str]) -> np.ndarray:
    """把多段文本转成向量矩阵（一次请求打包多段，省调用次数）。"""
    r = requests.post(
        f"{SF_BASE}/embeddings",
        headers=H,
        json={"model": EMBED_MODEL, "input": texts},
        timeout=60,
    )
    if r.status_code != 200:
        sys.exit(f"❌ embedding 调用失败 HTTP {r.status_code}: {r.text[:200]}")
    data = sorted(r.json()["data"], key=lambda d: d["index"])   # 保证顺序和输入一致
    return np.array([d["embedding"] for d in data], dtype=np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """手算余弦相似度：点积 ÷（两个向量的长度之积）。

    不做归一化也不影响排序，这里写全是为了看清"相似度"到底是什么。
    """
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def retrieve_embed(query: str, passages: list[str], matrix: np.ndarray, top_k: int = 3):
    qv = embed([query])[0]
    scored = [(cosine(qv, matrix[i]), passages[i]) for i in range(len(passages))]
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:top_k]


def retrieve_char(query: str, passages: list[str], top_k: int = 3):
    """复用 02 里的字符 n-gram 检索（需要 02 可被 import）。

    注意：如果 02 的交互部分没有包进 if __name__ == "__main__"，
    这里会卡在 input() 上——所以那一步改造是前置条件。
    """
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("char_retrieve", BASE / "02_vector_retrieve.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.retrieve(query, passages, top_k)
    except Exception as e:
        return [(-1.0, f"（无法复用 02：{type(e).__name__}: {e}）")]


# ── 主流程 ───────────────────────────────────────────────
path, passages = load_passages()
print(f"faq.txt：{len(passages)} 段，embedding 模型：{EMBED_MODEL}")

print("\n正在计算段落向量（一次请求）...")
matrix = embed(passages)
print(f"段落向量矩阵：{matrix.shape}（{matrix.shape[0]} 段 × {matrix.shape[1]} 维）")

QUESTIONS = [
    "现货付款后多久寄出？",          # 同义问法，关键在语义
    "商家什么时候把商品发出来？",
    "退货之后多久能拿到钱？",
    "商品保修多久？",                # 资料里没有 → 理想是"无命中"
    "退货运费由谁承担？",            # 有资料但没答案 → 交给生成阶段拒答
]

print("\n" + "=" * 72)
print(f"{'问题':<22}{'字符n-gram 首选':<26}{'embedding 首选':<26}")
print("=" * 72)

for q in QUESTIONS:
    char_res = retrieve_char(q, passages, top_k=1)
    emb_res = retrieve_embed(q, passages, matrix, top_k=1)

    def brief(res):
        if not res:
            return "无命中"
        s, p = res[0]
        if s < 0:
            return "（复用失败）"
        title = p.split("】")[0].replace("【", "") if "】" in p else p[:6]
        return f"{title} {s:.4f}"

    print(f"{q:<22}{brief(char_res):<26}{brief(emb_res):<26}")

print("=" * 72)
print("""
对照要点：
 1. "商品保修多久？" 这一行 —— embedding 的分数是否明显低于其它问题？
    字符 n-gram 版这里会假命中发货段，而且分数比真命中还高。
 2. 各问题的最高分差 —— embedding 的区分度通常比字符版大得多。
 3. 相似度绝对值没有统一标准，只看"同一批问题里的相对高低"。
""")

# ── 可选：交互式问答（复用聊天 CLI 生成带来源的回答）────────
if "--ask" in sys.argv:
    question = input("请输入你的问题：").strip()
    if not question:
        sys.exit("没有输入问题")
    results = retrieve_embed(question, passages, matrix, top_k=1)
    score, passage = results[0]
    print(f"\n检索命中：{passage[:40]}...（相似度 {score:.4f}）")

    prompt = f"""仅根据下面资料回答问题。
如果资料不足，请回答“资料中没有说明”，不要猜测。
请注明资料来源。

问题：{question}

资料来源：{path.name}
资料原文：
{passage}
"""
    cli = ROOT / "week07" / "01_chat_cli.py"
    subprocess.run([sys.executable, str(cli), "--temperature", "0", "--ask", prompt])
