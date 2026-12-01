from app.pricing import Line, order_total


def test_small_orders_pay_shipping() -> None:
    assert order_total([Line("a", 1, 100)]) == 595
