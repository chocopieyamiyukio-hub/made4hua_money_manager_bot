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
    lang: Literal["my", "en"] = "my"
    income: Decimal
    expense: Decimal
    savings: Decimal = Decimal("0.00")
    balance: Decimal
    monthly_budget: Decimal | None = None


class CategoryTotalOut(BaseModel):
    category: str
    total: Decimal


class DailyCashflowOut(BaseModel):
    date: str
    weekday: int
    income: Decimal
    expense: Decimal


class MonthlySummaryOut(BaseModel):
    year: int
    month: int
    period: Literal["month", "all"] = "month"
    currency: str
    income: Decimal
    expense: Decimal
    savings: Decimal = Decimal("0.00")
    balance: Decimal
    monthly_budget: Decimal | None = None
    budget_percent: float | None = None
    expense_by_category: list[CategoryTotalOut]
    weekly_cashflow: list[DailyCashflowOut] = []


class CategoryBudgetItemOut(BaseModel):
    category_id: int
    category: str
    spent: Decimal
    monthly_limit: Decimal | None = None
    percent: float | None = None


class BudgetsOverviewOut(BaseModel):
    year: int
    month: int
    currency: str
    total_spent: Decimal
    monthly_budget: Decimal | None = None
    explicit_monthly_budget: Decimal | None = None
    budget_percent: float | None = None
    categories: list[CategoryBudgetItemOut]


class CategoryBudgetUpdate(BaseModel):
    monthly_limit: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class UserSettingsUpdate(BaseModel):
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    monthly_budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    lang: Literal["my", "en"] | None = None


class UserSettingsOut(BaseModel):
    telegram_id: int
    currency: str
    monthly_budget: Decimal | None
    lang: Literal["my", "en"] = "my"


class SavingsGoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    target_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    initial_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class SavingsGoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    target_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class SavingsEntryCreate(BaseModel):
    action: Literal["deposit", "withdraw"] = "deposit"
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=255)


class SavingsGoalOut(BaseModel):
    id: int
    name: str
    saved_amount: Decimal
    target_amount: Decimal | None = None
    percent: float | None = None
    remaining_amount: Decimal | None = None
    created_at: datetime


class SavingsEntryOut(BaseModel):
    id: int
    goal_id: int
    goal_name: str
    action: Literal["deposit", "withdraw"]
    amount: Decimal
    note: str | None = None
    created_at: datetime


class SavingsOverviewOut(BaseModel):
    currency: str
    spendable_balance: Decimal
    total_saved: Decimal
    total_target: Decimal | None = None
    overall_percent: float | None = None
    goals: list[SavingsGoalOut] = []
    recent_entries: list[SavingsEntryOut] = []
