import os
import time

import httpx

ATTEMPTS = 3


class PaymentFailed(Exception):
    """The payment service did not accept the charge."""


def charge(order_id: int, amount_cents: int) -> str:
    """Charge once per order. Server errors are retried with a growing wait."""

    url = os.environ["PAYMENT_URL"]
    headers = {"Idempotency-Key": f"order-{order_id}"}
    for attempt in range(ATTEMPTS):
        response = httpx.post(url, json={"amount": amount_cents}, headers=headers, timeout=10)
        if response.status_code < 500:
            break
        time.sleep(2**attempt)
    if response.status_code != 201:
        raise PaymentFailed(response.status_code)
    return response.json()["receipt"]
