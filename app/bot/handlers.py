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
    Message,
)

from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from app import crud
from app.bot.parser import parse_message
from app.database import SessionLocal

router = Router()


def fmt_amount(amount: Decimal, currency: str) -> str:
    return f"{amount:,.2f} {currency}"


def build_category_keyboard(tx_id: int, categories) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=cat.name,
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

    if spent >= budget:
        over = spent - budget
        return (
            f"\n🚨 <b>Budget Exceeded!</b> ({pct:.0f}% used)\n"
            f"Over limit by <b>{fmt_amount(over, user.currency)}</b> "
            f"(Budget: {fmt_amount(budget, user.currency)})"
        )
    if pct >= Decimal("80"):
        remaining = budget - spent
        return (
            f"\n⚠️ <b>Budget Warning:</b> {pct:.0f}% used\n"
            f"Remaining: <b>{fmt_amount(remaining, user.currency)}</b>"
        )
    return f"\n📌 Monthly Budget: <b>{pct:.0f}%</b> used"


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
        f"👋 <b>Welcome, {escape(user.full_name or 'Friend')}!</b>\n\n"
        f"Your currency is set to <b>{escape(user.currency)}</b>.\n\n"
        "<b>Quick or Natural Entry:</b>\n"
        "• <code>-5000 lunch</code> or <code>spent 8500 on grab</code>\n"
        "• <code>+300000 salary</code> or <code>I got 50000 as pocket money</code>\n\n"
        "<b>Commands:</b>\n"
        "/balance — Total income, expense & balance\n"
        "/month — This month's summary by category\n"
        "/history — Last 10 transactions\n"
        "/budget 300000 — Set monthly spending limit (<code>/budget off</code> to disable)\n"
        "/export — Download your transactions as CSV\n"
        "/undo — Delete the last transaction\n"
        "/currency USD — Change currency (e.g. MMK, USD, AED)\n"
        "/help — Show this guide"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await cmd_start(message)


@router.message(Command("balance"))
async def cmd_balance(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_balance(db, user.id)

    await message.answer(
        "💰 <b>Overall Balance</b>\n\n"
        f"🟢 Income:  <b>{fmt_amount(data['income'], user.currency)}</b>\n"
        f"🔴 Expense: <b>{fmt_amount(data['expense'], user.currency)}</b>\n"
        f"💵 Net:     <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("month"))
async def cmd_month(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        summary = crud.get_monthly_summary(db, user.id)

    lines = [
        f"📊 <b>Monthly Summary ({summary['year']}-{summary['month']:02d})</b>\n",
        f"🟢 Income:  <b>{fmt_amount(summary['income'], user.currency)}</b>",
        f"🔴 Expense: <b>{fmt_amount(summary['expense'], user.currency)}</b>",
        f"💵 Net:     <b>{fmt_amount(summary['balance'], user.currency)}</b>",
    ]

    if user.monthly_budget:
        pct = (summary["expense"] / user.monthly_budget) * Decimal("100")
        lines.append(
            f"🎯 Budget:  <b>{fmt_amount(user.monthly_budget, user.currency)}</b> ({pct:.0f}% used)"
        )

    if summary["expense_by_category"]:
        lines.append("\n<b>Expenses by Category:</b>")
        for cat_name, total in summary["expense_by_category"]:
            lines.append(f"• {escape(cat_name)}: {fmt_amount(total, user.currency)}")

    await message.answer("\n".join(lines))

@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=1)

    await message.answer(
        f"📅 <b>{data['label']}'s Summary</b> ({data['count']} items)\n\n"
        f"🟢 Income:  <b>{fmt_amount(data['income'], user.currency)}</b>\n"
        f"🔴 Expense: <b>{fmt_amount(data['expense'], user.currency)}</b>\n"
        f"💵 Net:     <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )


@router.message(Command("week"))
async def cmd_week(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        data = crud.get_period_summary(db, user.id, days=7)

    await message.answer(
        f"📆 <b>{data['label']} Summary</b> ({data['count']} items)\n\n"
        f"🟢 Income:  <b>{fmt_amount(data['income'], user.currency)}</b>\n"
        f"🔴 Expense: <b>{fmt_amount(data['expense'], user.currency)}</b>\n"
        f"💵 Net:     <b>{fmt_amount(data['balance'], user.currency)}</b>"
    )

@router.message(Command("budget"))
async def cmd_budget(message: Message) -> None:
    parts = (message.text or "").split()

    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)

        if len(parts) < 2:
            if not user.monthly_budget:
                await message.answer(
                    "🎯 No monthly budget set.\n"
                    "Set one with <code>/budget 300000</code>."
                )
                return
            summary = crud.get_monthly_summary(db, user.id)
            spent = summary["expense"]
            remaining = user.monthly_budget - spent
            pct = (spent / user.monthly_budget) * Decimal("100")
            await message.answer(
                "🎯 <b>Monthly Budget Status</b>\n\n"
                f"Limit:     <b>{fmt_amount(user.monthly_budget, user.currency)}</b>\n"
                f"Spent:     <b>{fmt_amount(spent, user.currency)}</b> ({pct:.0f}%)\n"
                f"Remaining: <b>{fmt_amount(remaining, user.currency)}</b>"
            )
            return

        arg = parts[1].strip().lower()
        if arg in {"off", "0", "none", "clear"}:
            crud.set_monthly_budget(db, user.id, None)
            await message.answer("✅ Monthly budget alert disabled.")
            return

        try:
            budget_val = Decimal(arg.replace(",", ""))
            if budget_val <= 0:
                raise InvalidOperation
        except InvalidOperation:
            await message.answer("⚠️ Invalid amount. Example: <code>/budget 300000</code>")
            return

        crud.set_monthly_budget(db, user.id, budget_val)
        await message.answer(
            f"✅ Monthly budget set to <b>{fmt_amount(budget_val, user.currency)}</b>.\n"
            "I'll alert you at 80% and 100% usage."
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
        caption=f"📊 Exported <b>{len(txs)}</b> transactions.",
    )




@router.message(Command("history"))
async def cmd_history(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=10)

    if not txs:
        await message.answer("📭 No transactions yet. Try sending <code>-5000 lunch</code>.")
        return

    lines = ["🧾 <b>Recent Transactions</b>\n"]
    for tx in txs:
        icon = "🟢 +" if tx.type == "income" else "🔴 -"
        cat_name = tx.category.name if tx.category else "Uncategorized"
        date_str = tx.created_at.strftime("%m-%d")
        note_part = f" — {escape(tx.note)}" if tx.note else ""
        lines.append(
            f"{icon}<b>{fmt_amount(tx.amount, user.currency)}</b> "
            f"[{escape(cat_name)}] ({date_str}){note_part}"
        )

    await message.answer("\n".join(lines))


@router.message(Command("undo"))
async def cmd_undo(message: Message) -> None:
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        deleted = crud.delete_last_transaction(db, user.id)

    if not deleted:
        await message.answer("Nothing to undo—you have no transactions yet.")
        return

    sign = "+" if deleted.type == "income" else "-"
    await message.answer(
        f"🗑️ Deleted last transaction: <b>{sign}{fmt_amount(deleted.amount, user.currency)}</b> "
        f"({escape(deleted.note or 'no note')})"
    )


@router.message(Command("currency"))
async def cmd_currency(message: Message) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("Usage: <code>/currency MMK</code> or <code>/currency USD</code>")
        return

    new_currency = parts[1].strip().upper()
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        crud.set_user_currency(db, user.id, new_currency)

    await message.answer(f"✅ Currency updated to <b>{escape(new_currency)}</b>.")


@router.message(Command("dashboard"))
async def cmd_dashboard(message: Message) -> None:
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📊 Open Money Dashboard",
                    web_app=WebAppInfo(
                        url="https://made4huamoneymanagerbot.vercel.app/dashboard"
                    ),
                )
            ]
        ]
    )
    await message.answer(
        "📱 Tap below to open your interactive Money Dashboard:",
        reply_markup=keyboard,
    )



@router.message(F.text)
async def handle_entry(message: Message) -> None:
    parsed = parse_message(message.text or "")
    if not parsed:
        await message.answer(
            "❓ I didn't recognize that format.\n"
            "Examples:\n"
            "• <code>-5000 lunch</code> or <code>spent 8500 on grab</code>\n"
            "• <code>+300000 salary</code> or <code>I got 50000 as pocket money</code>"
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

    icon = "🟢 Income" if tx_type == "income" else "🔴 Expense"
    cat_name = tx.category.name if tx.category else "Uncategorized"
    keyboard = build_category_keyboard(tx.id, categories)

    await message.answer(
        f"✅ <b>{icon} Saved</b>\n"
        f"Amount: <b>{fmt_amount(tx.amount, user.currency)}</b>\n"
        f"Category: <b>{escape(cat_name)}</b>\n"
        f"Note: {escape(tx.note or '-')}"
        f"{budget_notice}\n\n"
        "<i>Tap a button below to change category:</i>",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("setcat:"))
async def handle_change_category(callback: CallbackQuery) -> None:
    _, tx_id_str, cat_id_str = callback.data.split(":")
    tx_id, cat_id = int(tx_id_str), int(cat_id_str)

    with SessionLocal() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        tx = crud.update_transaction_category(db, user.id, tx_id, cat_id)
        if not tx:
            await callback.answer("Transaction not found.", show_alert=True)
            return
        categories = crud.get_categories(db, user.id, tx.type)
        budget_notice = build_budget_notice(db, user) if tx.type == "expense" else ""

    icon = "🟢 Income" if tx.type == "income" else "🔴 Expense"
    cat_name = tx.category.name if tx.category else "Uncategorized"
    keyboard = build_category_keyboard(tx.id, categories)

    try:
        await callback.message.edit_text(
            f"✅ <b>{icon} Saved</b>\n"
            f"Amount: <b>{fmt_amount(tx.amount, user.currency)}</b>\n"
            f"Category: <b>{escape(cat_name)}</b>\n"
            f"Note: {escape(tx.note or '-')}"
            f"{budget_notice}\n\n"
            "<i>Tap a button below to change category:</i>",
            reply_markup=keyboard,
        )
        await callback.answer(f"Category changed to {cat_name}")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            await callback.answer(f"Already in {cat_name}")
        else:
            raise