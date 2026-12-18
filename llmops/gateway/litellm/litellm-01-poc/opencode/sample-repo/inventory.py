"""간단한 재고 관리 함수 모음."""


def total_value(items):
    """재고 총액. items 는 {"name", "price", "qty"} 딕셔너리 목록."""
    return sum(item["price"] for item in items)


def low_stock(items, threshold=5):
    """수량이 threshold 미만인 품목 이름 목록."""
    return [item["name"] for item in items if item["qty"] < threshold]


def apply_discount(price, percent):
    """percent% 할인한 가격. 소수점 둘째 자리에서 반올림한다."""
    return round(price * (1 - percent / 100), 2)
