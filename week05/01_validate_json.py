import json


REQUIRED_FIELDS = {
    "姓名": str,
    "日期": str,
    "商品": str,
    "金额": (int, float),
    "发货承诺": str,
}


def validate_answer(text: str) -> tuple[bool, str, dict | None]:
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
      '{"姓名":"张三","日期":"2026年11月20日","商品":"显示器","金额":2999,"发货承诺":"7天内发货"}',
]

for text in tests:
    ok, reason, data = validate_answer(text)
    print(f"通过={ok} | 原因={reason} | 数据={data}")