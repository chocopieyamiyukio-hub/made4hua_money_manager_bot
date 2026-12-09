import csv
import io
from decimal import Decimal, InvalidOperation
from html import escape
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from app import crud
from app.bot.parser import parse_message
from app.config import WEBHOOK_URL
from app.database import SessionLocal

router = Router()

DASHBOARD_URL = (
    f"{WEBHOOK_URL.rstrip('/')}/dashboard"
    if WEBHOOK_URL and WEBHOOK_URL.startswith("https://")
    else "https://made4huamoneymanagerbot.vercel.app/dashboard"
)

CATEGORY_EMOJIS: dict[str, str] = {
    "Food": "🍔",
    "Transport": "🚕",
    "Bills": "🧾",
    "Shopping": "🛍️",
    "Health": "💊",
    "Other Expense": "📦",
    "Salary": "💼",
    "Freelance": "💻",
    "Bonus": "🎁",
    "Other Income": "💰",
    "Uncategorized": "🏷️",
}

BTN_BALANCE = "💰 Balance"
BTN_TODAY = "📅 Today"
BTN_MONTH = "📊 Month"
BTN_HISTORY = "🧾 History"
BTN_DASHBOARD = "📱 Dashboard"
BTN_EXPORT = "📤 Export"


def fmt_amount(amount: Decimal, currency: str) -> str:
    return f"{amount:,.2f} {escape(currency)}"


def category_emoji(name: str | None) -> str:
    if not name:
        return "🏷️"
    return CATEGORY_EMOJIS.get(name, "🏷️")


def fmt_category(name: str | None) -> str:
    clean = name or "Uncategorized"
    return f"{category_emoji(clean)} {escape(clean)}"


def build_progress_bar(pct: Decimal, width: int = 10) -> str:
    clamped = max(Decimal("0"), min(pct, Decimal("100")))
    filled = int((clamped / Decimal("100") * Decimal(width)).quantize(Decimal("1")))
    filled = max(0, min(width, filled))
    bar = "▓" * filled + "░" * (width - filled)
    return f"{bar} {pct:.0f}%"


def build_main_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BTN_BALANCE),
                KeyboardButton(text=BTN_TODAY),
                KeyboardButton(text=BTN_MONTH),
            ],
            [
                KeyboardButton(text=BTN_HISTORY),
                KeyboardButton(text=BTN_DASHBOARD),
                KeyboardButton(text=BTN_EXPORT),
            ],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Try: -5000 lunch or +300k salary",
    )


def build_mini_app_keyboard(label: str = "📊 Open Mini App") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=label,
                    web_app=WebAppInfo(url=DASHBOARD_URL),
                )
            ]
        ]
    )


def build_category_keyboard(tx_id: int, categories, active_cat_id: int | None = None) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=(
                f"✓ {category_emoji(cat.name)} {cat.name}"
                if active_cat_id == cat.id
                else f"{category_emoji(cat.name)} {cat.name}"
            ),
            callback_data=f"setcat:{tx_id}:{cat.id}",
        )
        for cat in categories
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_budget_notice(db, user) -> str:
    if not user.monthly_budget or user.monthly_budget <= 0:
        return ""

    summary = crud.get_monthly_summary(db, user.id)
    spent = summary["expense"]
    budget = user.monthly_budget
    pct = (spent / budget) * Decimal("100")
    bar = build_progress_bar(pct)

    if spent >= budget:
        over = spent - budget
        return (
            f"\n\n🚨 <b>Budget Exceeded!</b>\n"
            f"<code>{bar}</code>\n"
            f"Over by <b>{fmt_amount(over, user.currency)}</b> "
            f"<i>(Limit: {fmt_amount(budget, user.currency)})</i>"
        )
    if pct >= Decimal("80"):
        remaining = budget - spent
        return (
            f"\n\n⚠️ <b>Budget Alert</b>\n"
            f"<code>{bar}</code>\n"
            f"Remaining: <b>{fmt_amount(remaining, user.currency)}</b>"
        )
    return f"\n\n🎯 Budget: <code>{bar}</code>"


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(
            db,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )

    await message.answer(
        f"👋 <b>Welcome, {escape(user.full_name or 'Friend')}!</b>\n"
        f"💱 Active Currency: <b>{escape(user.currency)}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✍️ <b>Quick &amp; Natural Entry (EN / MM)</b>\n"
        "• <code>-5000 lunch</code>  or  <code>spent 8500 on grab</code>\n"
        "• <code>+300k salary</code>  or  <code>I got 50000 as bonus</code>\n"
        "• <code>-၅၀၀၀ ကော်ဖီ</code>  or  <code>လစာ 500000 ရတယ်</code>\n\n"
        "🧭 <b>Commands</b>\n"
        "/balance — Overall net balance\n"
        "/today — Today's income &amp; spending\n"
        "/week — Last 7 days summary\n"
        "/month — Monthly breakdown &amp; budget bar\n"
        "/history — Last 10 transactions\n"
        "/budget <code>300000</code> — Set monthly limit (<code>off</code> to clear)\n"
        "/currency <code>USD</code> — Switch currency (MMK, USD, AED…)\n"
        "/undo — Remove last transaction\n"
        "/export — Download full CSV report\n"
        "/dashboard — Launch interactive Mini App\n"
        "/help — Show this guide",
        reply_markup=build_main_reply_keyboard(),
    )
    await message.answer(
        "📱 <b>Interactive Fintech Dashboard</b>\n"
        "Explore category charts, edit transactions &amp; manage settings:",
        reply_markup=build_mini_app_keyboard("📊 Open Mini App"),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await cmd_start(message)


@router.message(Command("balance"))
async def cmd_balance(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_balance(db, user.id)

    net = data["balance"]
    net_icon = "🟢" if net >= 0 else "🔴"
    await message.answer(
        "💰 <b>Wallet Overview</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 <b>Net Balance:</b>  <b>{fmt_amount(net, user.currency)}</b> {net_icon}\n\n"
        f"📈 Total Income:   <b>+{fmt_amount(data['income'], user.currency)}</b>\n"
        f"📉 Total Expense:  <b>-{fmt_amount(data['expense'], user.currency)}</b>",
        reply_markup=build_mini_app_keyboard("📊 Open Mini App"),
    )


@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=1)

    await message.answer(
        f"📅 <b>{data['label']}'s Snapshot</b>  <i>({data['count']} entries)</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📈 Income:   <b>+{fmt_amount(data['income'], user.currency)}</b>\n"
        f"📉 Expense:  <b>-{fmt_amount(data['expense'], user.currency)}</b>\n"
        f"💵 Net:      <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("week"))
async def cmd_week(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=7)

    await message.answer(
        f"📆 <b>{data['label']} Snapshot</b>  <i>({data['count']} entries)</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📈 Income:   <b>+{fmt_amount(data['income'], user.currency)}</b>\n"
        f"📉 Expense:  <b>-{fmt_amount(data['expense'], user.currency)}</b>\n"
        f"💵 Net:      <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("month"))
async def cmd_month(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        summary = crud.get_monthly_summary(db, user.id)

    lines = [
        f"📊 <b>Monthly Report ({summary['year']}-{summary['month']:02d})</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📈 Income:   <b>+{fmt_amount(summary['income'], user.currency)}</b>",
        f"📉 Expense:  <b>-{fmt_amount(summary['expense'], user.currency)}</b>",
        f"💵 Net:      <b>{fmt_amount(summary['balance'], user.currency)}</b>",
    ]

    if user.monthly_budget and user.monthly_budget > 0:
        pct = (summary["expense"] / user.monthly_budget) * Decimal("100")
        bar = build_progress_bar(pct)
        status_icon = "🚨" if pct >= 100 else ("⚠️" if pct >= 80 else "🎯")
        lines.extend(
            [
                "",
                f"{status_icon} <b>Monthly Budget</b>",
                f"<code>{bar}</code>",
                f"{fmt_amount(summary['expense'], user.currency)} / {fmt_amount(user.monthly_budget, user.currency)}",
            ]
        )

    if summary["expense_by_category"]:
        lines.append("\n🗂️ <b>Spending by Category</b>")
        total_exp = summary["expense"] or Decimal("1")
        for cat_name, total in summary["expense_by_category"]:
            share = (total / total_exp) * Decimal("100") if summary["expense"] > 0 else Decimal("0")
            lines.append(
                f"• {fmt_category(cat_name)} — <b>{fmt_amount(total, user.currency)}</b> <i>({share:.0f}%)</i>"
            )
    else:
        lines.append("\n<i>No expenses recorded this month yet.</i>")

    await message.answer(
        "\n".join(lines),
        reply_markup=build_mini_app_keyboard("📊 Open Mini App"),
    )


@router.message(Command("budget"))
async def cmd_budget(message: Message) -> None:
    parts = (message.text or "").split()

    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)

        if len(parts) < 2:
            if not user.monthly_budget or user.monthly_budget <= 0:
                await message.answer(
                    "🎯 <b>Monthly Budget</b>\n"
                    "No spending limit set yet.\n\n"
                    "Set one anytime with:\n"
                    "<code>/budget 300000</code>"
                )
                return
            summary = crud.get_monthly_summary(db, user.id)
            spent = summary["expense"]
            remaining = user.monthly_budget - spent
            pct = (spent / user.monthly_budget) * Decimal("100")
            bar = build_progress_bar(pct)
            rem_label = (
                f"Remaining: <b>{fmt_amount(remaining, user.currency)}</b>"
                if remaining >= 0
                else f"Over limit: <b>{fmt_amount(abs(remaining), user.currency)}</b> 🚨"
            )
            await message.answer(
                "🎯 <b>Monthly Budget Status</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<code>{bar}</code>\n\n"
                f"Limit:     <b>{fmt_amount(user.monthly_budget, user.currency)}</b>\n"
                f"Spent:     <b>{fmt_amount(spent, user.currency)}</b>\n"
                f"{rem_label}"
            )
            return

        arg = parts[1].strip().lower()
        if arg in {"off", "0", "none", "clear", "disable"}:
            crud.set_monthly_budget(db, user.id, None)
            await message.answer("✅ Monthly budget alerts disabled.")
            return

        try:
            budget_val = Decimal(arg.replace(",", ""))
            if not budget_val.is_finite() or budget_val <= 0 or budget_val >= Decimal("10000000000"):
                raise InvalidOperation
            budget_val = budget_val.quantize(Decimal("0.01"))
        except InvalidOperation:
            await message.answer("⚠️ Invalid amount. Example: <code>/budget 300000</code>")
            return

        crud.set_monthly_budget(db, user.id, budget_val)
        summary = crud.get_monthly_summary(db, user.id)
        pct = (summary["expense"] / budget_val) * Decimal("100")
        bar = build_progress_bar(pct)
        await message.answer(
            f"✅ <b>Monthly Budget Updated</b>\n"
            f"Limit: <b>{fmt_amount(budget_val, user.currency)}</b>\n"
            f"Current usage: <code>{bar}</code>\n"
            "<i>Alerts trigger automatically at 80% and 100%.</i>"
        )


@router.message(Command("export"))
async def cmd_export(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=5000)

    if not txs:
        await message.answer("📭 No transactions to export yet.")
        return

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

    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    doc = BufferedInputFile(csv_bytes, filename="transactions.csv")
    await message.answer_document(
        doc,
        caption=f"📤 Exported <b>{len(txs)}</b> transactions (<code>transactions.csv</code>).",
    )


@router.message(Command("history"))
async def cmd_history(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=10)

    if not txs:
        await message.answer("📭 No transactions yet. Try sending <code>-5000 lunch</code>.")
        return

    lines = ["🧾 <b>Recent Transactions</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for tx in txs:
        is_inc = tx.type == "income"
        sign = "+" if is_inc else "-"
        dot = "🟢" if is_inc else "🔴"
        cat_name = tx.category.name if tx.category else "Uncategorized"
        date_str = tx.created_at.strftime("%b %d")
        note_part = f" • <i>{escape(tx.note)}</i>" if tx.note else ""
        lines.append(
            f"{dot} <b>{sign}{fmt_amount(tx.amount, user.currency)}</b>\n"
            f"    {fmt_category(cat_name)}  ·  <code>{date_str}</code>{note_part}"
        )

    await message.answer(
        "\n".join(lines),
        reply_markup=build_mini_app_keyboard("✏️ Edit in Mini App"),
    )


@router.message(Command("undo"))
async def cmd_undo(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        deleted = crud.delete_last_transaction(db, user.id)

    if not deleted:
        await message.answer("📭 Nothing to undo — you have no transactions yet.")
        return

    sign = "+" if deleted.type == "income" else "-"
    cat_name = deleted.category.name if deleted.category else "Uncategorized"
    await message.answer(
        "🗑️ <b>Last Transaction Removed</b>\n"
        f"Amount: <b>{sign}{fmt_amount(deleted.amount, user.currency)}</b>\n"
        f"Category: {fmt_category(cat_name)}\n"
        f"Note: <i>{escape(deleted.note or 'No note')}</i>"
    )


@router.message(Command("currency"))
async def cmd_currency(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(
            "💱 <b>Change Currency</b>\n"
            "Usage: <code>/currency MMK</code>, <code>/currency USD</code>, <code>/currency AED</code>"
        )
        return

    new_currency = parts[1].strip().upper()[:10]
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        crud.set_user_currency(db, user.id, new_currency)

    await message.answer(f"✅ Active currency updated to <b>{escape(new_currency)}</b>.")


@router.message(Command("dashboard"))
async def cmd_dashboard(message: Message) -> None:
    await message.answer(
        "📱 <b>Money Manager Mini App</b>\n"
        "Tap below to view interactive analytics, filter &amp; edit history, or update settings:",
        reply_markup=build_mini_app_keyboard("📊 Open Mini App"),
    )


# Persistent Reply Keyboard quick-tap handlers (registered BEFORE catch-all F.text)
@router.message(F.text == BTN_BALANCE)
async def btn_balance(message: Message) -> None:
    await cmd_balance(message)


@router.message(F.text == BTN_TODAY)
async def btn_today(message: Message) -> None:
    await cmd_today(message)


@router.message(F.text == BTN_MONTH)
async def btn_month(message: Message) -> None:
    await cmd_month(message)


@router.message(F.text == BTN_HISTORY)
async def btn_history(message: Message) -> None:
    await cmd_history(message)


@router.message(F.text == BTN_DASHBOARD)
async def btn_dashboard(message: Message) -> None:
    await cmd_dashboard(message)


@router.message(F.text == BTN_EXPORT)
async def btn_export(message: Message) -> None:
    await cmd_export(message)


def _format_saved_tx_message(tx, currency: str, budget_notice: str) -> str:
    is_inc = tx.type == "income"
    header = "🟢 <b>Income Recorded</b>" if is_inc else "🔴 <b>Expense Recorded</b>"
    sign = "+" if is_inc else "-"
    cat_name = tx.category.name if tx.category else "Uncategorized"
    return (
        f"{header}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Amount:   <b>{sign}{fmt_amount(tx.amount, currency)}</b>\n"
        f"🗂️ Category: <b>{fmt_category(cat_name)}</b>\n"
        f"📝 Note:     <i>{escape(tx.note or '—')}</i>"
        f"{budget_notice}\n\n"
        "<i>Tap below to switch category:</i>"
    )


# Catch-all text handler MUST remain last so commands and menu buttons match first
@router.message(F.text)
async def handle_entry(message: Message) -> None:
    raw_text = (message.text or "").strip()
    if raw_text.startswith("/"):
        await message.answer(
            "❓ Unknown command. Send /help to see all available commands."
        )
        return

    parsed = parse_message(raw_text)
    if not parsed:
        await message.answer(
            "❓ <b>Couldn't parse that entry.</b>\n\n"
            "Try formats like:\n"
            "• <code>-5000 lunch</code>  or  <code>spent 8500 on grab</code>\n"
            "• <code>+300k salary</code>  or  <code>-၅၀၀၀ ကော်ဖီ</code>"
        )
        return

    tx_type, amount, clean_note = parsed

    with SessionLocal() as db:
        user = crud.get_or_create_user(
            db,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )
        tx = crud.create_transaction(db, user.id, tx_type, amount, clean_note)
        categories = crud.get_categories(db, user.id, tx_type)
        budget_notice = build_budget_notice(db, user) if tx_type == "expense" else ""

    keyboard = build_category_keyboard(tx.id, categories, active_cat_id=tx.category_id)
    await message.answer(
        _format_saved_tx_message(tx, user.currency, budget_notice),
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("setcat:"))
async def handle_change_category(callback: CallbackQuery) -> None:
    try:
        _, tx_id_str, cat_id_str = (callback.data or "").split(":")
        tx_id, cat_id = int(tx_id_str), int(cat_id_str)
    except ValueError:
        await callback.answer("Invalid selection.", show_alert=True)
        return

    with SessionLocal() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        tx = crud.update_transaction_category(db, user.id, tx_id, cat_id)
        if not tx:
            await callback.answer("Transaction not found.", show_alert=True)
            return
        categories = crud.get_categories(db, user.id, tx.type)
        budget_notice = build_budget_notice(db, user) if tx.type == "expense" else ""

    cat_name = tx.category.name if tx.category else "Uncategorized"
    keyboard = build_category_keyboard(tx.id, categories, active_cat_id=tx.category_id)

    try:
        await callback.message.edit_text(
            _format_saved_tx_message(tx, user.currency, budget_notice),
            reply_markup=keyboard,
        )
        await callback.answer(f"Updated to {category_emoji(cat_name)} {cat_name}")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            await callback.answer(f"Already in {cat_name}")
        else:
            raise
