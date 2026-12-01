from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.database import Order, save_order
from app.payments import PaymentFailed, charge
from app.pricing import Line, order_total
from app.tokens import read_token

router = APIRouter()


class Item(BaseModel):
    sku: str
    quantity: int = Field(gt=0, le=99)
    unit_cents: int = Field(ge=0)


class Basket(BaseModel):
    items: list[Item]


@router.post("/", status_code=201)
def place_order(basket: Basket, authorization: str = Header()) -> dict[str, int | str]:
    customer = read_token(authorization.removeprefix("Bearer "))
    if not basket.items:
        raise HTTPException(422, "The basket is empty.")
    total = order_total([Line(i.sku, i.quantity, i.unit_cents) for i in basket.items])
    order = save_order(Order(customer_id=customer, total_cents=total))
    try:
        receipt = charge(order.id, total)
    except PaymentFailed as error:
        order.status = "payment_failed"
        save_order(order)
        raise HTTPException(402, "Payment failed.") from error
    order.status = "paid"
    save_order(order)
    return {"order_id": order.id, "receipt": receipt}
