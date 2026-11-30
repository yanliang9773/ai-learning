from pathlib import Path


def retrieve(keywords: list[str]) -> tuple[str, str] | None:
    path = Path(__file__).with_name("faq.txt")
    text = path.read_text(encoding="utf-8-sig")
    passages = [part.strip() for part in text.split("\n\n") if part.strip()]

    ranked = []
    for passage in passages:
        score = sum(word in passage for word in keywords)
        if score > 0:
            ranked.append((score, passage))

    ranked.sort(key=lambda item: item[0], reverse=True)

    if not ranked:
        return None

    _, passage = ranked[0]
    return path.name, passage

import subprocess
import sys

question = input("请输入你的问题：").strip()
if not question:
    raise SystemExit("没有输入问题，本次不查询。")

keywords = []

if any(word in question for word in ("退货", "退款")):
    keywords.append("退款")

if any(word in question for word in ("发货", "寄出", "发出")):
    keywords.append("发货")

if any(word in question for word in ("发票", "开票")):
    keywords.append("发票")

if any(word in question for word in ("配送", "配送范围", "送到哪里")):
    keywords.append("配送")

if not keywords:
    print("暂时无法识别问题中的主题关键词，本次不调用模型。")
    raise SystemExit(0)

result = retrieve(keywords)

print("问题：", question)
print("检索关键词：", keywords)
print("检索结果：", result)

if result is None:
    print(f"未找到相关资料，关键词={keywords}，本次不调用模型。")
else:
    source, passage = result

    prompt = f"""仅根据下方资料回答问题。资料不足时，回答「资料中没有说明」，不要猜测。
能回答时，注明来源文件和段落标题。

问题：{question}
资料来源：{source}
资料原文：{passage}
"""

    cli = Path(__file__).resolve().parent.parent / "week07" / "01_chat_cli.py"
    subprocess.run([sys.executable, str(cli), "--temperature", "0", "--ask", prompt])