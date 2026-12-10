from datetime import datetime, timedelta
from decimal import Decimal
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload
from app.config import LOCAL_TZ, now_local, to_local_dt
from app.models import (
    Category,
    CategoryBudget,
    SavingsEntry,
    SavingsGoal,
    Transaction,
    User,
    UserPreference,
)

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


def get_total_savings(db: Session, user_id: int) -> Decimal:
    deposited = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id, SavingsEntry.action == "deposit"
        )
    )
    withdrawn = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id, SavingsEntry.action == "withdraw"
        )
    )
    return max(Decimal("0.00"), deposited - withdrawn)


def get_goal_saved_amount(db: Session, user_id: int, goal_id: int) -> Decimal:
    deposited = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id,
            SavingsEntry.goal_id == goal_id,
            SavingsEntry.action == "deposit",
        )
    )
    withdrawn = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id,
            SavingsEntry.goal_id == goal_id,
            SavingsEntry.action == "withdraw",
        )
    )
    return max(Decimal("0.00"), deposited - withdrawn)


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
    savings = get_total_savings(db, user_id)
    return {
        "income": income,
        "expense": expense,
        "savings": savings,
        "balance": income - expense - savings,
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
    sav_filter = [
        SavingsEntry.user_id == user_id,
        SavingsEntry.created_at >= month_start,
        SavingsEntry.created_at < next_month_start,
    ]
    month_dep = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            *sav_filter, SavingsEntry.action == "deposit"
        )
    )
    month_wd = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            *sav_filter, SavingsEntry.action == "withdraw"
        )
    )
    monthly_savings = month_dep - month_wd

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
        "savings": monthly_savings,
        "balance": income - expense - monthly_savings,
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
        "savings": totals["savings"],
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
    sav_dep = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id,
            SavingsEntry.created_at >= start_dt,
            SavingsEntry.action == "deposit",
        )
    )
    sav_wd = db.scalar(
        select(func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00"))).where(
            SavingsEntry.user_id == user_id,
            SavingsEntry.created_at >= start_dt,
            SavingsEntry.action == "withdraw",
        )
    )
    net_sav = sav_dep - sav_wd
    tx_count = db.scalar(
        select(func.count(Transaction.id)).where(*base_filter)
    )

    return {
        "label": label,
        "income": income,
        "expense": expense,
        "savings": net_sav,
        "balance": income - expense - net_sav,
        "count": tx_count or 0,
    }


def get_savings_goals(db: Session, user_id: int) -> list[SavingsGoal]:
    stmt = (
        select(SavingsGoal)
        .where(SavingsGoal.user_id == user_id)
        .order_by(SavingsGoal.id.asc())
    )
    return list(db.scalars(stmt).all())


def create_savings_goal(
    db: Session,
    user_id: int,
    name: str,
    target_amount: Decimal | None = None,
) -> SavingsGoal:
    cleaned_name = name.strip()[:100]
    cleaned_target = (
        target_amount
        if target_amount is not None and target_amount > 0
        else None
    )
    goal = SavingsGoal(
        user_id=user_id,
        name=cleaned_name,
        target_amount=cleaned_target,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def update_savings_goal(
    db: Session,
    user_id: int,
    goal_id: int,
    *,
    name: str | None = None,
    update_name: bool = False,
    target_amount: Decimal | None = None,
    update_target: bool = False,
) -> SavingsGoal | None:
    goal = db.scalar(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id
        )
    )
    if not goal:
        return None
    if update_name and name and name.strip():
        goal.name = name.strip()[:100]
    if update_target:
        goal.target_amount = (
            target_amount
            if target_amount is not None and target_amount > 0
            else None
        )
    db.commit()
    db.refresh(goal)
    return goal


def delete_savings_goal(db: Session, user_id: int, goal_id: int) -> bool:
    goal = db.scalar(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id
        )
    )
    if not goal:
        return False
    db.delete(goal)
    db.commit()
    return True


def get_or_create_savings_goal(
    db: Session,
    user_id: int,
    goal_name: str | None = None,
    lang: str = "my",
    target_amount: Decimal | None = None,
) -> SavingsGoal:
    goals = get_savings_goals(db, user_id)
    cleaned = (goal_name or "").strip()[:100]

    if cleaned:
        lower = cleaned.lower()
        for g in goals:
            if g.name.lower() == lower:
                if target_amount is not None and target_amount > 0:
                    g.target_amount = target_amount
                    db.commit()
                    db.refresh(g)
                return g
        return create_savings_goal(db, user_id, cleaned, target_amount=target_amount)

    if len(goals) == 1:
        return goals[0]

    default_names = {"အထွေထွေ စုဗူး", "general savings"}
    for g in goals:
        if g.name.lower() in default_names:
            return g

    if goals:
        return goals[0]

    fallback = "General Savings" if lang == "en" else "အထွေထွေ စုဗူး"
    return create_savings_goal(db, user_id, fallback, target_amount=target_amount)


def add_savings_entry(
    db: Session,
    user_id: int,
    goal_id: int,
    action: str,
    amount: Decimal,
    note: str | None = None,
) -> SavingsEntry:
    goal = db.scalar(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id
        )
    )
    if not goal:
        raise ValueError("Savings goal not found.")

    norm_action = "withdraw" if action == "withdraw" else "deposit"
    if norm_action == "withdraw":
        current_saved = get_goal_saved_amount(db, user_id, goal_id)
        if amount > current_saved:
            raise ValueError("Insufficient savings in this goal.")

    entry = SavingsEntry(
        user_id=user_id,
        goal_id=goal_id,
        action=norm_action,
        amount=amount,
        note=note.strip()[:255] if note and note.strip() else None,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return db.scalar(
        select(SavingsEntry)
        .options(joinedload(SavingsEntry.goal))
        .where(SavingsEntry.id == entry.id)
    )


def move_savings_entry_goal(
    db: Session, user_id: int, entry_id: int, new_goal_id: int
) -> SavingsEntry | None:
    entry = db.scalar(
        select(SavingsEntry).where(
            SavingsEntry.id == entry_id, SavingsEntry.user_id == user_id
        )
    )
    goal = db.scalar(
        select(SavingsGoal).where(
            SavingsGoal.id == new_goal_id, SavingsGoal.user_id == user_id
        )
    )
    if not entry or not goal:
        return None
    if entry.action == "withdraw":
        avail = get_goal_saved_amount(db, user_id, new_goal_id)
        if entry.amount > avail:
            return None
    entry.goal_id = new_goal_id
    db.commit()
    return db.scalar(
        select(SavingsEntry)
        .options(joinedload(SavingsEntry.goal))
        .where(SavingsEntry.id == entry.id)
    )


def delete_savings_entry(db: Session, user_id: int, entry_id: int) -> bool:
    entry = db.scalar(
        select(SavingsEntry).where(
            SavingsEntry.id == entry_id, SavingsEntry.user_id == user_id
        )
    )
    if not entry:
        return False
    if entry.action == "deposit":
        current_saved = get_goal_saved_amount(db, user_id, entry.goal_id)
        if current_saved < entry.amount:
            raise ValueError("Cannot remove deposit after funds were already withdrawn.")
    db.delete(entry)
    db.commit()
    return True


def get_savings_overview(
    db: Session, user: User, entry_limit: int = 30
) -> dict:
    goals = get_savings_goals(db, user.id)
    agg_rows = db.execute(
        select(
            SavingsEntry.goal_id,
            SavingsEntry.action,
            func.coalesce(func.sum(SavingsEntry.amount), Decimal("0.00")).label("total"),
        )
        .where(SavingsEntry.user_id == user.id)
        .group_by(SavingsEntry.goal_id, SavingsEntry.action)
    ).all()

    totals_map: dict[int, dict[str, Decimal]] = {}
    for row in agg_rows:
        g_bucket = totals_map.setdefault(
            row.goal_id, {"deposit": Decimal("0.00"), "withdraw": Decimal("0.00")}
        )
        g_bucket[row.action] = row.total

    goal_items = []
    total_saved = Decimal("0.00")
    total_target = Decimal("0.00")
    has_any_target = False

    for g in goals:
        b = totals_map.get(g.id, {"deposit": Decimal("0.00"), "withdraw": Decimal("0.00")})
        saved = max(Decimal("0.00"), b.get("deposit", Decimal("0.00")) - b.get("withdraw", Decimal("0.00")))
        total_saved += saved

        pct: float | None = None
        rem: Decimal | None = None
        if g.target_amount and g.target_amount > 0:
            has_any_target = True
            total_target += g.target_amount
            pct = round(float((saved / g.target_amount) * Decimal("100")), 1)
            rem = max(Decimal("0.00"), g.target_amount - saved)

        goal_items.append(
            {
                "id": g.id,
                "name": g.name,
                "saved_amount": saved,
                "target_amount": g.target_amount,
                "percent": pct,
                "remaining_amount": rem,
                "created_at": to_local_dt(g.created_at),
            }
        )

    overall_pct = (
        round(float((total_saved / total_target) * Decimal("100")), 1)
        if has_any_target and total_target > 0
        else None
    )

    recent_entries_orm = list(
        db.scalars(
            select(SavingsEntry)
            .options(joinedload(SavingsEntry.goal))
            .where(SavingsEntry.user_id == user.id)
            .order_by(SavingsEntry.created_at.desc(), SavingsEntry.id.desc())
            .limit(entry_limit)
        ).all()
    )
    recent_entries = [
        {
            "id": e.id,
            "goal_id": e.goal_id,
            "goal_name": e.goal.name if e.goal else "",
            "action": "withdraw" if e.action == "withdraw" else "deposit",
            "amount": e.amount,
            "note": e.note,
            "created_at": to_local_dt(e.created_at),
        }
        for e in recent_entries_orm
    ]

    bal = get_balance(db, user.id)
    return {
        "currency": user.currency,
        "spendable_balance": bal["balance"],
        "total_saved": total_saved,
        "total_target": total_target if has_any_target else None,
        "overall_percent": overall_pct,
        "goals": goal_items,
        "recent_entries": recent_entries,
    }
