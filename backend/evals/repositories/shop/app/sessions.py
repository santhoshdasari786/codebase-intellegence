from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.database import find_customer
from app.passwords import verify_password
from app.throttle import LoginThrottle
from app.tokens import issue_token

router = APIRouter()
throttle = LoginThrottle()


class SignIn(BaseModel):
    email: str
    password: str


@router.post("/")
def sign_in(body: SignIn) -> dict[str, str]:
    if not throttle.allowed(body.email):
        raise HTTPException(429, "Too many attempts. Try again later.")
    customer = find_customer(body.email)
    if customer is None or not verify_password(body.password, customer.password_hash):
        throttle.record_failure(body.email)
        raise HTTPException(401, "Wrong email or password.")
    return {"token": issue_token(customer.id)}
