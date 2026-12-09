from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field


class CategoryOut(BaseModel):
    id: int
    name: str
    type: Literal["income", "expense"]


class CategoriesOut(BaseModel):
    expense: list[CategoryOut]
    income: list[CategoryOut]


class TransactionCreate(BaseModel):
    type: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=255)
    category_id: int | None = None


class TransactionUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    category_id: int | None = None
    note: str | None = Field(default=None, max_length=255)


class TransactionOut(BaseModel):
    id: int
    type: str
    amount: Decimal
    category_id: int | None = None
    category: str | None
    note: str | None
    created_at: datetime


class BalanceOut(BaseModel):
    currency: str
    income: Decimal
    expense: Decimal
    balance: Decimal
    monthly_budget: Decimal | None = None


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
    monthly_budget: Decimal | None = None
    budget_percent: float | None = None
    expense_by_category: list[CategoryTotalOut]


class UserSettingsUpdate(BaseModel):
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    monthly_budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class UserSettingsOut(BaseModel):
    telegram_id: int
    currency: str
    monthly_budget: Decimal | None
