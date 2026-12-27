"""Strict input shapes for every tool. Unknown fields are rejected."""
from pydantic import BaseModel, ConfigDict, Field

ORDER_ID = r"^[A-Z][0-9]{4}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Strict):
    pass


class OrderArgs(_Strict):
    order_id: str = Field(pattern=ORDER_ID)


class RefundArgs(_Strict):
    order_id: str = Field(pattern=ORDER_ID)
    amount: float = Field(gt=0, le=10000)
    reason: str = Field(min_length=3, max_length=300)


class ReasonArgs(_Strict):
    order_id: str = Field(pattern=ORDER_ID)
    reason: str = Field(min_length=3, max_length=300)


class EscalateArgs(_Strict):
    ticket_id: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=3, max_length=300)
