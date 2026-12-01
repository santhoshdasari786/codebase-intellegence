import os
from datetime import UTC, datetime, timedelta

import jwt

SESSION_LIFETIME = timedelta(minutes=45)


def issue_token(customer_id: int) -> str:
    """A signed session token that expires after SESSION_LIFETIME."""

    now = datetime.now(UTC)
    claims = {"sub": str(customer_id), "iat": now, "exp": now + SESSION_LIFETIME}
    return jwt.encode(claims, os.environ["SHOP_SIGNING_KEY"], algorithm="HS256")


def read_token(token: str) -> int:
    """The customer id inside a valid, unexpired token."""

    claims = jwt.decode(token, os.environ["SHOP_SIGNING_KEY"], algorithms=["HS256"])
    return int(claims["sub"])
