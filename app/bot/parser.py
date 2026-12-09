import re
from decimal import Decimal, InvalidOperation

MYANMAR_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")

QUICK_ENTRY_PATTERN = re.compile(
    r"^([+-])\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)([kmKM]?)(?:\s+(.*))?$"
)

AMOUNT_PATTERN = re.compile(
    r"(?<!\w)(\d+(?:,\d{3})*(?:\.\d{1,2})?)([kmKM]?)(?!\w)"
)

INCOME_KEYWORDS = {
    "got", "received", "receive", "earned", "earn", "income", "salary",
    "bonus", "refund", "won", "gift", "allowance", "freelance", "pocket money",
    "paid me", "tipped", "dividend",
    "လစာ", "ဝင်ငွေ", "ရတယ်", "ရ", "ရရှိ", "ဘောနပ်စ်", "မုန့်ဖိုး", "လက်ဆောင်", "အမြတ်",
}

EXPENSE_KEYWORDS = {
    "spent", "spend", "paid", "pay", "bought", "buy", "cost", "used",
    "expense", "bill", "ordered", "order", "ate", "drank", "took",
    "lunch", "dinner", "breakfast", "coffee", "grab", "taxi", "bus", "rent",
    "သုံး", "ပေး", "ဝယ်", "စား", "သောက်", "မှာ", "ကုန်", "ကျ",
    "ထမင်း", "ဟင်း", "ကော်ဖီ", "လက်ဖက်ရည်", "မုန့်", "ကားခ", "တက္ကစီ",
    "ဖုန်းဘေလ်", "ဘေလ်", "မီးခ", "ရေခ", "အိမ်လခ", "ဈေး", "ဆေး",
}

STOP_WORDS = {
    "i", "me", "my", "got", "received", "receive", "earned", "earn",
    "spent", "spend", "paid", "pay", "bought", "buy", "ordered", "order",
    "as", "for", "on", "in", "at", "to", "from", "a", "an", "the", "of",
    "mmk", "usd", "aed", "ks", "kyat", "kyats", "baht", "dollars",
    "ကျပ်", "တယ်", "ပါ", "နှင့်", "နဲ့", "ကို", "က", "မှာ", "ဖို့",
}


def _to_decimal(raw_number: str, suffix: str) -> Decimal | None:
    try:
        value = Decimal(raw_number.replace(",", ""))
        suffix_lower = suffix.lower()
        if suffix_lower == "k":
            value *= Decimal("1000")
        elif suffix_lower == "m":
            value *= Decimal("1000000")
        if value <= 0:
            return None
        return value.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _clean_note(text: str, amount_span: tuple[int, int]) -> str | None:
    without_amount = (text[: amount_span[0]] + " " + text[amount_span[1] :]).strip()
    tokens = re.findall(r"[A-Za-z0-9\u1000-\u109F'-]+", without_amount)
    filtered = [t for t in tokens if t.lower() not in STOP_WORDS]
    note = " ".join(filtered).strip()
    return note[:255] if note else None


def _contains_keyword(lower_text: str, keywords: set[str]) -> bool:
    for kw in keywords:
        if kw.isascii():
            if re.search(rf"\b{re.escape(kw)}\b", lower_text):
                return True
        else:
            if kw in lower_text:
                return True
    return False


def parse_message(text: str) -> tuple[str, Decimal, str | None] | None:
    stripped = text.strip().translate(MYANMAR_DIGITS)
    if not stripped:
        return None

    # 1. Quick entry: -5000 lunch, +300k salary, -၅၀၀၀ ကော်ဖီ
    quick = QUICK_ENTRY_PATTERN.match(stripped)
    if quick:
        sign, raw_num, suffix, note = quick.groups()
        amount = _to_decimal(raw_num, suffix)
        if amount is None:
            return None
        tx_type = "income" if sign == "+" else "expense"
        return tx_type, amount, (note.strip()[:255] if note and note.strip() else None)

    # 2. Natural language entry (English or Myanmar)
    amount_match = AMOUNT_PATTERN.search(stripped)
    if not amount_match:
        return None

    amount = _to_decimal(amount_match.group(1), amount_match.group(2))
    if amount is None:
        return None

    lower_text = stripped.lower()
    is_income = _contains_keyword(lower_text, INCOME_KEYWORDS)
    is_expense = _contains_keyword(lower_text, EXPENSE_KEYWORDS)

    if is_income and not is_expense:
        tx_type = "income"
    elif is_expense:
        tx_type = "expense"
    else:
        return None

    note = _clean_note(stripped, amount_match.span())
    return tx_type, amount, note