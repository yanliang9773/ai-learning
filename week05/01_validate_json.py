import json


REQUIRED_FIELDS = {
    "姓名": str,
    "日期": str,
    "商品": str,
    "金额": (int, float),
    "发货承诺": (str, type(None)),
}


def validate_answer(
    text: str, expected: dict | None = None
) -> tuple[bool, str, dict | None]:
    """验证模型输出是否是合格的结构化结果。"""

    # 第一步：尝试解析 JSON
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False, "不是合法 JSON", None

    # 第二步：确认最外层是对象
    if not isinstance(data, dict):
        return False, "JSON 最外层不是对象", None

    # 第三步：检查字段是否齐全
    missing = [field for field in REQUIRED_FIELDS if field not in data]
    if missing:
        return False, f"缺少字段：{missing}", data

    # 第四步：检查字段类型
    for field, expected_type in REQUIRED_FIELDS.items():
        if not isinstance(data[field], expected_type):
            return False, f"字段「{field}」类型错误", data

    if expected is not None:
        for field, expected_value in expected.items():
            if data[field] != expected_value:
                return False, (
                    f"字段「{field}」内容错误："
                    f"预期 {expected_value!r}，实际 {data[field]!r}"
                ), data
            
    return True, "通过", data


tests = [
    '{"姓名":"张三","日期":"2026年11月20日","商品":"显示器","金额":2999,"发货承诺":"7天内发货"}',
    '好的，结果如下：{"姓名":"张三"}',
    '{"姓名":"张三","日期":"2026年11月20日","商品":"显示器","金额":"2999","发货承诺":"7天内发货"}',
    '''{
        "姓名": "张三",
        "日期": "2026年11月20日",
        "商品": "显示器",
        "金额": "2999元",
        "发货承诺": "7天内发货"
      }''',
      '{"姓名":"王五","日期":"2026年11月21日","商品":"鼠标","金额":89.90,"发货承诺":"2天内发货"}',
      '{"姓名":"赵六","日期":"2026年11月22日","商品":"键盘","金额":199,"发货承诺":null}',
]

for text in tests:
    ok, reason, data = validate_answer(text)
    print(f"通过={ok} | 原因={reason} | 数据={data}")


expected_zhang = {
    "姓名": "张三",
    "日期": "2026年11月20日",
    "商品": "显示器",
    "金额": 2999,
    "发货承诺": "7天内发货",
}

expected_wang = {
    "姓名": "王五",
    "日期": "2026年11月21日",
    "商品": "鼠标",
    "金额": 89.90,
    "发货承诺": "2天内发货",
}

expected_zhao = {
    "姓名": "赵六",
    "日期": "2026年11月22日",
    "商品": "键盘",
    "金额": 199,
    "发货承诺": None,
}

wrong_answer = {**expected_zhang, "金额": 199}
ok, reason, _ = validate_answer(json.dumps(wrong_answer), expected_zhang)
print(ok, reason)


from pathlib import Path

answers_dir = Path(__file__).resolve().parent / "answers"
cases = {
    "zhang": expected_zhang,
    "wang": expected_wang,
    "zhao": expected_zhao,
}
passed = {"A": 0, "B": 0}

for case_id, expected in cases.items():
    for version in ("A", "B"):
        path = answers_dir / f"{case_id}_{version}.txt"
        text = path.read_text(encoding="utf-8-sig")
        ok, reason, _ = validate_answer(text, expected)

        if ok:
            passed[version] += 1
        print(f"{case_id} / {version}: {reason}")

for version, count in passed.items():
    print(f"Prompt {version}: {count}/{len(cases)} 通过")