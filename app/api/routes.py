import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import crud
from app.database import get_db
from app.models import User
from app.schemas import (
    BalanceOut,
    CategoryTotalOut,
    MonthlySummaryOut,
    TransactionCreate,
    TransactionOut,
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


@router.get("/users/{telegram_id}/balance", response_model=BalanceOut)
def read_balance(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    data = crud.get_balance(db, user.id)
    return BalanceOut(currency=user.currency, **data)


@router.get("/users/{telegram_id}/summary", response_model=MonthlySummaryOut)
def read_monthly_summary(
    telegram_id: int,
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    summary = crud.get_monthly_summary(db, user.id, year=year, month=month)
    return MonthlySummaryOut(
        year=summary["year"],
        month=summary["month"],
        currency=user.currency,
        income=summary["income"],
        expense=summary["expense"],
        balance=summary["balance"],
        expense_by_category=[
            CategoryTotalOut(category=cat, total=total)
            for cat, total in summary["expense_by_category"]
        ],
    )


@router.get("/users/{telegram_id}/transactions", response_model=list[TransactionOut])
def read_transactions(
    telegram_id: int,
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    txs = crud.get_recent_transactions(db, user.id, limit=limit)
    return [
        TransactionOut(
            id=tx.id,
            type=tx.type,
            amount=tx.amount,
            category=tx.category.name if tx.category else None,
            note=tx.note,
            created_at=tx.created_at,
        )
        for tx in txs
    ]


@router.post("/users/{telegram_id}/transactions", response_model=TransactionOut, status_code=201)
def add_transaction(
    telegram_id: int,
    payload: TransactionCreate,
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, telegram_id)
    tx = crud.create_transaction(
        db,
        user_id=user.id,
        tx_type=payload.type,
        amount=payload.amount,
        note=payload.note,
        category_id=payload.category_id,
    )
    return TransactionOut(
        id=tx.id,
        type=tx.type,
        amount=tx.amount,
        category=tx.category.name if tx.category else None,
        note=tx.note,
        created_at=tx.created_at,
    )


@router.get("/users/{telegram_id}/export.csv")
def export_transactions_csv(telegram_id: int, db: Session = Depends(get_db)):
    user = _get_user_or_404(db, telegram_id)
    txs = crud.get_recent_transactions(db, user.id, limit=1000)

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