from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    type: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=255)
    category_id: int | None = None


class TransactionOut(BaseModel):
    id: int
    type: str
    amount: Decimal
    category: str | None
    note: str | None
    created_at: datetime


class BalanceOut(BaseModel):
    currency: str
    income: Decimal
    expense: Decimal
    balance: Decimal


class CategoryTotalOut(BaseModel):
    category: str
    total: Decimal


class MonthlySummaryOut(BaseModel):
    year: int
    month: int
    currency: str
    income: Decimal
    expense: Decimal
    balance: Decimal
    expense_by_category: list[CategoryTotalOut]