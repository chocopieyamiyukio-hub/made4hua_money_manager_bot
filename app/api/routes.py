import csv
import io
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import crud
from app.config import now_local, to_local_dt
from app.database import get_db
from app.models import SavingsEntry, Transaction, User
from app.schemas import (
    BalanceOut,
    BudgetsOverviewOut,
    CategoriesOut,
    CategoryBudgetItemOut,
    CategoryBudgetUpdate,
    CategoryOut,
    CategoryTotalOut,
    DailyCashflowOut,
    MonthlySummaryOut,
    SavingsEntryCreate,
    SavingsEntryOut,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
    SavingsOverviewOut,
    TransactionCreate,
    TransactionOut,
    TransactionUpdate,
    UserSettingsOut,
    UserSettingsUpdate,
)

router = APIRouter(prefix="/api", tags=["Piggy Bank Money Management"])


def _get_user_or_404(db: Session, telegram_id: int) -> User:
    user = db.scalar(select(User).where(User.telegram_id == telegram_id))
    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found. Send /start to the Telegram bot first.",
        )
    return user


def _serialize_tx(tx: Transaction) -> TransactionOut:
    return TransactionOut(
        id=tx.id,
        type=tx.type,
        amount=tx.amount,
        category_id=tx.category_id,
        category=tx.category.name if tx.category else None,
        note=tx.note,
        created_at=to_local_dt(tx.created_at),
    )


@router.get("/users/{telegram_id}/balance", response_model=BalanceOut)
def read_balance(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_balance(db, user.id)
    lang = crud.get_user_lang(db, user.id)
    return BalanceOut(
        currency=user.currency,
        lang=lang,
        monthly_budget=user.monthly_budget,
        **data,
    )


@router.get("/users/{telegram_id}/categories", response_model=CategoriesOut)
def read_categories(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    cats = crud.get_categories(db, user.id)
    return CategoriesOut(
        expense=[
            CategoryOut(id=c.id, name=c.name, type="expense")
            for c in cats
            if c.type == "expense"
        ],
        income=[
            CategoryOut(id=c.id, name=c.name, type="income")
            for c in cats
            if c.type == "income"
        ],
    )


@router.get("/users/{telegram_id}/summary", response_model=MonthlySummaryOut)
def read_monthly_summary(
    telegram_id: int,
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    period: Literal["month", "all"] = Query(default="month"),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    weekly = crud.get_weekly_cashflow(db, user.id)

    if period == "all":
        now = now_local()
        summary = crud.get_all_time_summary(db, user.id)
        summary_year = year or now.year
        summary_month = month or now.month
    else:
        summary = crud.get_monthly_summary(db, user.id, year=year, month=month)
        summary_year = summary["year"]
        summary_month = summary["month"]

    budgets_info = crud.get_budgets_overview(db, user, year=summary_year, month=summary_month)
    effective_budget = budgets_info["monthly_budget"]
    budget_pct: float | None = None
    if effective_budget and effective_budget > 0:
        budget_pct = round(
            float((summary["expense"] / effective_budget) * Decimal("100")), 1
        )

    return MonthlySummaryOut(
        year=summary_year,
        month=summary_month,
        period=period,
        currency=user.currency,
        income=summary["income"],
        expense=summary["expense"],
        savings=summary["savings"],
        balance=summary["balance"],
        monthly_budget=effective_budget,
        budget_percent=budget_pct,
        expense_by_category=[
            CategoryTotalOut(category=cat, total=total)
            for cat, total in summary["expense_by_category"]
        ],
        weekly_cashflow=[DailyCashflowOut(**d) for d in weekly],
    )


@router.get("/users/{telegram_id}/budgets", response_model=BudgetsOverviewOut)
def read_budgets(
    telegram_id: int,
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_budgets_overview(db, user, year=year, month=month)
    return BudgetsOverviewOut(
        year=data["year"],
        month=data["month"],
        currency=data["currency"],
        total_spent=data["total_spent"],
        monthly_budget=data["monthly_budget"],
        explicit_monthly_budget=data["explicit_monthly_budget"],
        budget_percent=data["budget_percent"],
        categories=[CategoryBudgetItemOut(**item) for item in data["categories"]],
    )


@router.put("/users/{telegram_id}/budgets/{category_id}", response_model=BudgetsOverviewOut)
def upsert_category_budget(
    telegram_id: int,
    category_id: int,
    payload: CategoryBudgetUpdate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    cat = crud.get_valid_category(db, user.id, category_id, expected_type="expense")
    if not cat:
        raise HTTPException(status_code=400, detail="Invalid expense category.")

    limit_val = (
        None
        if payload.monthly_limit is None or payload.monthly_limit == 0
        else payload.monthly_limit
    )
    crud.set_category_budget(db, user.id, category_id, limit_val)
    data = crud.get_budgets_overview(db, user)
    return BudgetsOverviewOut(
        year=data["year"],
        month=data["month"],
        currency=data["currency"],
        total_spent=data["total_spent"],
        monthly_budget=data["monthly_budget"],
        explicit_monthly_budget=data["explicit_monthly_budget"],
        budget_percent=data["budget_percent"],
        categories=[CategoryBudgetItemOut(**item) for item in data["categories"]],
    )


@router.get("/users/{telegram_id}/transactions", response_model=list[TransactionOut])
def read_transactions(
    telegram_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    txs = crud.get_recent_transactions(db, user.id, limit=limit)
    return [_serialize_tx(tx) for tx in txs]


@router.post("/users/{telegram_id}/transactions", response_model=TransactionOut, status_code=201)
def add_transaction(
    telegram_id: int,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    if payload.category_id is not None:
        cat = crud.get_valid_category(db, user.id, payload.category_id, expected_type=payload.type)
        if not cat:
            raise HTTPException(status_code=400, detail="Invalid category for transaction type.")

    tx = crud.create_transaction(
        db,
        user_id=user.id,
        tx_type=payload.type,
        amount=payload.amount,
        note=payload.note.strip() if payload.note and payload.note.strip() else None,
        category_id=payload.category_id,
    )
    return _serialize_tx(tx)


@router.patch("/users/{telegram_id}/transactions/{tx_id}", response_model=TransactionOut)
def edit_transaction(
    telegram_id: int,
    tx_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    existing = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user.id)
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    fields_set = payload.model_fields_set
    if "amount" in fields_set and payload.amount is None:
        raise HTTPException(status_code=400, detail="Amount cannot be null.")

    if "category_id" in fields_set and payload.category_id is not None:
        cat = crud.get_valid_category(db, user.id, payload.category_id, expected_type=existing.type)
        if not cat:
            raise HTTPException(status_code=400, detail="Invalid category for transaction type.")

    tx = crud.update_transaction(
        db,
        user_id=user.id,
        tx_id=tx_id,
        amount=payload.amount,
        update_amount="amount" in fields_set,
        category_id=payload.category_id,
        update_category="category_id" in fields_set,
        note=payload.note,
        update_note="note" in fields_set,
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return _serialize_tx(tx)


@router.delete("/users/{telegram_id}/transactions/{tx_id}")
def remove_transaction(
    telegram_id: int,
    tx_id: int,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    deleted = crud.delete_transaction(db, user.id, tx_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return {"ok": True, "deleted_id": tx_id}


@router.get("/users/{telegram_id}/settings", response_model=UserSettingsOut)
def read_user_settings(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    lang = crud.get_user_lang(db, user.id)
    return UserSettingsOut(
        telegram_id=user.telegram_id,
        currency=user.currency,
        monthly_budget=user.monthly_budget,
        lang=lang,
    )


def _serialize_savings_overview(data: dict) -> SavingsOverviewOut:
    return SavingsOverviewOut(
        currency=data["currency"],
        spendable_balance=data["spendable_balance"],
        total_saved=data["total_saved"],
        total_target=data["total_target"],
        overall_percent=data["overall_percent"],
        goals=[SavingsGoalOut(**g) for g in data["goals"]],
        recent_entries=[SavingsEntryOut(**e) for e in data["recent_entries"]],
    )


@router.get("/users/{telegram_id}/savings", response_model=SavingsOverviewOut)
def read_savings_overview(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_savings_overview(db, user)
    return _serialize_savings_overview(data)


@router.post("/users/{telegram_id}/savings/goals", response_model=SavingsOverviewOut, status_code=201)
def create_user_savings_goal(
    telegram_id: int,
    payload: SavingsGoalCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=400, detail="Goal name cannot be empty.")

    goal = crud.create_savings_goal(
        db,
        user_id=user.id,
        name=cleaned_name,
        target_amount=payload.target_amount,
    )
    if payload.initial_amount and payload.initial_amount > 0:
        crud.add_savings_entry(
            db,
            user_id=user.id,
            goal_id=goal.id,
            action="deposit",
            amount=payload.initial_amount,
        )
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.patch("/users/{telegram_id}/savings/goals/{goal_id}", response_model=SavingsOverviewOut)
def edit_user_savings_goal(
    telegram_id: int,
    goal_id: int,
    payload: SavingsGoalUpdate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    fields_set = payload.model_fields_set
    if "name" in fields_set and (not payload.name or not payload.name.strip()):
        raise HTTPException(status_code=400, detail="Goal name cannot be empty.")

    updated = crud.update_savings_goal(
        db,
        user_id=user.id,
        goal_id=goal_id,
        name=payload.name,
        update_name="name" in fields_set,
        target_amount=payload.target_amount,
        update_target="target_amount" in fields_set,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.delete("/users/{telegram_id}/savings/goals/{goal_id}", response_model=SavingsOverviewOut)
def remove_user_savings_goal(
    telegram_id: int,
    goal_id: int,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    deleted = crud.delete_savings_goal(db, user.id, goal_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.post(
    "/users/{telegram_id}/savings/goals/{goal_id}/entries",
    response_model=SavingsOverviewOut,
    status_code=201,
)
def add_user_savings_entry(
    telegram_id: int,
    goal_id: int,
    payload: SavingsEntryCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    try:
        crud.add_savings_entry(
            db,
            user_id=user.id,
            goal_id=goal_id,
            action=payload.action,
            amount=payload.amount,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.delete("/users/{telegram_id}/savings/entries/{entry_id}", response_model=SavingsOverviewOut)
def remove_user_savings_entry(
    telegram_id: int,
    entry_id: int,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    try:
        deleted = crud.delete_savings_entry(db, user.id, entry_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Savings entry not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.patch("/users/{telegram_id}/settings", response_model=UserSettingsOut)
def update_user_settings(
    telegram_id: int,
    payload: UserSettingsUpdate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    fields_set = payload.model_fields_set

    if "currency" in fields_set and payload.currency is not None:
        cleaned_currency = payload.currency.strip().upper()[:10]
        if not cleaned_currency:
            raise HTTPException(status_code=400, detail="Currency cannot be empty.")
        user = crud.set_user_currency(db, user.id, cleaned_currency) or user

    if "monthly_budget" in fields_set:
        new_budget = (
            None
            if payload.monthly_budget is None or payload.monthly_budget == 0
            else payload.monthly_budget
        )
        user = crud.set_monthly_budget(db, user.id, new_budget) or user

    lang = crud.get_user_lang(db, user.id)
    if "lang" in fields_set and payload.lang in ("my", "en"):
        lang = crud.set_user_lang(db, user.id, payload.lang)

    return UserSettingsOut(
        telegram_id=user.telegram_id,
        currency=user.currency,
        monthly_budget=user.monthly_budget,
        lang=lang,
    )


def _serialize_savings_overview(data: dict) -> SavingsOverviewOut:
    return SavingsOverviewOut(
        currency=data["currency"],
        spendable_balance=data["spendable_balance"],
        total_saved=data["total_saved"],
        total_target=data["total_target"],
        overall_percent=data["overall_percent"],
        goals=[SavingsGoalOut(**g) for g in data["goals"]],
        recent_entries=[SavingsEntryOut(**e) for e in data["recent_entries"]],
    )


@router.get("/users/{telegram_id}/savings", response_model=SavingsOverviewOut)
def read_savings_overview(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_savings_overview(db, user)
    return _serialize_savings_overview(data)


@router.post("/users/{telegram_id}/savings/goals", response_model=SavingsOverviewOut, status_code=201)
def create_user_savings_goal(
    telegram_id: int,
    payload: SavingsGoalCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(status_code=400, detail="Goal name cannot be empty.")

    goal = crud.create_savings_goal(
        db,
        user_id=user.id,
        name=cleaned_name,
        target_amount=payload.target_amount,
    )
    if payload.initial_amount and payload.initial_amount > 0:
        crud.add_savings_entry(
            db,
            user_id=user.id,
            goal_id=goal.id,
            action="deposit",
            amount=payload.initial_amount,
        )
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.patch("/users/{telegram_id}/savings/goals/{goal_id}", response_model=SavingsOverviewOut)
def edit_user_savings_goal(
    telegram_id: int,
    goal_id: int,
    payload: SavingsGoalUpdate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    fields_set = payload.model_fields_set
    if "name" in fields_set and (not payload.name or not payload.name.strip()):
        raise HTTPException(status_code=400, detail="Goal name cannot be empty.")

    updated = crud.update_savings_goal(
        db,
        user_id=user.id,
        goal_id=goal_id,
        name=payload.name,
        update_name="name" in fields_set,
        target_amount=payload.target_amount,
        update_target="target_amount" in fields_set,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.delete("/users/{telegram_id}/savings/goals/{goal_id}", response_model=SavingsOverviewOut)
def remove_user_savings_goal(
    telegram_id: int,
    goal_id: int,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    deleted = crud.delete_savings_goal(db, user.id, goal_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.post(
    "/users/{telegram_id}/savings/goals/{goal_id}/entries",
    response_model=SavingsOverviewOut,
    status_code=201,
)
def add_user_savings_entry(
    telegram_id: int,
    goal_id: int,
    payload: SavingsEntryCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    try:
        crud.add_savings_entry(
            db,
            user_id=user.id,
            goal_id=goal_id,
            action=payload.action,
            amount=payload.amount,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.delete("/users/{telegram_id}/savings/entries/{entry_id}", response_model=SavingsOverviewOut)
def remove_user_savings_entry(
    telegram_id: int,
    entry_id: int,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    try:
        deleted = crud.delete_savings_entry(db, user.id, entry_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Savings entry not found.")
    return _serialize_savings_overview(crud.get_savings_overview(db, user))


@router.get("/users/{telegram_id}/export.csv")
def export_transactions_csv(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    txs = crud.get_recent_transactions(db, user.id, limit=5000)
    sav = crud.get_savings_overview(db, user, entry_limit=2000)

    combined_rows = []
    for tx in txs:
        dt = to_local_dt(tx.created_at)
        combined_rows.append(
            (
                dt,
                f"TX-{tx.id}",
                dt.strftime("%Y-%m-%d %H:%M:%S"),
                tx.type.upper(),
                tx.category.name if tx.category else "Uncategorized",
                f"{tx.amount:.2f}",
                user.currency,
                tx.note or "",
            )
        )
    for entry in sav["recent_entries"]:
        dt = entry["created_at"]
        combined_rows.append(
            (
                dt,
                f"SAV-{entry['id']}",
                dt.strftime("%Y-%m-%d %H:%M:%S"),
                f"SAVINGS_{entry['action'].upper()}",
                entry["goal_name"] or "Savings",
                f"{entry['amount']:.2f}",
                user.currency,
                entry["note"] or "",
            )
        )
    combined_rows.sort(key=lambda r: r[0], reverse=True)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Date", "Type", "Category", "Amount", "Currency", "Note"])
    for row in combined_rows:
        writer.writerow(row[1:])

    csv_bytes = ("\ufeff" + buffer.getvalue()).encode("utf-8")
    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=piggybank-statement.csv"},
    )
