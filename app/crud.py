from datetime import datetime, timedelta
from decimal import Decimal
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload
from app.config import LOCAL_TZ, now_local, to_local_dt
from app.models import Category, CategoryBudget, Transaction, User, UserPreference

KEYWORD_CATEGORY_MAP = {
    "expense": {
        "Food": [
            "food", "lunch", "dinner", "breakfast", "coffee", "tea", "snack", "eat", "rice", "noodle", "cafe", "restaurant",
            "ထမင်း", "ဟင်း", "ကော်ဖီ", "လက်ဖက်ရည်", "မုန့်", "စား", "သောက်", "နေ့လည်စာ", "နေ့လယ်စာ", "ညစာ", "မနက်စာ", "အစား",
        ],
        "Transport": [
            "grab", "taxi", "bus", "fuel", "gas", "train", "uber", "parking", "ride", "transport",
            "ကားခ", "စီးခ", "တက္ကစီ", "ဘတ်စ်", "ဓာတ်ဆီ", "ဆီ", "ရထား", "လမ်းစရိတ်", "လေယာဉ်",
        ],
        "Bills": [
            "bill", "wifi", "wi-fi", "internet", "electric", "electricity", "water", "rent", "phone", "topup", "utility", "utilities",
            "ဖုန်းဘေလ်", "ဘေလ်", "မီးခ", "မီတာ", "မီတာခ", "ရေခ", "အိမ်လခ", "အင်တာနက်", "ဝိုင်ဖိုင်",
        ],
        "Shopping": [
            "shop", "shopping", "clothes", "shoes", "bag", "market", "supermarket", "mall", "buy", "order",
            "ဈေး", "စျေး", "ဝယ်", "စူပါမားကတ်", "အဝတ်", "အင်္ကျီ", "ဖိနပ်", "အိတ်", "အော်ဒါ",
        ],
        "Health": [
            "medicine", "clinic", "hospital", "doctor", "pharmacy", "gym", "health",
            "ဆေး", "ဆေးခန်း", "ဆေးရုံ", "ဆရာဝန်", "အားကစား", "ကျန်းမာရေး",
        ],
    },
    "income": {
        "Salary": ["salary", "payroll", "wage", "monthly", "လစာ"],
        "Freelance": ["freelance", "project", "client", "side", "invoice", "ပရောဂျက်", "အလုပ်", "အချိန်ပိုင်း"],
        "Bonus": ["bonus", "tip", "gift", "reward", "ဘောနပ်စ်", "ဘောနပ်", "မုန့်ဖိုး", "လက်ဆောင်"],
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


def get_user_lang(db: Session, user_id: int) -> str:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    return pref.lang if pref and pref.lang in ("my", "en") else "my"


def set_user_lang(db: Session, user_id: int, lang: str) -> str:
    normalized = "en" if lang.lower().strip() == "en" else "my"
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if not pref:
        pref = UserPreference(user_id=user_id, lang=normalized)
        db.add(pref)
    else:
        pref.lang = normalized
    db.commit()
    return normalized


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
    now = now_local()
    year = year or now.year
    month = month or now.month

    month_start = datetime(year, month, 1, 0, 0, 0, tzinfo=LOCAL_TZ)
    if month == 12:
        next_month_start = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=LOCAL_TZ)
    else:
        next_month_start = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=LOCAL_TZ)

    base_filter = [
        Transaction.user_id == user_id,
        Transaction.created_at >= month_start,
        Transaction.created_at < next_month_start,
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


def get_all_time_summary(db: Session, user_id: int) -> dict:
    totals = get_balance(db, user_id)
    cat_rows = db.execute(
        select(
            func.coalesce(Category.name, "Uncategorized").label("category"),
            func.sum(Transaction.amount).label("total"),
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(Transaction.user_id == user_id, Transaction.type == "expense")
        .group_by(Category.name)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()

    return {
        "income": totals["income"],
        "expense": totals["expense"],
        "balance": totals["balance"],
        "expense_by_category": [(row.category, row.total) for row in cat_rows],
    }


def get_weekly_cashflow(db: Session, user_id: int) -> list[dict]:
    today = now_local().date()
    start_date = today - timedelta(days=6)
    start_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=LOCAL_TZ)

    txs = db.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.created_at >= start_dt,
        )
    ).all()

    buckets: dict[str, dict[str, Decimal]] = {}
    days_out: list[dict] = []
    for offset in range(7):
        d = start_date + timedelta(days=offset)
        key = d.isoformat()
        buckets[key] = {"income": Decimal("0.00"), "expense": Decimal("0.00")}
        days_out.append({"date": key, "weekday": d.weekday()})

    for tx in txs:
        tx_date = to_local_dt(tx.created_at).date().isoformat()
        if tx_date in buckets:
            buckets[tx_date][tx.type] = buckets[tx_date].get(tx.type, Decimal("0.00")) + tx.amount

    for item in days_out:
        b = buckets[item["date"]]
        item["income"] = b["income"]
        item["expense"] = b["expense"]

    return days_out


def get_category_budgets(db: Session, user_id: int) -> dict[int, Decimal]:
    rows = db.scalars(
        select(CategoryBudget).where(CategoryBudget.user_id == user_id)
    ).all()
    return {row.category_id: row.monthly_limit for row in rows}


def set_category_budget(
    db: Session, user_id: int, category_id: int, monthly_limit: Decimal | None
) -> CategoryBudget | None:
    existing = db.scalar(
        select(CategoryBudget).where(
            CategoryBudget.user_id == user_id,
            CategoryBudget.category_id == category_id,
        )
    )
    if monthly_limit is None or monthly_limit <= 0:
        if existing:
            db.delete(existing)
            db.commit()
        return None

    if existing:
        existing.monthly_limit = monthly_limit
        db.commit()
        db.refresh(existing)
        return existing

    created = CategoryBudget(
        user_id=user_id,
        category_id=category_id,
        monthly_limit=monthly_limit,
    )
    db.add(created)
    db.commit()
    db.refresh(created)
    return created


def get_budgets_overview(
    db: Session, user: User, year: int | None = None, month: int | None = None
) -> dict:
    summary = get_monthly_summary(db, user.id, year=year, month=month)
    spent_by_name = {name: total for name, total in summary["expense_by_category"]}
    exp_categories = get_categories(db, user.id, "expense")
    limits_by_cat_id = get_category_budgets(db, user.id)

    category_items = []
    sum_cat_limits = Decimal("0.00")
    for cat in exp_categories:
        spent = spent_by_name.get(cat.name, Decimal("0.00"))
        limit_val = limits_by_cat_id.get(cat.id)
        if limit_val and limit_val > 0:
            sum_cat_limits += limit_val
            pct = round(float((spent / limit_val) * Decimal("100")), 1)
        else:
            pct = None
        category_items.append(
            {
                "category_id": cat.id,
                "category": cat.name,
                "spent": spent,
                "monthly_limit": limit_val,
                "percent": pct,
            }
        )

    effective_overall = (
        user.monthly_budget
        if user.monthly_budget and user.monthly_budget > 0
        else (sum_cat_limits if sum_cat_limits > 0 else None)
    )
    overall_pct = (
        round(float((summary["expense"] / effective_overall) * Decimal("100")), 1)
        if effective_overall and effective_overall > 0
        else None
    )

    return {
        "year": summary["year"],
        "month": summary["month"],
        "currency": user.currency,
        "total_spent": summary["expense"],
        "monthly_budget": effective_overall,
        "explicit_monthly_budget": user.monthly_budget,
        "budget_percent": overall_pct,
        "categories": category_items,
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
    now = now_local()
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
