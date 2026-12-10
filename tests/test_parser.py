from decimal import Decimal

from app.bot.parser import parse_message


def test_received_pocket_money_is_income():
    parsed = parse_message("မုန့်ဖိုးရတာ ၁၀၀၀၀")

    assert parsed == ("income", Decimal("10000.00"), "မုန့်ဖိုးရတာ")


def test_plain_snack_amount_remains_expense():
    parsed = parse_message("မုန့် ၃၀၀၀")

    assert parsed == ("expense", Decimal("3000.00"), "မုန့်")
