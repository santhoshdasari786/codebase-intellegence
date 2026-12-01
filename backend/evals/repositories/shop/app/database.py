from sqlalchemy import ForeignKey, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

engine = create_engine("sqlite:///shop.db")


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[bytes]


class Order(Base):
    __tablename__ = "order"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"))
    total_cents: Mapped[int]
    status: Mapped[str] = mapped_column(default="new")


def find_customer(email: str) -> Customer | None:
    with Session(engine) as session:
        return session.scalar(select(Customer).where(Customer.email == email.lower()))


def save_order(order: Order) -> Order:
    with Session(engine, expire_on_commit=False) as session:
        session.add(order)
        session.commit()
        return order
