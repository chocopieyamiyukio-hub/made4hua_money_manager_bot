import csv
import io
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import crud
from app.database import get_db
from app.models import Transaction, User
from app.schemas import (
    BalanceOut,
    CategoriesOut,
    CategoryOut,
    CategoryTotalOut,
    MonthlySummaryOut,
    TransactionCreate,
    TransactionOut,
    TransactionUpdate,
    UserSettingsOut,
    UserSettingsUpdate,
)

router = APIRouter(prefix="/api", tags=["Money Management"])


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
        created_at=tx.created_at,
    )


@router.get("/users/{telegram_id}/balance", response_model=BalanceOut)
def read_balance(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_balance(db, user.id)
    return BalanceOut(
        currency=user.currency,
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
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    summary = crud.get_monthly_summary(db, user.id, year=year, month=month)

    budget_pct: float | None = None
    if user.monthly_budget and user.monthly_budget > 0:
        budget_pct = round(
            float((summary["expense"] / user.monthly_budget) * Decimal("100")), 1
        )

    return MonthlySummaryOut(
        year=summary["year"],
        month=summary["month"],
        currency=user.currency,
        income=summary["income"],
        expense=summary["expense"],
        balance=summary["balance"],
        monthly_budget=user.monthly_budget,
        budget_percent=budget_pct,
        expense_by_category=[
            CategoryTotalOut(category=cat, total=total)
            for cat, total in summary["expense_by_category"]
        ],
    )


@router.get("/users/{telegram_id}/transactions", response_model=list[TransactionOut])
def read_transactions(
    telegram_id: int,
    limit: int = Query(default=50, ge=1, le=500),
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
    return UserSettingsOut(
        telegram_id=user.telegram_id,
        currency=user.currency,
        monthly_budget=user.monthly_budget,
    )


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

    return UserSettingsOut(
        telegram_id=user.telegram_id,
        currency=user.currency,
        monthly_budget=user.monthly_budget,
    )


@router.get("/users/{telegram_id}/export.csv")
def export_transactions_csv(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    txs = crud.get_recent_transactions(db, user.id, limit=5000)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Date", "Type", "Category", "Amount", "Currency", "Note"])
    for tx in txs:
        writer.writerow([
            tx.id,
            tx.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            tx.type,
            tx.category.name if tx.category else "Uncategorized",
            f"{tx.amount:.2f}",
            user.currency,
            tx.note or "",
        ])

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=transactions.csv"},
    )
