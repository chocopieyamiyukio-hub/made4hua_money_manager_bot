import csv
import io
from contextlib import contextmanager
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
from app.bot.card_renderer import render_monthly_summary_card
from app.bot.parser import AMOUNT_PATTERN, MYANMAR_DIGITS, _to_decimal, parse_message
from app.config import WEBHOOK_URL, to_local_dt
from app.database import SessionLocal, init_db

router = Router()

DASHBOARD_URL = (
    f"{WEBHOOK_URL.rstrip('/')}/dashboard"
    if WEBHOOK_URL and WEBHOOK_URL.startswith("https://")
    else "https://made4huamoneymanagerbot.vercel.app/dashboard"
)

CATEGORY_LABELS = {
    "my": {
        "Food": "အစားအသောက်",
        "Transport": "သယ်ယူပို့ဆောင်ရေး",
        "Bills": "မီတာ/ဘေလ်",
        "Shopping": "စျေးဝယ်",
        "Health": "ကျန်းမာရေး",
        "Other Expense": "အထွေထွေ",
        "Salary": "လစာဝင်ငွေ",
        "Freelance": "အချိန်ပိုင်းဝင်ငွေ",
        "Bonus": "ဘောနပ်စ်",
        "Other Income": "အခြားဝင်ငွေ",
        "Uncategorized": "အထွေထွေ",
    },
    "en": {
        "Food": "Food",
        "Transport": "Transport",
        "Bills": "Bills & Utilities",
        "Shopping": "Shopping",
        "Health": "Health",
        "Other Expense": "General",
        "Salary": "Salary",
        "Freelance": "Freelance",
        "Bonus": "Bonus",
        "Other Income": "Other Income",
        "Uncategorized": "Uncategorized",
    },
}

BOT_TEXT = {
    "my": {
        "rk_summary": "လစဉ် အကျဉ်းချုပ်",
        "rk_savings": "စုဗူး / စုငွေ",
        "rk_budget": "ဘတ်ဂျက် စစ်ဆေးရန်",
        "rk_ledger": "ငွေစာရင်း မှတ်တမ်း",
        "rk_balance": "လက်ကျန်ငွေ",
        "rk_export": "CSV ထုတ်ယူရန်",
        "placeholder": 'ဥပမာ - "ကော်ဖီ ၄၅၀၀"၊ "+လစာ ၃၀၀၀၀၀"၊ "စုငွေ ၅၀၀၀၀"',
        "open_app": "Piggy Bank ဖွင့်ရန်",
        "manage_app": "Piggy Bank တွင် ပြင်ဆင်ရန်",
        "welcome_title": "Piggy Bank ငွေကြေးအကျဉ်းချုပ်",
        "welcome_intro": "မင်္ဂလာပါ။ ဝင်ငွေ၊ အသုံးစရိတ် နှင့် စုငွေများကို မြန်မာ သို့မဟုတ် အင်္ဂလိပ်ဘာသာဖြင့် အလွယ်တကူ စာရင်းသွင်းနိုင်ပါသည်။",
        "net_balance": "သုံးစွဲနိုင်သော လက်ကျန်ငွေ",
        "total_savings": "စုဗူး စုစုပေါင်း",
        "monthly_savings": "ယခုလ စုငွေ",
        "monthly_income": "လစဉ် ဝင်ငွေ",
        "monthly_expense": "လစဉ် ထွက်ငွေ",
        "total_income": "စုစုပေါင်း ဝင်ငွေ",
        "total_expense": "စုစုပေါင်း ထွက်ငွေ",
        "savings_rate": "စုဆောင်းနှုန်း",
        "examples_head": "စာရင်းသွင်းနည်း ဥပမာများ",
        "commands_head": "ညွှန်ကြားချက်များ",
        "miniapp_card_title": "Piggy Bank နှင့် ဘာသာစကား",
        "miniapp_card_body": "ဂရပ်ဖ်များကြည့်ရှုရန်၊ စုဗူး (Savings Goals) များစီမံရန်၊ ဘတ်ဂျက်သတ်မှတ်ရန် နှင့် စာရင်းပြင်ဆင်ရန် Piggy Bank ကိုဖွင့်ပါ။",
        "balance_title": "လက်ရှိ စာရင်းအခြေအနေ",
        "today_title": "ယနေ့ စာရင်းအကျဉ်းချုပ်",
        "week_title": "၇ ရက်အတွင်း စာရင်းအကျဉ်းချုပ်",
        "entries_unit": "ကြောင်း",
        "summary_title": "လစဉ် ငွေကြေးအကျဉ်းချုပ်",
        "cat_spending_head": "ကဏ္ဍအလိုက် သုံးစွဲမှု",
        "no_expense_month": "ယခုလအတွင်း အသုံးစရိတ် မရှိသေးပါ။",
        "budget_title": "ဘတ်ဂျက် သုံးစွဲမှု အခြေအနေ",
        "budget_none": "လစဉ် ဘတ်ဂျက် သတ်မှတ်ထားခြင်း မရှိသေးပါ။\nသတ်မှတ်ရန် <code>/budget 300000</code> ဟု ပေးပို့ပါ သို့မဟုတ် Piggy Bank မှ သတ်မှတ်ပါ။",
        "budget_disabled": "လစဉ် ဘတ်ဂျက် သတိပေးချက် ပိတ်လိုက်ပါပြီ။",
        "budget_invalid": "မှန်ကန်သော ငွေပမာဏ ထည့်သွင်းပါ။ ဥပမာ - <code>/budget 300000</code>",
        "budget_updated": "လစဉ် ဘတ်ဂျက် သတ်မှတ်ပြီးပါပြီ",
        "limit_lbl": "ကန့်သတ်ချက်",
        "spent_lbl": "သုံးစွဲပြီး",
        "remaining_lbl": "ကျန်ရှိငွေ",
        "over_lbl": "ကျော်လွန်ငွေ",
        "exceeded_tag": "ကျော်လွန်",
        "warn80_tag": "၈၀% ကျော်",
        "ontrack_tag": "ပုံမှန်",
        "ledger_title": "လတ်တလော ငွေစာရင်း မှတ်တမ်း",
        "no_tx": "ငွေစာရင်း မှတ်တမ်း မရှိသေးပါ။ ဥပမာ <code>ကော်ဖီ ၄၅၀၀</code> ဟု ပေးပို့ကြည့်ပါ။",
        "export_empty": "ထုတ်ယူရန် ငွေစာရင်း မှတ်တမ်း မရှိသေးပါ။",
        "export_caption": "မှတ်တမ်း <b>{n}</b> ကြောင်းပါဝင်သော <code>piggybank-statement.csv</code> (UTF-8 BOM) ထုတ်ယူပြီးပါပြီ။",
        "undo_empty": "ဖျက်ရန် မှတ်တမ်း မရှိသေးပါ။",
        "undo_done": "နောက်ဆုံး မှတ်တမ်းကို ဖျက်ပြီးပါပြီ",
        "currency_usage": "အသုံးပြုနည်း - <code>/currency MMK</code> သို့မဟုတ် <code>/currency USD</code>",
        "currency_updated": "ငွေကြေးစနစ်ကို <b>{cur}</b> သို့ ပြောင်းလဲပြီးပါပြီ။",
        "lang_switched": "မြန်မာဘာသာသို့ ပြောင်းလဲပြီးပါပြီ။",
        "income_recorded": "ဝင်ငွေ စာရင်းသွင်းပြီးပါပြီ",
        "expense_recorded": "အသုံးစရိတ် စာရင်းသွင်းပြီးပါပြီ",
        "desc_lbl": "အကြောင်းအရာ",
        "time_lbl": "ရက်စွဲနှင့် အချိန်",
        "updated_bal_lbl": "လက်ကျန်ငွေ",
        "delete_btn": "ဖျက်မည်",
        "deleted_inline": "စာရင်းဖျက်ပြီးပါပြီ · လက်ကျန်ငွေ <b>{bal}</b> သို့ ပြန်လည်ပြင်ဆင်ပြီး",
        "unknown_cmd": "ညွှန်ကြားချက် မမှန်ကန်ပါ။ /help ကိုနှိပ်၍ ကြည့်ရှုနိုင်ပါသည်။",
        "unrecognized": "<b>ငွေပမာဏ မတွေ့ရှိပါ</b>\n\nဥပမာ -\n· <code>ကော်ဖီ ၄၅၀၀</code>  သို့မဟုတ်  <code>Grab ၆၀၀၀</code>\n· <code>+လစာ ၃၀၀၀၀၀</code>  သို့မဟုတ်  <code>စုငွေ ၅၀၀၀၀</code>",
        "savings_title": "Piggy Bank စုဗူးများ (Savings Goals)",
        "savings_none": "စုဗူး မရှိသေးပါ။\n· <code>စုငွေ 50000</code> သို့မဟုတ် <code>/save 50000 ဖုန်းသစ်</code> ဟုပို့၍ စတင်စုဆောင်းပါ။\n· Target သတ်မှတ်ရန် <code>/goal ဖုန်းသစ် 1000000</code> ဟုပို့ပါ။",
        "savings_deposited": "စုဗူးထဲသို့ ငွေထည့်သွင်းပြီးပါပြီ",
        "savings_withdrawn": "စုဗူးမှ ငွေပြန်ထုတ်ပြီးပါပြီ",
        "goal_saved_lbl": "စုဗူးလက်ကျန်",
        "goal_target_lbl": "ရည်မှန်းချက် (Target)",
        "goal_created": "စုဗူး ရည်မှန်းချက် သတ်မှတ်ပြီးပါပြီ",
        "save_usage": "အသုံးပြုနည်း - <code>/save 50000</code> သို့မဟုတ် <code>/save 50000 ဖုန်းသစ်</code>",
        "withdraw_usage": "အသုံးပြုနည်း - <code>/withdraw 20000</code> သို့မဟုတ် <code>/withdraw 20000 ဖုန်းသစ်</code>",
        "goal_usage": "အသုံးပြုနည်း - <code>/goal ဖုန်းသစ် 1000000</code>",
        "withdraw_insufficient": "စုဗူးထဲရှိ လက်ကျန်ငွေထက် ပိုထုတ်၍ မရပါ။",
        "savings_deleted": "စုငွေမှတ်တမ်း ဖျက်ပြီးပါပြီ · လက်ကျန်ငွေ <b>{bal}</b> သို့ ပြန်လည်ပြင်ဆင်ပြီး",
    },
    "en": {
        "rk_summary": "Monthly Summary",
        "rk_savings": "Savings",
        "rk_budget": "Budget Limits",
        "rk_ledger": "Recent Ledger",
        "rk_balance": "Net Balance",
        "rk_export": "Export CSV",
        "placeholder": 'e.g. "Coffee 4500", "+salary 300000", or "save 50000"',
        "open_app": "Open Piggy Bank",
        "manage_app": "Manage in Piggy Bank",
        "welcome_title": "Piggy Bank Portfolio",
        "welcome_intro": "Welcome back. Log expenses, income, and savings naturally in English or Myanmar, or open Piggy Bank below.",
        "net_balance": "Spendable Balance",
        "total_savings": "Total Savings",
        "monthly_savings": "Saved This Month",
        "monthly_income": "Monthly Income",
        "monthly_expense": "Monthly Expense",
        "total_income": "Total Income",
        "total_expense": "Total Expense",
        "savings_rate": "Savings",
        "examples_head": "Quick Entry Examples",
        "commands_head": "Commands",
        "miniapp_card_title": "Piggy Bank & Language",
        "miniapp_card_body": "Open Piggy Bank for interactive charts, savings goals, category budgets, and full ledger editing.",
        "balance_title": "Account Summary",
        "today_title": "Today's Summary",
        "week_title": "Last 7 Days Summary",
        "entries_unit": "entries",
        "summary_title": "Monthly Cash Flow Summary",
        "cat_spending_head": "Spending by Category",
        "no_expense_month": "No expenses recorded this month.",
        "budget_title": "Budget Utilization",
        "budget_none": "No monthly budget configured.\nSet one with <code>/budget 300000</code> or per-category inside Piggy Bank.",
        "budget_disabled": "Monthly budget alerts disabled.",
        "budget_invalid": "Invalid amount. Example: <code>/budget 300000</code>",
        "budget_updated": "Monthly Budget Updated",
        "limit_lbl": "Limit",
        "spent_lbl": "Spent",
        "remaining_lbl": "Remaining",
        "over_lbl": "Over Budget",
        "exceeded_tag": "Exceeded",
        "warn80_tag": ">80% Limit",
        "ontrack_tag": "On Track",
        "ledger_title": "Recent Transaction Ledger",
        "no_tx": "No transactions yet. Try sending <code>Coffee 4500</code>.",
        "export_empty": "No transactions to export yet.",
        "export_caption": "Exported <b>{n}</b> transactions to <code>piggybank-statement.csv</code> (UTF-8 BOM).",
        "undo_empty": "Nothing to undo — no transactions found.",
        "undo_done": "Last Entry Removed",
        "currency_usage": "Usage: <code>/currency MMK</code>, <code>/currency USD</code>, <code>/currency AED</code>",
        "currency_updated": "Active currency updated to <b>{cur}</b>.",
        "lang_switched": "Switched language to English.",
        "income_recorded": "Income Recorded",
        "expense_recorded": "Expense Recorded",
        "desc_lbl": "Description",
        "time_lbl": "Date & Time",
        "updated_bal_lbl": "Updated Balance",
        "delete_btn": "Delete Entry",
        "deleted_inline": "Entry deleted · Net Balance restored to <b>{bal}</b>",
        "unknown_cmd": "Unknown command. Send /help for command reference.",
        "unrecognized": "<b>Amount Not Detected</b>\n\nExamples:\n· <code>Coffee 4500</code>  or  <code>+Salary 300000</code>\n· <code>save 50000</code>  or  <code>စုငွေ ၅၀၀၀၀</code>",
        "savings_title": "Piggy Bank Savings Goals",
        "savings_none": "No savings goals yet.\n· Send <code>save 50000</code> or <code>/save 50000 New Phone</code> to deposit.\n· Set a target with <code>/goal New Phone 1000000</code>.",
        "savings_deposited": "Saved to Piggy Bank Goal",
        "savings_withdrawn": "Withdrawn from Savings",
        "goal_saved_lbl": "Goal Saved",
        "goal_target_lbl": "Target",
        "goal_created": "Savings Goal Configured",
        "save_usage": "Usage: <code>/save 50000</code> or <code>/save 50000 New Phone</code>",
        "withdraw_usage": "Usage: <code>/withdraw 20000</code> or <code>/withdraw 20000 New Phone</code>",
        "goal_usage": "Usage: <code>/goal New Phone 1000000</code>",
        "withdraw_insufficient": "Cannot withdraw more than the current saved balance in that goal.",
        "savings_deleted": "Savings entry removed · Spendable Balance restored to <b>{bal}</b>",
    },
}


@contextmanager
def open_db():
    init_db()
    with SessionLocal() as db:
        yield db


BOT_ACCENT_URL = "https://t.me/made4hua_money_manager_bot"


def fmt_amount_plain(amount: Decimal, currency: str, lang: str = "my") -> str:
    cur = currency.upper()
    if cur == "MMK" and amount == amount.to_integral_value():
        num_str = f"{int(amount):,}"
    else:
        num_str = f"{amount:,.2f}"

    if cur == "MMK" and lang == "my":
        return f"{num_str} ကျပ်"
    return f"{num_str} {cur}"


def fmt_amount(amount: Decimal, currency: str, lang: str = "my") -> str:
    return escape(fmt_amount_plain(amount, currency, lang))


def fmt_green(
    amount: Decimal,
    currency: str,
    lang: str = "my",
    sign: str = "",
    bold: bool = True,
) -> str:
    txt = f"{escape(sign)}{fmt_amount(amount, currency, lang)}"
    inner = f"<b>{txt}</b>" if bold else txt
    return f'<a href="{BOT_ACCENT_URL}">{inner}</a>'


def cat_label_plain(name: str | None, lang: str = "my") -> str:
    key = name or "Uncategorized"
    mapping = CATEGORY_LABELS.get(lang, CATEGORY_LABELS["my"])
    return mapping.get(key, key)


def cat_label(name: str | None, lang: str = "my") -> str:
    return escape(cat_label_plain(name, lang))


async def _send_card_or_text(
    message: Message,
    png_bytes: bytes | None,
    fallback_html: str,
    reply_markup=None,
) -> None:
    if png_bytes:
        try:
            photo = BufferedInputFile(png_bytes, filename="piggybank-card.png")
            await message.answer_photo(photo, reply_markup=reply_markup)
            return
        except Exception:
            pass
    await message.answer(fallback_html, reply_markup=reply_markup)


def build_progress_bar(pct: Decimal, width: int = 10) -> str:
    clamped = max(Decimal("0"), min(pct, Decimal("100")))
    filled = int((clamped / Decimal("100") * Decimal(width)).quantize(Decimal("1")))
    filled = max(0, min(width, filled))
    bar = "▰" * filled + "▱" * (width - filled)
    return f"{bar}  {pct:.0f}%"


def build_main_reply_keyboard(lang: str = "my") -> ReplyKeyboardMarkup:
    d = BOT_TEXT[lang]
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=d["rk_summary"]),
                KeyboardButton(text=d["rk_savings"]),
            ],
            [
                KeyboardButton(text=d["rk_budget"]),
                KeyboardButton(text=d["rk_ledger"]),
            ],
            [
                KeyboardButton(text=d["rk_balance"]),
                KeyboardButton(text=d["rk_export"]),
            ],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=d["placeholder"],
    )


def build_mini_app_keyboard(lang: str = "my", include_lang_toggle: bool = False) -> InlineKeyboardMarkup:
    d = BOT_TEXT[lang]
    rows = [
        [
            InlineKeyboardButton(
                text=d["open_app"],
                web_app=WebAppInfo(url=DASHBOARD_URL),
            )
        ]
    ]
    if include_lang_toggle:
        my_lbl = "• မြန်မာ" if lang == "my" else "မြန်မာ"
        en_lbl = "• EN" if lang == "en" else "EN"
        rows.append(
            [
                InlineKeyboardButton(text=my_lbl, callback_data="setlang:my"),
                InlineKeyboardButton(text=en_lbl, callback_data="setlang:en"),
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_receipt_keyboard(
    tx_id: int,
    categories,
    active_cat_id: int | None,
    lang: str = "my",
) -> InlineKeyboardMarkup:
    d = BOT_TEXT[lang]
    cat_Map = CATEGORY_LABELS.get(lang, CATEGORY_LABELS["my"])
    buttons = [
        InlineKeyboardButton(
            text=(
                f"• {cat_Map.get(cat.name, cat.name)}"
                if active_cat_id == cat.id
                else cat_Map.get(cat.name, cat.name)
            ),
            callback_data=f"setcat:{tx_id}:{cat.id}",
        )
        for cat in categories
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    rows.append(
        [
            InlineKeyboardButton(
                text=d["delete_btn"],
                callback_data=f"deltx:{tx_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_budget_notice(db, user, lang: str = "my") -> str:
    d = BOT_TEXT[lang]
    overview = crud.get_budgets_overview(db, user)
    budget = overview["monthly_budget"]
    if not budget or budget <= 0:
        return ""

    spent = overview["total_spent"]
    pct = (spent / budget) * Decimal("100")
    bar = build_progress_bar(pct)

    if spent > budget:
        over = spent - budget
        return (
            f"\n\n<b>{d['budget_title']} · {d['exceeded_tag']}</b>\n"
            f"<code>{bar}</code>\n"
            f"{d['over_lbl']}: {fmt_green(over, user.currency, lang)}"
        )
    if pct >= Decimal("80"):
        rem = budget - spent
        return (
            f"\n\n<b>{d['budget_title']} · {d['warn80_tag']}</b>\n"
            f"<code>{bar}</code>\n"
            f"{d['remaining_lbl']}: {fmt_green(rem, user.currency, lang)}"
        )
    return (
        f"\n\n<code>{bar}</code>\n"
        f"{fmt_green(spent, user.currency, lang, bold=False)} / {fmt_green(budget, user.currency, lang, bold=False)}"
    )


def _build_welcome_text(user, bal: dict, month_sum: dict, lang: str) -> str:
    d = BOT_TEXT[lang]
    cur = user.currency
    inc = month_sum["income"]
    exp = month_sum["expense"]
    savings_pct = max(0, int(((inc - exp) / inc) * 100)) if inc > 0 else 0

    return (
        f"<b>{d['welcome_title']}</b>  ·  <i>{d['savings_rate']} {savings_pct}%</i>\n"
        f"{d['welcome_intro']}\n\n"
        f"{d['net_balance']}: {fmt_green(bal['balance'], cur, lang)}\n"
        f"{d['total_savings']}: {fmt_green(bal['savings'], cur, lang)}\n"
        f"{d['monthly_income']}: {fmt_green(inc, cur, lang, sign='+', bold=False)}\n"
        f"{d['monthly_expense']}: {fmt_green(exp, cur, lang, sign='-', bold=False)}\n\n"
        f"<b>{d['examples_head']}</b>\n"
        "· <code>ကော်ဖီ ၄၅၀၀</code>  |  <code>+လစာ ၃၀၀၀၀၀</code>\n"
        "· <code>စုငွေ ၅၀၀၀၀</code>  |  <code>save 50000 Phone</code>\n\n"
        f"<b>{d['commands_head']}</b>\n"
        "/savings — Savings goals &amp; progress\n"
        "/save <code>50000</code> · /withdraw <code>20000</code> · /goal\n"
        "/summary — Monthly cash flow &amp; categories\n"
        "/budget — Budget utilization &amp; limits\n"
        "/ledger · /balance · /today · /week · /undo\n"
        "/currency <code>MMK</code> · /lang · /export · /dashboard"
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(
            db,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )
        lang = crud.get_user_lang(db, user.id)
        bal = crud.get_balance(db, user.id)
        month_sum = crud.get_monthly_summary(db, user.id)

    d = BOT_TEXT[lang]
    await message.answer(
        _build_welcome_text(user, bal, month_sum, lang),
        reply_markup=build_main_reply_keyboard(lang),
    )
    await message.answer(
        f"<b>{d['miniapp_card_title']}</b>\n{d['miniapp_card_body']}",
        reply_markup=build_mini_app_keyboard(lang, include_lang_toggle=True),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await cmd_start(message)


@router.message(Command("lang"))
async def cmd_lang(message: Message) -> None:
    parts = (message.text or "").split()
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        current = crud.get_user_lang(db, user.id)
        if len(parts) >= 2 and parts[1].lower() in {"my", "mm", "en"}:
            target = "en" if parts[1].lower() == "en" else "my"
        else:
            target = "en" if current == "my" else "my"
        lang = crud.set_user_lang(db, user.id, target)

    d = BOT_TEXT[lang]
    await message.answer(
        d["lang_switched"],
        reply_markup=build_main_reply_keyboard(lang),
    )


@router.message(Command("balance"))
async def cmd_balance(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        data = crud.get_balance(db, user.id)

    d = BOT_TEXT[lang]
    cur = user.currency
    net = data["balance"]
    sign = "+" if net > 0 else ""
    await message.answer(
        f"<b>{d['balance_title']}</b>\n\n"
        f"{d['net_balance']}\n{fmt_green(net, cur, lang, sign=sign)}\n"
        f"{d['total_savings']}: {fmt_green(data['savings'], cur, lang)}\n\n"
        f"{d['total_income']}:  {fmt_green(data['income'], cur, lang, sign='+', bold=False)}\n"
        f"{d['total_expense']}: {fmt_green(data['expense'], cur, lang, sign='-', bold=False)}",
        reply_markup=build_mini_app_keyboard(lang),
    )


@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        data = crud.get_period_summary(db, user.id, days=1)

    d = BOT_TEXT[lang]
    cur = user.currency
    await message.answer(
        f"<b>{d['today_title']}</b>  <i>({data['count']} {d['entries_unit']})</i>\n\n"
        f"{fmt_green(data['income'], cur, lang, sign='+', bold=False)}\n"
        f"{fmt_green(data['expense'], cur, lang, sign='-', bold=False)}\n"
        f"{d['net_balance']}: {fmt_green(data['balance'], cur, lang)}"
    )


@router.message(Command("week"))
async def cmd_week(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        data = crud.get_period_summary(db, user.id, days=7)

    d = BOT_TEXT[lang]
    cur = user.currency
    await message.answer(
        f"<b>{d['week_title']}</b>  <i>({data['count']} {d['entries_unit']})</i>\n\n"
        f"{fmt_green(data['income'], cur, lang, sign='+', bold=False)}\n"
        f"{fmt_green(data['expense'], cur, lang, sign='-', bold=False)}\n"
        f"{d['net_balance']}: {fmt_green(data['balance'], cur, lang)}"
    )


@router.message(Command("month", "summary"))
async def cmd_month(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        summary = crud.get_monthly_summary(db, user.id)
        budgets_info = crud.get_budgets_overview(db, user)

    d = BOT_TEXT[lang]
    cur = user.currency
    period_str = f"{summary['year']}-{summary['month']:02d}"
    lines = [
        f"<b>{d['summary_title']} · {period_str}</b>\n",
        f"{d['monthly_income']}:  {fmt_green(summary['income'], cur, lang, sign='+', bold=False)}",
        f"{d['monthly_expense']}: {fmt_green(summary['expense'], cur, lang, sign='-', bold=False)}",
        f"{d['monthly_savings']}: {fmt_green(summary['savings'], cur, lang, bold=False)}",
        f"{d['net_balance']}:      {fmt_green(summary['balance'], cur, lang)}",
    ]

    eff_budget = budgets_info["monthly_budget"]
    budget_card_sec = None
    if eff_budget and eff_budget > 0:
        pct = (summary["expense"] / eff_budget) * Decimal("100")
        bar = build_progress_bar(pct)
        tag = (
            d["exceeded_tag"]
            if summary["expense"] > eff_budget
            else (d["warn80_tag"] if pct >= 80 else d["ontrack_tag"])
        )
        lines.extend(
            [
                "",
                f"<b>{d['budget_title']}</b> · <i>{tag}</i>",
                f"<code>{bar}</code>",
                f"{fmt_green(summary['expense'], cur, lang, bold=False)} / {fmt_green(eff_budget, cur, lang, bold=False)}",
            ]
        )
        budget_card_sec = {
            "title": d["budget_title"],
            "tag": tag,
            "pct": pct,
            "spent_val": fmt_amount_plain(summary["expense"], cur, lang),
            "limit_val": fmt_amount_plain(eff_budget, cur, lang),
        }

    cat_card_rows: list[tuple[str, str, str]] = []
    if summary["expense_by_category"]:
        lines.append(f"\n<b>{d['cat_spending_head']}</b>")
        total_exp = summary["expense"] or Decimal("1")
        for cat_name, total in summary["expense_by_category"]:
            share = (
                (total / total_exp) * Decimal("100")
                if summary["expense"] > 0
                else Decimal("0")
            )
            lines.append(
                f"· {cat_label(cat_name, lang)} — {fmt_green(total, cur, lang)} <i>({share:.0f}%)</i>"
            )
            cat_card_rows.append(
                (
                    cat_label_plain(cat_name, lang),
                    fmt_amount_plain(total, cur, lang),
                    f"{share:.0f}%",
                )
            )
    else:
        lines.append(f"\n<i>{d['no_expense_month']}</i>")

    png = render_monthly_summary_card(
        title=d["summary_title"],
        period_str=period_str,
        income_lbl=d["monthly_income"],
        income_val=f"+{fmt_amount_plain(summary['income'], cur, lang)}",
        expense_lbl=d["monthly_expense"],
        expense_val=f"-{fmt_amount_plain(summary['expense'], cur, lang)}",
        savings_lbl=d["monthly_savings"],
        savings_val=fmt_amount_plain(summary["savings"], cur, lang),
        balance_lbl=d["net_balance"],
        balance_val=fmt_amount_plain(summary["balance"], cur, lang),
        budget_section=budget_card_sec,
        cat_head=d["cat_spending_head"],
        categories=cat_card_rows,
        no_expense_text=d["no_expense_month"],
    )
    await _send_card_or_text(
        message,
        png,
        "\n".join(lines),
        reply_markup=build_mini_app_keyboard(lang),
    )


@router.message(Command("budget"))
async def cmd_budget(message: Message) -> None:
    parts = (message.text or "").split()

    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]

        if len(parts) < 2:
            info = crud.get_budgets_overview(db, user)
            eff_budget = info["monthly_budget"]
            cat_with_limits = [c for c in info["categories"] if c["monthly_limit"]]

            if not eff_budget and not cat_with_limits:
                await message.answer(
                    f"<b>{d['budget_title']}</b>\n\n{d['budget_none']}",
                    reply_markup=build_mini_app_keyboard(lang),
                )
                return

            lines = [f"<b>{d['budget_title']}</b>\n"]
            if eff_budget and eff_budget > 0:
                spent = info["total_spent"]
                pct = (spent / eff_budget) * Decimal("100")
                bar = build_progress_bar(pct)
                diff = eff_budget - spent
                diff_lbl = d["remaining_lbl"] if diff >= 0 else d["over_lbl"]
                lines.extend(
                    [
                        f"<code>{bar}</code>",
                        f"{d['spent_lbl']}: {fmt_green(spent, user.currency, lang, bold=False)} / {fmt_green(eff_budget, user.currency, lang, bold=False)}",
                        f"{diff_lbl}: {fmt_green(abs(diff), user.currency, lang)}",
                    ]
                )

            if cat_with_limits:
                lines.append("")
                for item in cat_with_limits:
                    c_spent = item["spent"]
                    c_lim = item["monthly_limit"]
                    c_pct = (c_spent / c_lim) * Decimal("100")
                    raw_flag = (
                        d["exceeded_tag"]
                        if c_spent > c_lim
                        else (d["warn80_tag"] if c_pct >= 80 else "")
                    )
                    flag = f" · <i>{raw_flag}</i>" if raw_flag else ""
                    lines.append(
                        f"· <b>{cat_label(item['category'], lang)}</b>{flag}\n"
                        f"  {fmt_green(c_spent, user.currency, lang, bold=False)} / {fmt_green(c_lim, user.currency, lang, bold=False)} <i>({c_pct:.0f}%)</i>"
                    )

            await message.answer(
                "\n".join(lines),
                reply_markup=build_mini_app_keyboard(lang),
            )
            return

        arg = parts[1].strip().translate(MYANMAR_DIGITS).lower()
        if arg in {"off", "0", "none", "clear", "disable"}:
            crud.set_monthly_budget(db, user.id, None)
            await message.answer(d["budget_disabled"])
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
            await message.answer(d["budget_invalid"])
            return

        crud.set_monthly_budget(db, user.id, budget_val)
        summary = crud.get_monthly_summary(db, user.id)
        pct = (summary["expense"] / budget_val) * Decimal("100")
        bar = build_progress_bar(pct)
        await message.answer(
            f"<b>{d['budget_updated']}</b>\n\n"
            f"{d['limit_lbl']}: {fmt_green(budget_val, user.currency, lang)}\n"
            f"<code>{bar}</code>"
        )


@router.message(Command("export"))
async def cmd_export(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=5000)
        sav = crud.get_savings_overview(db, user, entry_limit=2000)

    d = BOT_TEXT[lang]
    if not txs and not sav["recent_entries"]:
        await message.answer(d["export_empty"])
        return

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
    doc = BufferedInputFile(csv_bytes, filename="piggybank-statement.csv")
    await message.answer_document(
        doc,
        caption=d["export_caption"].format(n=len(combined_rows)),
    )


@router.message(Command("history", "ledger"))
async def cmd_history(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        txs = crud.get_recent_transactions(db, user.id, limit=10)

    d = BOT_TEXT[lang]
    if not txs:
        await message.answer(d["no_tx"])
        return

    rows = []
    for tx in txs:
        sign = "+" if tx.type == "income" else "-"
        cat_name = tx.category.name if tx.category else "Uncategorized"
        date_str = to_local_dt(tx.created_at).strftime("%b %d, %H:%M")
        desc_plain = tx.note if tx.note else cat_label_plain(cat_name, lang)
        rows.append(
            f"<b>{escape(desc_plain)}</b>  ·  {fmt_green(tx.amount, user.currency, lang, sign=sign)}\n"
            f"<i>{cat_label(cat_name, lang)} · {date_str}</i>"
        )

    await message.answer(
        f"<b>{d['ledger_title']}</b>\n\n" + "\n\n".join(rows),
        reply_markup=build_mini_app_keyboard(lang),
    )


@router.message(Command("undo"))
async def cmd_undo(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        deleted = crud.delete_last_transaction(db, user.id)
        bal = crud.get_balance(db, user.id) if deleted else None

    d = BOT_TEXT[lang]
    if not deleted:
        await message.answer(d["undo_empty"])
        return

    sign = "+" if deleted.type == "income" else "-"
    cat_name = deleted.category.name if deleted.category else "Uncategorized"
    note_str = f" · <i>{escape(deleted.note)}</i>" if deleted.note else ""
    await message.answer(
        f"<b>{d['undo_done']}</b>\n"
        f"{fmt_green(deleted.amount, user.currency, lang, sign=sign, bold=False)} · {cat_label(cat_name, lang)}{note_str}\n"
        f"{d['net_balance']}: {fmt_green(bal['balance'], user.currency, lang)}"
    )


@router.message(Command("currency"))
async def cmd_currency(message: Message) -> None:
    parts = (message.text or "").split()
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]
        if len(parts) < 2:
            await message.answer(d["currency_usage"])
            return
        new_currency = parts[1].strip().upper()[:10]
        crud.set_user_currency(db, user.id, new_currency)

    await message.answer(d["currency_updated"].format(cur=escape(new_currency)))


@router.message(Command("dashboard"))
async def cmd_dashboard(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)

    d = BOT_TEXT[lang]
    await message.answer(
        f"<b>{d['miniapp_card_title']}</b>\n{d['miniapp_card_body']}",
        reply_markup=build_mini_app_keyboard(lang, include_lang_toggle=True),
    )


def _parse_amount_and_label(raw_args: str) -> tuple[Decimal | None, str | None]:
    normalized = raw_args.strip().translate(MYANMAR_DIGITS)
    if not normalized:
        return None, None
    match = AMOUNT_PATTERN.search(normalized)
    if not match:
        return None, normalized[:100]
    amt = _to_decimal(match.group(1), match.group(2))
    rest = (normalized[: match.start()] + " " + normalized[match.end() :]).strip()
    return amt, (rest[:100] if rest else None)


def build_savings_receipt_keyboard(
    entry_id: int,
    goals,
    active_goal_id: int,
    lang: str = "my",
    allow_goal_switch: bool = True,
) -> InlineKeyboardMarkup:
    d = BOT_TEXT[lang]
    rows = []
    if allow_goal_switch and len(goals) > 1:
        btns = [
            InlineKeyboardButton(
                text=f"• {g.name}" if g.id == active_goal_id else g.name,
                callback_data=f"setgoal:{entry_id}:{g.id}",
            )
            for g in goals
        ]
        rows.extend([btns[i : i + 2] for i in range(0, len(btns), 2)])
    rows.append(
        [
            InlineKeyboardButton(
                text=d["delete_btn"],
                callback_data=f"delsav:{entry_id}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _format_savings_receipt(
    entry,
    goal_saved: Decimal,
    goal_target: Decimal | None,
    currency: str,
    net_balance: Decimal,
    lang: str,
) -> str:
    d = BOT_TEXT[lang]
    is_dep = entry.action == "deposit"
    header = d["savings_deposited"] if is_dep else d["savings_withdrawn"]
    sign = "+" if is_dep else "-"
    goal_name = escape(entry.goal.name if entry.goal else "Savings")
    ts = to_local_dt(entry.created_at).strftime("%b %d, %H:%M")

    progress_block = ""
    if goal_target and goal_target > 0:
        pct = (goal_saved / goal_target) * Decimal("100")
        bar = build_progress_bar(pct)
        progress_block = (
            f"\n<code>{bar}</code>\n"
            f"{fmt_green(goal_saved, currency, lang, bold=False)} / {fmt_green(goal_target, currency, lang, bold=False)}"
        )

    return (
        f"<b>{header}</b>\n"
        f"<b>{goal_name}</b>  ·  {fmt_green(entry.amount, currency, lang, sign=sign)}\n\n"
        f"{d['goal_saved_lbl']}: {fmt_green(goal_saved, currency, lang)}\n"
        f"{d['time_lbl']}: <code>{ts}</code>\n"
        f"{d['updated_bal_lbl']}: {fmt_green(net_balance, currency, lang)}"
        f"{progress_block}"
    )


@router.message(Command("savings"))
async def cmd_savings(message: Message) -> None:
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        overview = crud.get_savings_overview(db, user)

    d = BOT_TEXT[lang]
    cur = user.currency
    if not overview["goals"]:
        await message.answer(
            f"<b>{d['savings_title']}</b>\n\n{d['savings_none']}",
            reply_markup=build_mini_app_keyboard(lang),
        )
        return

    lines = [
        f"<b>{d['savings_title']}</b>\n",
        f"{d['total_savings']}: {fmt_green(overview['total_saved'], cur, lang)}",
        f"{d['net_balance']}: {fmt_green(overview['spendable_balance'], cur, lang)}",
        "",
    ]
    for g in overview["goals"]:
        g_name = escape(g["name"])
        g_saved = g["saved_amount"]
        g_target = g["target_amount"]
        if g_target and g_target > 0:
            pct = (g_saved / g_target) * Decimal("100")
            bar = build_progress_bar(pct)
            lines.append(
                f"· <b>{g_name}</b>\n"
                f"  <code>{bar}</code>\n"
                f"  {fmt_green(g_saved, cur, lang, bold=False)} / {fmt_green(g_target, cur, lang, bold=False)}"
            )
        else:
            lines.append(
                f"· <b>{g_name}</b> — {fmt_green(g_saved, cur, lang)}"
            )

    await message.answer(
        "\n".join(lines),
        reply_markup=build_mini_app_keyboard(lang),
    )


@router.message(Command("goal"))
async def cmd_goal(message: Message) -> None:
    raw_args = (message.text or "").partition(" ")[2].strip()
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]

        if not raw_args:
            await message.answer(d["goal_usage"])
            return

        target_amt, goal_name = _parse_amount_and_label(raw_args)
        if not goal_name:
            await message.answer(d["goal_usage"])
            return

        goal = crud.get_or_create_savings_goal(
            db, user.id, goal_name=goal_name, lang=lang, target_amount=target_amt
        )
        saved = crud.get_goal_saved_amount(db, user.id, goal.id)

    lines = [
        f"<b>{d['goal_created']}</b>\n",
        f"<b>{escape(goal.name)}</b>",
        f"{d['goal_saved_lbl']}: {fmt_green(saved, user.currency, lang)}",
    ]
    if goal.target_amount and goal.target_amount > 0:
        pct = (saved / goal.target_amount) * Decimal("100")
        lines.append(
            f"{d['goal_target_lbl']}: {fmt_green(goal.target_amount, user.currency, lang)}"
        )
        lines.append(f"<code>{build_progress_bar(pct)}</code>")

    await message.answer("\n".join(lines), reply_markup=build_mini_app_keyboard(lang))


@router.message(Command("save"))
async def cmd_save(message: Message) -> None:
    raw_args = (message.text or "").partition(" ")[2].strip()
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]

        amt, goal_name = _parse_amount_and_label(raw_args)
        if amt is None:
            await message.answer(d["save_usage"])
            return

        goal = crud.get_or_create_savings_goal(db, user.id, goal_name=goal_name, lang=lang)
        entry = crud.add_savings_entry(db, user.id, goal.id, "deposit", amt, note=goal_name)
        goal_saved = crud.get_goal_saved_amount(db, user.id, goal.id)
        goal_target = goal.target_amount
        bal = crud.get_balance(db, user.id)
        all_goals = crud.get_savings_goals(db, user.id)

    await message.answer(
        _format_savings_receipt(
            entry, goal_saved, goal_target, user.currency, bal["balance"], lang
        ),
        reply_markup=build_savings_receipt_keyboard(
            entry.id, all_goals, active_goal_id=goal.id, lang=lang
        ),
    )


@router.message(Command("withdraw"))
async def cmd_withdraw(message: Message) -> None:
    raw_args = (message.text or "").partition(" ")[2].strip()
    with open_db() as db:
        user = crud.get_or_create_user(db, message.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]

        amt, goal_name = _parse_amount_and_label(raw_args)
        if amt is None:
            await message.answer(d["withdraw_usage"])
            return

        goal = crud.get_or_create_savings_goal(db, user.id, goal_name=goal_name, lang=lang)
        try:
            entry = crud.add_savings_entry(db, user.id, goal.id, "withdraw", amt, note=goal_name)
        except ValueError:
            await message.answer(d["withdraw_insufficient"])
            return

        goal_saved = crud.get_goal_saved_amount(db, user.id, goal.id)
        goal_target = goal.target_amount
        bal = crud.get_balance(db, user.id)
        all_goals = crud.get_savings_goals(db, user.id)

    await message.answer(
        _format_savings_receipt(
            entry, goal_saved, goal_target, user.currency, bal["balance"], lang
        ),
        reply_markup=build_savings_receipt_keyboard(
            entry.id, all_goals, active_goal_id=goal.id, lang=lang, allow_goal_switch=False
        ),
    )


# Persistent Reply Keyboard quick-tap handlers (bilingual + legacy cached buttons, registered BEFORE F.text)
@router.message(
    F.text.in_({"လစဉ် အကျဉ်းချုပ်", "Monthly Summary", "Month", "📊 Month"})
)
async def btn_month(message: Message) -> None:
    await cmd_month(message)


@router.message(
    F.text.in_({"ဘတ်ဂျက် စစ်ဆေးရန်", "Budget Limits", "Budget"})
)
async def btn_budget(message: Message) -> None:
    await cmd_budget(message)


@router.message(
    F.text.in_({"ငွေစာရင်း မှတ်တမ်း", "Recent Ledger", "History", "🧾 History"})
)
async def btn_history(message: Message) -> None:
    await cmd_history(message)


@router.message(
    F.text.in_({"CSV ထုတ်ယူရန်", "Export CSV", "Export", "📤 Export"})
)
async def btn_export(message: Message) -> None:
    await cmd_export(message)


@router.message(
    F.text.in_({"စုဗူး / စုငွေ", "Savings", "စုဗူး", "စုငွေ"})
)
async def btn_savings(message: Message) -> None:
    await cmd_savings(message)


@router.message(
    F.text.in_({"Balance", "💰 Balance", "လက်ကျန်ငွေ", "သုံးစွဲနိုင်သော လက်ကျန်ငွေ", "Net Balance", "Spendable Balance"})
)
async def btn_balance(message: Message) -> None:
    await cmd_balance(message)


@router.message(F.text.in_({"Today", "📅 Today", "ယနေ့"}))
async def btn_today(message: Message) -> None:
    await cmd_today(message)


@router.message(F.text.in_({"Dashboard", "📱 Dashboard", "Piggy Bank"}))
async def btn_dashboard(message: Message) -> None:
    await cmd_dashboard(message)


def _format_receipt_message(
    tx, currency: str, net_balance: Decimal, budget_notice: str, lang: str
) -> str:
    d = BOT_TEXT[lang]
    is_inc = tx.type == "income"
    header = d["income_recorded"] if is_inc else d["expense_recorded"]
    sign = "+" if is_inc else "-"
    cat_name = tx.category.name if tx.category else "Uncategorized"
    desc = escape(tx.note) if tx.note else cat_label(cat_name, lang)
    ts = to_local_dt(tx.created_at).strftime("%b %d, %H:%M")

    return (
        f"<b>{header}</b>\n"
        f"<b>{cat_label(cat_name, lang)}</b>  ·  {fmt_green(tx.amount, currency, lang, sign=sign)}\n\n"
        f"{d['desc_lbl']}: <b>{desc}</b>\n"
        f"{d['time_lbl']}: <code>{ts}</code>\n"
        f"{d['updated_bal_lbl']}: {fmt_green(net_balance, currency, lang)}"
        f"{budget_notice}"
    )


# Catch-all text handler MUST remain last so commands and menu buttons match first
@router.message(F.text)
async def handle_entry(message: Message) -> None:
    raw_text = (message.text or "").strip()
    with open_db() as db:
        user = crud.get_or_create_user(
            db,
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]

        if raw_text.startswith("/"):
            await message.answer(d["unknown_cmd"])
            return

        parsed = parse_message(raw_text)
        if not parsed:
            await message.answer(d["unrecognized"])
            return

        tx_type, amount, clean_note = parsed
        if tx_type == "savings":
            goal = crud.get_or_create_savings_goal(
                db, user.id, goal_name=clean_note, lang=lang
            )
            entry = crud.add_savings_entry(
                db, user.id, goal.id, "deposit", amount, note=clean_note
            )
            goal_saved = crud.get_goal_saved_amount(db, user.id, goal.id)
            goal_target = goal.target_amount
            bal = crud.get_balance(db, user.id)
            all_goals = crud.get_savings_goals(db, user.id)

            await message.answer(
                _format_savings_receipt(
                    entry, goal_saved, goal_target, user.currency, bal["balance"], lang
                ),
                reply_markup=build_savings_receipt_keyboard(
                    entry.id, all_goals, active_goal_id=goal.id, lang=lang
                ),
            )
            return

        tx = crud.create_transaction(db, user.id, tx_type, amount, clean_note)
        bal = crud.get_balance(db, user.id)
        categories = crud.get_categories(db, user.id, tx_type)
        budget_notice = (
            build_budget_notice(db, user, lang) if tx_type == "expense" else ""
        )

    keyboard = build_receipt_keyboard(
        tx.id, categories, active_cat_id=tx.category_id, lang=lang
    )
    await message.answer(
        _format_receipt_message(
            tx, user.currency, bal["balance"], budget_notice, lang
        ),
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

    with open_db() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        tx = crud.update_transaction_category(db, user.id, tx_id, cat_id)
        if not tx:
            await callback.answer("Transaction not found.", show_alert=True)
            return
        bal = crud.get_balance(db, user.id)
        categories = crud.get_categories(db, user.id, tx.type)
        budget_notice = (
            build_budget_notice(db, user, lang) if tx.type == "expense" else ""
        )

    cat_name = tx.category.name if tx.category else "Uncategorized"
    localized_cat = CATEGORY_LABELS.get(lang, CATEGORY_LABELS["my"]).get(cat_name, cat_name)
    keyboard = build_receipt_keyboard(
        tx.id, categories, active_cat_id=tx.category_id, lang=lang
    )

    try:
        await callback.message.edit_text(
            _format_receipt_message(
                tx, user.currency, bal["balance"], budget_notice, lang
            ),
            reply_markup=keyboard,
        )
        await callback.answer(localized_cat)
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            await callback.answer(localized_cat)
        else:
            raise


@router.callback_query(F.data.startswith("deltx:"))
async def handle_delete_tx_callback(callback: CallbackQuery) -> None:
    try:
        _, tx_id_str = (callback.data or "").split(":")
        tx_id = int(tx_id_str)
    except ValueError:
        await callback.answer("Invalid action.", show_alert=True)
        return

    with open_db() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        deleted = crud.delete_transaction(db, user.id, tx_id)
        if not deleted:
            await callback.answer("Already deleted.", show_alert=True)
            return
        bal = crud.get_balance(db, user.id)

    d = BOT_TEXT[lang]
    restored = fmt_green(bal["balance"], user.currency, lang, bold=False)
    msg_html = d["deleted_inline"].format(bal=restored)
    try:
        if callback.message.photo:
            await callback.message.delete()
            await callback.message.answer(msg_html)
        else:
            await callback.message.edit_text(msg_html)
    except TelegramBadRequest:
        pass
    await callback.answer("Deleted")


@router.callback_query(F.data.startswith("setlang:"))
async def handle_set_lang_callback(callback: CallbackQuery) -> None:
    target = (callback.data or "").split(":")[-1]
    if target not in {"my", "en"}:
        await callback.answer()
        return

    with open_db() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        lang = crud.set_user_lang(db, user.id, target)

    d = BOT_TEXT[lang]
    try:
        await callback.message.edit_text(
            f"<b>{d['miniapp_card_title']}</b>\n{d['miniapp_card_body']}",
            reply_markup=build_mini_app_keyboard(lang, include_lang_toggle=True),
        )
    except TelegramBadRequest:
        pass
    await callback.message.answer(
        d["lang_switched"],
        reply_markup=build_main_reply_keyboard(lang),
    )
    await callback.answer(d["lang_switched"])


@router.callback_query(F.data.startswith("setgoal:"))
async def handle_change_savings_goal(callback: CallbackQuery) -> None:
    try:
        _, entry_id_str, goal_id_str = (callback.data or "").split(":")
        entry_id, goal_id = int(entry_id_str), int(goal_id_str)
    except ValueError:
        await callback.answer("Invalid selection.", show_alert=True)
        return

    with open_db() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        entry = crud.move_savings_entry_goal(db, user.id, entry_id, goal_id)
        if not entry:
            await callback.answer("Savings entry not found.", show_alert=True)
            return
        goal_saved = crud.get_goal_saved_amount(db, user.id, entry.goal_id)
        goal_target = entry.goal.target_amount if entry.goal else None
        bal = crud.get_balance(db, user.id)
        all_goals = crud.get_savings_goals(db, user.id)

    goal_name = entry.goal.name if entry.goal else "Savings"
    kb = build_savings_receipt_keyboard(
        entry.id, all_goals, active_goal_id=entry.goal_id, lang=lang
    )
    try:
        await callback.message.edit_text(
            _format_savings_receipt(
                entry, goal_saved, goal_target, user.currency, bal["balance"], lang
            ),
            reply_markup=kb,
        )
    except TelegramBadRequest:
        pass
    await callback.answer(goal_name)


@router.callback_query(F.data.startswith("delsav:"))
async def handle_delete_savings_callback(callback: CallbackQuery) -> None:
    try:
        _, entry_id_str = (callback.data or "").split(":")
        entry_id = int(entry_id_str)
    except ValueError:
        await callback.answer("Invalid action.", show_alert=True)
        return

    with open_db() as db:
        user = crud.get_or_create_user(db, callback.from_user.id)
        lang = crud.get_user_lang(db, user.id)
        d = BOT_TEXT[lang]
        try:
            deleted = crud.delete_savings_entry(db, user.id, entry_id)
        except ValueError as exc:
            await callback.answer(str(exc), show_alert=True)
            return
        if not deleted:
            await callback.answer("Already deleted.", show_alert=True)
            return
        bal = crud.get_balance(db, user.id)

    restored = fmt_green(bal["balance"], user.currency, lang, bold=False)
    msg_html = d["savings_deleted"].format(bal=restored)
    try:
        if callback.message.photo:
            await callback.message.delete()
            await callback.message.answer(msg_html)
        else:
            await callback.message.edit_text(msg_html)
    except TelegramBadRequest:
        pass
    await callback.answer("Deleted")
