from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import extract, func, or_, select
from sqlalchemy.orm import Session, joinedload
from app.models import Category, Transaction, User

KEYWORD_CATEGORY_MAP = {
    "expense": {
        "Food": [
            "food", "lunch", "dinner", "breakfast", "coffee", "tea", "snack", "eat", "rice", "noodle", "cafe",
            "ထမင်း", "ဟင်း", "ကော်ဖီ", "လက်ဖက်ရည်", "မုန့်", "စား", "သောက်", "နေ့လည်စာ", "ညစာ", "မနက်စာ",
        ],
        "Transport": [
            "grab", "taxi", "bus", "fuel", "gas", "train", "uber", "parking", "ride",
            "ကားခ", "တက္ကစီ", "ဘတ်စ်", "ဓာတ်ဆီ", "ဆီ", "ရထား", "လမ်းစရိတ်",
        ],
        "Bills": [
            "bill", "wifi", "internet", "electric", "water", "rent", "phone", "topup",
            "ဖုန်းဘေလ်", "ဘေလ်", "မီးခ", "ရေခ", "အိမ်လခ", "အင်တာနက်", "ဝိုင်ဖိုင်",
        ],
        "Shopping": [
            "shop", "clothes", "shoes", "bag", "market", "buy", "order",
            "ဈေး", "ဝယ်", "အဝတ်", "ဖိနပ်", "အိတ်", "အော်ဒါ",
        ],
        "Health": [
            "medicine", "clinic", "hospital", "doctor", "pharmacy", "gym",
            "ဆေး", "ဆေးခန်း", "ဆေးရုံ", "ဆရာဝန်",
        ],
    },
    "income": {
        "Salary": ["salary", "payroll", "wage", "monthly", "လစာ"],
        "Freelance": ["freelance", "project", "client", "side", "ပရောဂျက်", "အလုပ်"],
        "Bonus": ["bonus", "tip", "gift", "reward", "ဘောနပ်စ်", "မုန့်ဖိုး", "လက်ဆောင်"],
    },
}
def get_or_create_user(
    db: Session,
    telegram_id: int,
    username: str | None = None,
    full_name: str | None = None,
) -> User:
    user = db.scalar(select(User).where(User.telegram_id == telegram_id))
    if not user:
        user = User(
            telegram_id=telegram_id,
            username=username,
            full_name=full_name,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def get_categories(db: Session, user_id: int, tx_type: str | None = None) -> list[Category]:
    conditions = [or_(Category.user_id.is_(None), Category.user_id == user_id)]
    if tx_type:
        conditions.append(Category.type == tx_type)
    stmt = select(Category).where(*conditions).order_by(Category.id)
    return list(db.scalars(stmt).all())


def get_valid_category(
    db: Session, user_id: int, category_id: int, expected_type: str | None = None
) -> Category | None:
    conditions = [
        Category.id == category_id,
        or_(Category.user_id.is_(None), Category.user_id == user_id),
    ]
    if expected_type:
        conditions.append(Category.type == expected_type)
    return db.scalar(select(Category).where(*conditions))


def guess_category(db: Session, user_id: int, tx_type: str, note: str | None) -> Category | None:
    categories = get_categories(db, user_id, tx_type)
    cat_by_name = {c.name: c for c in categories}

    if note:
        lower_note = note.lower()
        for cat_name, keywords in KEYWORD_CATEGORY_MAP.get(tx_type, {}).items():
            if any(kw in lower_note for kw in keywords) and cat_name in cat_by_name:
                return cat_by_name[cat_name]

    fallback_name = "Other Expense" if tx_type == "expense" else "Other Income"
    return cat_by_name.get(fallback_name) or (categories[0] if categories else None)


def create_transaction(
    db: Session,
    user_id: int,
    tx_type: str,
    amount: Decimal,
    note: str | None = None,
    category_id: int | None = None,
) -> Transaction:
    if category_id is None:
        cat = guess_category(db, user_id, tx_type, note)
        category_id = cat.id if cat else None

    tx = Transaction(
        user_id=user_id,
        category_id=category_id,
        type=tx_type,
        amount=amount,
        note=note,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.id == tx.id)
    )


def update_transaction_category(
    db: Session, user_id: int, tx_id: int, category_id: int
) -> Transaction | None:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user_id)
    )
    if not tx:
        return None
    tx.category_id = category_id
    db.commit()
    return db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.id == tx.id)
    )


def get_balance(db: Session, user_id: int) -> dict[str, Decimal]:
    income = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            Transaction.user_id == user_id, Transaction.type == "income"
        )
    )
    expense = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            Transaction.user_id == user_id, Transaction.type == "expense"
        )
    )
    return {
        "income": income,
        "expense": expense,
        "balance": income - expense,
    }


def get_monthly_summary(
    db: Session, user_id: int, year: int | None = None, month: int | None = None
) -> dict:
    now = datetime.now(timezone.utc)
    year = year or now.year
    month = month or now.month

    base_filter = [
        Transaction.user_id == user_id,
        extract("year", Transaction.created_at) == year,
        extract("month", Transaction.created_at) == month,
    ]

    income = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            *base_filter, Transaction.type == "income"
        )
    )
    expense = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            *base_filter, Transaction.type == "expense"
        )
    )

    cat_rows = db.execute(
        select(
            func.coalesce(Category.name, "Uncategorized").label("category"),
            func.sum(Transaction.amount).label("total"),
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(*base_filter, Transaction.type == "expense")
        .group_by(Category.name)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()

    return {
        "year": year,
        "month": month,
        "income": income,
        "expense": expense,
        "balance": income - expense,
        "expense_by_category": [(row.category, row.total) for row in cat_rows],
    }


def get_recent_transactions(db: Session, user_id: int, limit: int = 10) -> list[Transaction]:
    stmt = (
        select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def update_transaction(
    db: Session,
    user_id: int,
    tx_id: int,
    *,
    amount: Decimal | None = None,
    update_amount: bool = False,
    category_id: int | None = None,
    update_category: bool = False,
    note: str | None = None,
    update_note: bool = False,
) -> Transaction | None:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user_id)
    )
    if not tx:
        return None
    if update_amount and amount is not None:
        tx.amount = amount
    if update_category:
        tx.category_id = category_id
    if update_note:
        cleaned = note.strip() if note else ""
        tx.note = cleaned[:255] if cleaned else None
    db.commit()
    return db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.id == tx.id)
    )


def delete_transaction(db: Session, user_id: int, tx_id: int) -> bool:
    tx = db.scalar(
        select(Transaction).where(Transaction.id == tx_id, Transaction.user_id == user_id)
    )
    if not tx:
        return False
    db.delete(tx)
    db.commit()
    return True


def delete_last_transaction(db: Session, user_id: int) -> Transaction | None:
    tx = db.scalar(
        select(Transaction)
        .options(joinedload(Transaction.category))
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(1)
    )
    if not tx:
        return None
    db.delete(tx)
    db.commit()
    return tx


def set_user_currency(db: Session, user_id: int, currency: str) -> User | None:
    user = db.get(User, user_id)
    if not user:
        return None
    user.currency = currency.upper()[:10]
    db.commit()
    db.refresh(user)
    return user

def set_monthly_budget(db: Session, user_id: int, budget: Decimal | None) -> User | None:
    user = db.get(User, user_id)
    if not user:
        return None
    user.monthly_budget = budget
    db.commit()
    db.refresh(user)
    return user


def get_period_summary(db: Session, user_id: int, days: int = 1) -> dict:
    now = datetime.now(timezone.utc)
    if days == 1:
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        label = "Today"
    else:
        start_dt = (now - timedelta(days=days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        label = f"Last {days} Days"

    base_filter = [
        Transaction.user_id == user_id,
        Transaction.created_at >= start_dt,
    ]

    income = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            *base_filter, Transaction.type == "income"
        )
    )
    expense = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00"))).where(
            *base_filter, Transaction.type == "expense"
        )
    )
    tx_count = db.scalar(
        select(func.count(Transaction.id)).where(*base_filter)
    )

    return {
        "label": label,
        "income": income,
        "expense": expense,
        "balance": income - expense,
        "count": tx_count or 0,
    }