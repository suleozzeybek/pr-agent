from cart import average, total


def test_total_without_discount():
    assert total([10, 20]) == 30


def test_total_with_discount():
    assert total([100, 100], discount_percent=10) == 180


def test_average_empty_cart():
    assert average([]) == 0
