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

BTN_BALANCE = "Balance"
BTN_TODAY = "Today"
BTN_MONTH = "Month"
BTN_HISTORY = "History"
BTN_DASHBOARD = "Dashboard"
BTN_EXPORT = "Export"


def fmt_amount(amount: Decimal, currency: str) -> str:
    return f"{amount:,.2f} {escape(currency)}"


def fmt_category(name: str | None) -> str:
    return escape(name or "Uncategorized")


def build_progress_bar(pct: Decimal, width: int = 10) -> str:
    clamped = max(Decimal("0"), min(pct, Decimal("100")))
    filled = int((clamped / Decimal("100") * Decimal(width)).quantize(Decimal("1")))
    filled = max(0, min(width, filled))
    bar = "▰" * filled + "▱" * (width - filled)
    return f"{bar}  {pct:.0f}%"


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
        input_field_placeholder="e.g. -5000 lunch or +300k salary",
    )


def build_mini_app_keyboard(label: str = "Open Dashboard") -> InlineKeyboardMarkup:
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


def build_category_keyboard(
    tx_id: int, categories, active_cat_id: int | None = None
) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"• {cat.name}" if active_cat_id == cat.id else cat.name,
            callback_data=f"setcat:{tx_id}:{cat.id}",
        )
        for cat in categories
    ]
    rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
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
            f"\n\n<b>Budget Exceeded</b>\n"
            f"<code>{bar}</code>\n"
            f"Over by <b>{fmt_amount(over, user.currency)}</b> "
            f"<i>(Limit: {fmt_amount(budget, user.currency)})</i>"
        )
    if pct >= Decimal("80"):
        remaining = budget - spent
        return (
            f"\n\n<b>Approaching Budget Limit</b>\n"
            f"<code>{bar}</code>\n"
            f"Remaining: <b>{fmt_amount(remaining, user.currency)}</b>"
        )
    return f"\n\nBudget  <code>{bar}</code>"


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
        f"<b>Welcome, {escape(user.full_name or 'there')}</b>\n"
        f"Active currency: <b>{escape(user.currency)}</b>\n\n"
        "<b>Quick Entry (English or Myanmar)</b>\n"
        "· <code>-5000 lunch</code>  or  <code>spent 8500 on grab</code>\n"
        "· <code>+300k salary</code>  or  <code>I got 50000 as bonus</code>\n"
        "· <code>-၅၀၀၀ ကော်ဖီ</code>  or  <code>လစာ 500000 ရတယ်</code>\n\n"
        "<b>Commands</b>\n"
        "/balance — Overall net balance\n"
        "/today — Today's summary\n"
        "/week — Last 7 days summary\n"
        "/month — Monthly breakdown &amp; budget\n"
        "/history — Recent 10 transactions\n"
        "/budget <code>300000</code> — Monthly limit (<code>off</code> to disable)\n"
        "/currency <code>USD</code> — Change currency\n"
        "/undo — Remove last entry\n"
        "/export — Export transactions as CSV\n"
        "/dashboard — Open web dashboard",
        reply_markup=build_main_reply_keyboard(),
    )
    await message.answer(
        "<b>Web Dashboard</b>\n"
        "View analytics, filter history, and edit transactions in one place.",
        reply_markup=build_mini_app_keyboard("Open Dashboard"),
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
    sign = "+" if net > 0 else ""
    await message.answer(
        "<b>Balance Overview</b>\n\n"
        f"Net Balance\n<b>{sign}{fmt_amount(net, user.currency)}</b>\n\n"
        f"Income   <code>+{fmt_amount(data['income'], user.currency)}</code>\n"
        f"Expense  <code>-{fmt_amount(data['expense'], user.currency)}</code>",
        reply_markup=build_mini_app_keyboard("Open Dashboard"),
    )


@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=1)

    await message.answer(
        f"<b>{data['label']}</b>  <i>({data['count']} entries)</i>\n\n"
        f"Income   <code>+{fmt_amount(data['income'], user.currency)}</code>\n"
        f"Expense  <code>-{fmt_amount(data['expense'], user.currency)}</code>\n"
        f"Net      <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("week"))
async def cmd_week(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=7)

    await message.answer(
        f"<b>{data['label']}</b>  <i>({data['count']} entries)</i>\n\n"
        f"Income   <code>+{fmt_amount(data['income'], user.currency)}</code>\n"
        f"Expense  <code>-{fmt_amount(data['expense'], user.currency)}</code>\n"
        f"Net      <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("month"))
async def cmd_month(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        summary = crud.get_monthly_summary(db, user.id)

    lines = [
        f"<b>Monthly Summary · {summary['year']}-{summary['month']:02d}</b>\n",
        f"Income   <code>+{fmt_amount(summary['income'], user.currency)}</code>",
        f"Expense  <code>-{fmt_amount(summary['expense'], user.currency)}</code>",
        f"Net      <b>{fmt_amount(summary['balance'], user.currency)}</b>",
    ]

    if user.monthly_budget and user.monthly_budget > 0:
        pct = (summary["expense"] / user.monthly_budget) * Decimal("100")
        bar = build_progress_bar(pct)
        status = (
            "Over limit"
            if pct >= 100
            else ("Approaching limit" if pct >= 80 else "On track")
        )
        lines.extend(
            [
                "",
                f"<b>Monthly Budget</b> · <i>{status}</i>",
                f"<code>{bar}</code>",
                f"<i>{fmt_amount(summary['expense'], user.currency)} of {fmt_amount(user.monthly_budget, user.currency)}</i>",
            ]
        )

    if summary["expense_by_category"]:
        lines.append("\n<b>By Category</b>")
        total_exp = summary["expense"] or Decimal("1")
        for cat_name, total in summary["expense_by_category"]:
            share = (
                (total / total_exp) * Decimal("100")
                if summary["expense"] > 0
                else Decimal("0")
            )
            lines.append(
                f"· {fmt_category(cat_name)} — <b>{fmt_amount(total, user.currency)}</b> <i>({share:.0f}%)</i>"
            )
    else:
        lines.append("\n<i>No expenses recorded this month.</i>")

    await message.answer(
        "\n".join(lines),
        reply_markup=build_mini_app_keyboard("Open Dashboard"),
    )


@router.message(Command("budget"))
async def cmd_budget(message: Message) -> None:
    parts = (message.text or "").split()

    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)

        if len(parts) < 2:
            if not user.monthly_budget or user.monthly_budget <= 0:
                await message.answer(
                    "<b>Monthly Budget</b>\n"
                    "No spending limit is set.\n\n"
                    "Set one with <code>/budget 300000</code>"
                )
                return
            summary = crud.get_monthly_summary(db, user.id)
            spent = summary["expense"]
            remaining = user.monthly_budget - spent
            pct = (spent / user.monthly_budget) * Decimal("100")
            bar = build_progress_bar(pct)
            rem_label = (
                f"Remaining  <b>{fmt_amount(remaining, user.currency)}</b>"
                if remaining >= 0
                else f"Over limit <b>{fmt_amount(abs(remaining), user.currency)}</b>"
            )
            await message.answer(
                "<b>Monthly Budget</b>\n\n"
                f"<code>{bar}</code>\n\n"
                f"Limit      <code>{fmt_amount(user.monthly_budget, user.currency)}</code>\n"
                f"Spent      <code>{fmt_amount(spent, user.currency)}</code>\n"
                f"{rem_label}"
            )
            return

        arg = parts[1].strip().lower()
        if arg in {"off", "0", "none", "clear", "disable"}:
            crud.set_monthly_budget(db, user.id, None)
            await message.answer("Monthly budget disabled.")
            return

        try:
            budget_val = Decimal(arg.replace(",", ""))
            if (
                not budget_val.is_finite()
                or budget_val <= 0
                or budget_val >= Decimal("10000000000")
            ):
                raise InvalidOperation
            budget_val = budget_val.quantize(Decimal("0.01"))
        except InvalidOperation:
            await message.answer("Invalid amount. Example: <code>/budget 300000</code>")
            return

        crud.set_monthly_budget(db, user.id, budget_val)
        summary = crud.get_monthly_summary(db, user.id)
        pct = (summary["expense"] / budget_val) * Decimal("100")
        bar = build_progress_bar(pct)
        await message.answer(
            "<b>Monthly Budget Updated</b>\n\n"
            f"Limit  <b>{fmt_amount(budget_val, user.currency)}</b>\n"
            f"Usage  <code>{bar}</code>"
        )


@router.message(Command("export"))
async def cmd_export(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=5000)

    if not txs:
        await message.answer("No transactions to export yet.")
        return

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Date", "Type", "Category", "Amount", "Currency", "Note"])
    for tx in txs:
        writer.writerow(
            [
                tx.id,
                tx.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                tx.type,
                tx.category.name if tx.category else "Uncategorized",
                f"{tx.amount:.2f}",
                user.currency,
                tx.note or "",
            ]
        )

    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    doc = BufferedInputFile(csv_bytes, filename="transactions.csv")
    await message.answer_document(
        doc,
        caption=f"Exported <b>{len(txs)}</b> transactions.",
    )


@router.message(Command("history"))
async def cmd_history(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=10)

    if not txs:
        await message.answer(
            "No transactions yet. Try sending <code>-5000 lunch</code>."
        )
        return

    lines = ["<b>Recent Transactions</b>\n"]
    for tx in txs:
        sign = "+" if tx.type == "income" else "-"
        cat_name = tx.category.name if tx.category else "Uncategorized"
        date_str = tx.created_at.strftime("%b %d")
        note_part = f" · <i>{escape(tx.note)}</i>" if tx.note else ""
        lines.append(
            f"<b>{sign}{fmt_amount(tx.amount, user.currency)}</b>\n"
            f"<code>{date_str}</code> · {fmt_category(cat_name)}{note_part}"
        )

    await message.answer(
        "\n\n".join([lines[0].strip(), "\n".join(lines[1:])]),
        reply_markup=build_mini_app_keyboard("Manage in Dashboard"),
    )


@router.message(Command("undo"))
async def cmd_undo(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        deleted = crud.delete_last_transaction(db, user.id)

    if not deleted:
        await message.answer("Nothing to undo — no transactions found.")
        return

    sign = "+" if deleted.type == "income" else "-"
    cat_name = deleted.category.name if deleted.category else "Uncategorized"
    note_str = f" · <i>{escape(deleted.note)}</i>" if deleted.note else ""
    await message.answer(
        "<b>Removed Last Entry</b>\n"
        f"<b>{sign}{fmt_amount(deleted.amount, user.currency)}</b> · {fmt_category(cat_name)}{note_str}"
    )


@router.message(Command("currency"))
async def cmd_currency(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(
            "<b>Change Currency</b>\n"
            "Usage: <code>/currency MMK</code>, <code>/currency USD</code>, <code>/currency AED</code>"
        )
        return

    new_currency = parts[1].strip().upper()[:10]
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        crud.set_user_currency(db, user.id, new_currency)

    await message.answer(f"Active currency set to <b>{escape(new_currency)}</b>.")


@router.message(Command("dashboard"))
async def cmd_dashboard(message: Message) -> None:
    await message.answer(
        "<b>Money Manager Dashboard</b>\n"
        "Open the web app to view analytics, filter history, or adjust settings.",
        reply_markup=build_mini_app_keyboard("Open Dashboard"),
    )


# Persistent Reply Keyboard quick-tap handlers (also accept older emoji labels if cached)
@router.message(F.text.in_({BTN_BALANCE, "💰 Balance"}))
async def btn_balance(message: Message) -> None:
    await cmd_balance(message)


@router.message(F.text.in_({BTN_TODAY, "📅 Today"}))
async def btn_today(message: Message) -> None:
    await cmd_today(message)


@router.message(F.text.in_({BTN_MONTH, "📊 Month"}))
async def btn_month(message: Message) -> None:
    await cmd_month(message)


@router.message(F.text.in_({BTN_HISTORY, "🧾 History"}))
async def btn_history(message: Message) -> None:
    await cmd_history(message)


@router.message(F.text.in_({BTN_DASHBOARD, "📱 Dashboard"}))
async def btn_dashboard(message: Message) -> None:
    await cmd_dashboard(message)


@router.message(F.text.in_({BTN_EXPORT, "📤 Export"}))
async def btn_export(message: Message) -> None:
    await cmd_export(message)


def _format_saved_tx_message(tx, currency: str, budget_notice: str) -> str:
    is_inc = tx.type == "income"
    header = "Income Saved" if is_inc else "Expense Saved"
    sign = "+" if is_inc else "-"
    cat_name = tx.category.name if tx.category else "Uncategorized"
    note_line = f"\nNote: <i>{escape(tx.note)}</i>" if tx.note else ""
    return (
        f"<b>{header}</b>\n"
        f"<b>{sign}{fmt_amount(tx.amount, currency)}</b>  ·  {fmt_category(cat_name)}"
        f"{note_line}"
        f"{budget_notice}"
    )


# Catch-all text handler MUST remain last so commands and menu buttons match first
@router.message(F.text)
async def handle_entry(message: Message) -> None:
    raw_text = (message.text or "").strip()
    if raw_text.startswith("/"):
        await message.answer("Unknown command. Send /help to see available commands.")
        return

    parsed = parse_message(raw_text)
    if not parsed:
        await message.answer(
            "<b>Couldn't recognize that entry</b>\n\n"
            "Examples:\n"
            "· <code>-5000 lunch</code>  or  <code>spent 8500 on grab</code>\n"
            "· <code>+300k salary</code>  or  <code>-၅၀၀၀ ကော်ဖီ</code>"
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
        await callback.answer(f"Category: {cat_name}")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            await callback.answer(f"Already set to {cat_name}")
        else:
            raise
