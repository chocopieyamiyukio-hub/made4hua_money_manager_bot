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
    "paid me", "tipped", "dividend", "deposit", "invoice",
    "လစာ", "ဝင်ငွေ", "ရတယ်", "ရရှိ", "ရငွေ", "ရတာ", "ဘောနပ်စ်", "ဘောနပ်",
    "မုန့်ဖိုး", "လက်ဆောင်", "အမြတ်", "အချိန်ပိုင်း",
}

SAVINGS_KEYWORDS = {
    "save", "saved", "saving", "savings", "piggy", "piggybank",
    "စုငွေ", "စုဗူး", "ပိုက်ဆံစု", "ငွေစု", "စုမယ်", "စုတယ်", "စုထား", "စုဆောင်း",
}

EXPENSE_KEYWORDS = {
    "spent", "spend", "paid", "pay", "bought", "buy", "cost", "used",
    "expense", "bill", "ordered", "order", "ate", "drank", "took",
    "lunch", "dinner", "breakfast", "coffee", "tea", "cafe", "food", "snack",
    "rice", "noodle", "restaurant", "grab", "taxi", "bus", "uber", "fuel",
    "gas", "ride", "parking", "transport", "rent", "wifi", "wi-fi", "internet",
    "electric", "electricity", "water", "phone", "topup", "utility", "utilities",
    "shop", "shopping", "market", "supermarket", "mall", "clothes", "shoes",
    "medicine", "clinic", "hospital", "doctor", "pharmacy", "gym",
    "သုံး", "ပေး", "ဝယ်", "စား", "သောက်", "မှာ", "ကုန်", "ကျ",
    "ထမင်း", "ဟင်း", "ကော်ဖီ", "လက်ဖက်ရည်", "မနက်စာ", "နေ့လည်စာ",
    "နေ့လယ်စာ", "ညစာ", "အစား", "ကားခ", "စီးခ", "တက္ကစီ", "ဘတ်စ်", "ဓာတ်ဆီ",
    "ဆီ", "ရထား", "လမ်းစရိတ်", "ဖုန်းဘေလ်", "ဘေလ်", "မီးခ", "မီတာ", "မီတာခ",
    "ရေခ", "အိမ်လခ", "အင်တာနက်", "ဝိုင်ဖိုင်", "ဈေး", "စျေး", "စူပါမားကတ်",
    "အဝတ်", "အင်္ကျီ", "ဖိနပ်", "ဆေး", "ဆေးခန်း", "ဆေးရုံ", "အားကစား",
}

STOP_WORDS = {
    "i", "me", "my", "got", "received", "receive", "earned", "earn",
    "spent", "spend", "paid", "pay", "bought", "buy", "ordered", "order",
    "as", "for", "on", "in", "at", "to", "from", "a", "an", "the", "of",
    "mmk", "usd", "aed", "ks", "kyat", "kyats", "baht", "dollars",
    "ကျပ်", "တယ်", "ပါ", "နှင့်", "နဲ့", "ကို", "က", "မှာ", "ဖို့", "ရတယ်",
}


def _to_decimal(raw_number: str, suffix: str) -> Decimal | None:
    try:
        value = Decimal(raw_number.replace(",", ""))
        suffix_lower = suffix.lower()
        if suffix_lower == "k":
            value *= Decimal("1000")
        elif suffix_lower == "m":
            value *= Decimal("1000000")
        if value <= 0 or value >= Decimal("10000000000"):
            return None
        return value.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _clean_note(text: str, amount_span: tuple[int, int], strip_savings_words: bool = False) -> str | None:
    without_amount = (text[: amount_span[0]] + " " + text[amount_span[1] :]).strip()
    without_sign = re.sub(r"^[+-]\s*", "", without_amount)
    tokens = re.findall(r"[A-Za-z0-9\u1000-\u109F'-]+", without_sign)
    blocked = STOP_WORDS | SAVINGS_KEYWORDS if strip_savings_words else STOP_WORDS
    filtered = [t for t in tokens if t.lower() not in blocked]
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
    if not stripped or stripped.startswith("/"):
        return None

    # 1. Quick sign-first entry: -5000 lunch, +300k salary, -၅၀၀၀ ကော်ဖီ
    quick = QUICK_ENTRY_PATTERN.match(stripped)
    if quick:
        sign, raw_num, suffix, note = quick.groups()
        amount = _to_decimal(raw_num, suffix)
        if amount is None:
            return None
        tx_type = "income" if sign == "+" else "expense"
        return tx_type, amount, (note.strip()[:255] if note and note.strip() else None)

    # 2. Sign + label + amount (e.g. "+လစာ ၃၀၀၀၀၀", "+Freelance 150000", "-ကော်ဖီ ၄၅၀၀")
    explicit_sign: str | None = None
    if stripped.startswith("+"):
        explicit_sign = "income"
    elif stripped.startswith("-"):
        explicit_sign = "expense"

    # 3. Natural language entry (Myanmar or English)
    amount_match = AMOUNT_PATTERN.search(stripped)
    if not amount_match:
        return None

    amount = _to_decimal(amount_match.group(1), amount_match.group(2))
    if amount is None:
        return None

    note = _clean_note(stripped, amount_match.span())
    lower_text = stripped.lower()

    if explicit_sign:
        return explicit_sign, amount, note

    is_savings = _contains_keyword(lower_text, SAVINGS_KEYWORDS)
    if is_savings:
        sav_note = _clean_note(stripped, amount_match.span(), strip_savings_words=True)
        return "savings", amount, sav_note

    is_income = _contains_keyword(lower_text, INCOME_KEYWORDS)
    is_expense = _contains_keyword(lower_text, EXPENSE_KEYWORDS)

    # Myanmar compound words can contain an expense keyword as a substring.
    # For example, "မုန့်ဖိုးရတာ" (received pocket money) contains "မုန့်",
    # but it is income. Income phrases therefore take precedence when both
    # signals are present; explicit +/- entries were handled above.
    if is_income:
        tx_type = "income"
    elif is_expense:
        tx_type = "expense"
    elif note:
        # Concise "<merchant/item> <amount>" shorthand (e.g. "မုန့်ဟင်းခါး 3000", "Noodles 4500")
        tx_type = "expense"
    else:
        return None

    return tx_type, amount, note
