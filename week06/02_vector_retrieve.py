from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def load_passages() -> tuple[Path, list[str]]:
    path = Path(__file__).with_name("faq.txt")
    text = path.read_text(encoding="utf-8-sig")
    passages = [part.strip() for part in text.split("\n\n") if part.strip()]
    return path, passages


def retrieve(query: str, passages: list[str], top_k: int = 2):
    vectorizer = TfidfVectorizer(
        token_pattern=r"(?u)\b\w+\b",
        analyzer="char",
        ngram_range=(2, 4),
    )

    # 第一行是用户问题，后面几行是资料段落
    documents = [query] + passages

    # 转换成向量矩阵
    matrix = vectorizer.fit_transform(documents)

    # 问题向量 vs 每个段落向量
    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()

    ranked = sorted(
        enumerate(scores),
        key=lambda item: item[1],
        reverse=True,
    )

    return [
        (score, passages[index])
        for index, score in ranked[:top_k]
        if score > 0
    ]


path, passages = load_passages()

questions = [
    "现货付款后多久寄出？",
    "商家什么时候把商品发出来？",
    "退货之后多久能拿到钱？",
    "商品保修多久？",
]

for question in questions:
    print(f"\n问题：{question}")
    results = retrieve(question, passages, top_k=2)

    if not results:
        print("没有找到相关资料")
        continue

    for score, passage in results:
        print(f"相似度：{score:.4f}")
        print(f"来源：{path.name}")
        print(passage)