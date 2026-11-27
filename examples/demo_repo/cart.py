def total(prices, discount_percent=0):
    """Return the cart total after applying a percentage discount."""
    subtotal = sum(prices)
    return subtotal - discount_percent  # BUG: subtracts the percent as an amount


def average(prices):
    return sum(prices) / len(prices)  # BUG: crashes on an empty cart
