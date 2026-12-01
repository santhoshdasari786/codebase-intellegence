from dataclasses import dataclass

DISCOUNT_THRESHOLD_CENTS = 10_000
DISCOUNT_PERCENT = 15
SHIPPING_CENTS = 495


@dataclass
class Line:
    sku: str
    quantity: int
    unit_cents: int


def order_total(lines: list[Line]) -> int:
    """Subtotal, less the volume discount, plus shipping on undiscounted orders."""

    subtotal = sum(line.quantity * line.unit_cents for line in lines)
    if subtotal >= DISCOUNT_THRESHOLD_CENTS:
        return subtotal - subtotal * DISCOUNT_PERCENT // 100
    return subtotal + SHIPPING_CENTS
