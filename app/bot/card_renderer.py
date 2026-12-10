from decimal import Decimal
from html import escape
from pathlib import Path
import resvg_py

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_STACK = "'Plus Jakarta Sans', 'Noto Sans Myanmar', sans-serif"

# Aesthetic Botanical / Sage-Emerald Palette
BG_TOP = "#EFF7F2"
BG_BOTTOM = "#FAFDFB"
CARD_STROKE = "#D3E6DA"
DIVIDER = "#E1EFE6"

TEXT_HEADING = "#16241C"
TEXT_LABEL = "#3F5447"
TEXT_MUTED = "#6B8273"

# Rich aesthetic sage-emerald green for all money amounts
GREEN_AMOUNT = "#1F8254"
GREEN_HERO = "#146C43"
GREEN_PILL_BG = "#E5F3EB"
GREEN_PILL_BORDER = "#C2E0CE"
GREEN_TRACK = "#DAEBE1"
GREEN_BAR_START = "#25855A"
GREEN_BAR_END = "#3BA372"


def _esc(val: object) -> str:
    return escape(str(val), quote=True)


def _trunc(text: str, limit: int = 28) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _svg_to_png(svg: str) -> bytes:
    return bytes(
        resvg_py.svg_to_bytes(
            svg_string=svg,
            font_dirs=[str(FONTS_DIR)],
            skip_system_fonts=True,
            zoom=2.0,
        )
    )


def _wrap_card_svg(width: int, height: int, body_elements: list[str]) -> str:
    inner_w = width - 24
    inner_h = height - 24
    body = "\n".join(body_elements)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{BG_TOP}" />
      <stop offset="100%" stop-color="{BG_BOTTOM}" />
    </linearGradient>
    <linearGradient id="barGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{GREEN_BAR_START}" />
      <stop offset="100%" stop-color="{GREEN_BAR_END}" />
    </linearGradient>
  </defs>

  <rect x="0" y="0" width="{width}" height="{height}" fill="url(#bgGrad)" />
  <rect x="12" y="12" width="{inner_w}" height="{inner_h}" rx="18" fill="#FFFFFF" fill-opacity="0.78" stroke="{CARD_STROKE}" stroke-width="1.2" />

  {body}
</svg>"""


def _header_block(title: str, subtitle: str | None = None, y_start: int = 44) -> tuple[list[str], int]:
    elems = [
        f'<rect x="32" y="{y_start - 18}" width="88" height="22" rx="11" fill="{GREEN_PILL_BG}" stroke="{GREEN_PILL_BORDER}" stroke-width="0.8" />',
        f'<text x="76" y="{y_start - 3}" text-anchor="middle" font-family="{FONT_STACK}" font-size="10" font-weight="700" letter-spacing="0.6" fill="{GREEN_HERO}">PIGGY BANK</text>',
    ]
    y = y_start + 30
    title_str = _esc(title)
    if subtitle:
        elems.append(
            f'<text x="32" y="{y}" font-family="{FONT_STACK}" font-size="17.5" font-weight="700" fill="{TEXT_HEADING}">{title_str} <tspan font-weight="500" fill="{TEXT_MUTED}">· {_esc(subtitle)}</tspan></text>'
        )
    else:
        elems.append(
            f'<text x="32" y="{y}" font-family="{FONT_STACK}" font-size="17.5" font-weight="700" fill="{TEXT_HEADING}">{title_str}</text>'
        )
    y += 18
    elems.append(
        f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
    )
    return elems, y + 14


def _metric_row(label: str, amount_str: str, y: int, highlight: bool = False) -> tuple[list[str], int]:
    elems: list[str] = []
    if highlight:
        box_y = y + 2
        elems.append(
            f'<rect x="28" y="{box_y}" width="464" height="44" rx="12" fill="{GREEN_PILL_BG}" stroke="{GREEN_PILL_BORDER}" stroke-width="1" />'
        )
        text_y = box_y + 28
        elems.append(
            f'<text x="42" y="{text_y}" font-family="{FONT_STACK}" font-size="14.5" font-weight="600" fill="{TEXT_HEADING}">{_esc(label)}</text>'
        )
        elems.append(
            f'<text x="476" y="{text_y}" text-anchor="end" font-family="{FONT_STACK}" font-size="17" font-weight="700" fill="{GREEN_HERO}">{_esc(amount_str)}</text>'
        )
        return elems, box_y + 54

    text_y = y + 22
    elems.append(
        f'<text x="34" y="{text_y}" font-family="{FONT_STACK}" font-size="14.5" font-weight="500" fill="{TEXT_LABEL}">{_esc(label)}</text>'
    )
    elems.append(
        f'<text x="486" y="{text_y}" text-anchor="end" font-family="{FONT_STACK}" font-size="15.5" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(amount_str)}</text>'
    )
    return elems, y + 34


def _progress_bar(pct: Decimal, y: int) -> tuple[list[str], int]:
    clamped = float(max(Decimal("0"), min(pct, Decimal("100"))))
    track_w = 392
    fill_w = round((clamped / 100.0) * track_w, 1)
    elems = [
        f'<rect x="34" y="{y}" width="{track_w}" height="10" rx="5" fill="{GREEN_TRACK}" />',
    ]
    if fill_w > 0:
        elems.append(
            f'<rect x="34" y="{y}" width="{max(8.0, fill_w)}" height="10" rx="5" fill="url(#barGrad)" />'
        )
    elems.append(
        f'<text x="486" y="{y + 9}" text-anchor="end" font-family="{FONT_STACK}" font-size="13" font-weight="700" fill="{GREEN_HERO}">{pct:.0f}%</text>'
    )
    return elems, y + 24


def render_monthly_summary_card(
    *,
    title: str,
    period_str: str,
    income_lbl: str,
    income_val: str,
    expense_lbl: str,
    expense_val: str,
    savings_lbl: str,
    savings_val: str,
    balance_lbl: str,
    balance_val: str,
    budget_section: dict | None,
    cat_head: str,
    categories: list[tuple[str, str, str]],
    no_expense_text: str,
) -> bytes:
    width = 520
    elems, y = _header_block(title, period_str)

    for lbl, val, hi in [
        (income_lbl, income_val, False),
        (expense_lbl, expense_val, False),
        (savings_lbl, savings_val, False),
        (balance_lbl, balance_val, True),
    ]:
        row_elems, y = _metric_row(lbl, val, y, highlight=hi)
        elems.extend(row_elems)

    if budget_section:
        y += 8
        elems.append(
            f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
        )
        y += 26
        b_title = _esc(budget_section["title"])
        b_tag = _esc(budget_section["tag"])
        elems.append(
            f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="15" font-weight="700" fill="{TEXT_HEADING}">{b_title} <tspan font-weight="500" fill="{TEXT_MUTED}">· {b_tag}</tspan></text>'
        )
        y += 16
        bar_elems, y = _progress_bar(budget_section["pct"], y)
        elems.extend(bar_elems)
        y += 10
        elems.append(
            f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="14" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(budget_section["spent_val"])} <tspan fill="{TEXT_MUTED}" font-weight="500">/</tspan> {_esc(budget_section["limit_val"])}</text>'
        )
        y += 14

    y += 10
    elems.append(
        f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
    )
    y += 26
    elems.append(
        f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="15" font-weight="700" fill="{TEXT_HEADING}">{_esc(cat_head)}</text>'
    )
    y += 12

    if categories:
        for cat_name, cat_amt, share_str in categories:
            y += 24
            elems.append(
                f'<circle cx="40" cy="{y - 5}" r="3.5" fill="{GREEN_BAR_END}" />'
            )
            elems.append(
                f'<text x="52" y="{y}" font-family="{FONT_STACK}" font-size="14" font-weight="500" fill="{TEXT_LABEL}">{_esc(_trunc(cat_name, 26))}</text>'
            )
            elems.append(
                f'<text x="486" y="{y}" text-anchor="end" font-family="{FONT_STACK}" font-size="14.5" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(cat_amt)} <tspan font-size="12.5" font-weight="500" fill="{TEXT_MUTED}">({_esc(share_str)})</tspan></text>'
            )
        y += 12
    else:
        y += 24
        elems.append(
            f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="13.5" font-style="italic" fill="{TEXT_MUTED}">{_esc(no_expense_text)}</text>'
        )
        y += 10

    total_height = y + 26
    return _svg_to_png(_wrap_card_svg(width, total_height, elems))


def render_balance_card(
    *,
    title: str,
    balance_lbl: str,
    balance_val: str,
    savings_lbl: str,
    savings_val: str,
    income_lbl: str,
    income_val: str,
    expense_lbl: str,
    expense_val: str,
) -> bytes:
    width = 520
    elems, y = _header_block(title)

    # Big Hero Net Balance Box
    elems.append(
        f'<rect x="28" y="{y}" width="464" height="76" rx="14" fill="{GREEN_PILL_BG}" stroke="{GREEN_PILL_BORDER}" stroke-width="1" />'
    )
    elems.append(
        f'<text x="44" y="{y + 26}" font-family="{FONT_STACK}" font-size="13" font-weight="600" fill="{TEXT_LABEL}">{_esc(balance_lbl)}</text>'
    )
    elems.append(
        f'<text x="44" y="{y + 58}" font-family="{FONT_STACK}" font-size="24" font-weight="700" fill="{GREEN_HERO}">{_esc(balance_val)}</text>'
    )
    y += 88

    for lbl, val in [
        (savings_lbl, savings_val),
        (income_lbl, income_val),
        (expense_lbl, expense_val),
    ]:
        row_elems, y = _metric_row(lbl, val, y)
        elems.extend(row_elems)

    return _svg_to_png(_wrap_card_svg(width, y + 24, elems))


def render_savings_card(
    *,
    title: str,
    total_saved_lbl: str,
    total_saved_val: str,
    balance_lbl: str,
    balance_val: str,
    goals: list[dict],
) -> bytes:
    width = 520
    elems, y = _header_block(title)

    row_elems, y = _metric_row(total_saved_lbl, total_saved_val, y, highlight=True)
    elems.extend(row_elems)
    row_elems, y = _metric_row(balance_lbl, balance_val, y, highlight=False)
    elems.extend(row_elems)

    if goals:
        y += 8
        elems.append(
            f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
        )
        y += 12
        for g in goals:
            y += 22
            elems.append(
                f'<circle cx="40" cy="{y - 5}" r="3.5" fill="{GREEN_BAR_END}" />'
            )
            elems.append(
                f'<text x="52" y="{y}" font-family="{FONT_STACK}" font-size="14.5" font-weight="700" fill="{TEXT_HEADING}">{_esc(_trunc(g["name"], 24))}</text>'
            )
            if g.get("target_val"):
                elems.append(
                    f'<text x="486" y="{y}" text-anchor="end" font-family="{FONT_STACK}" font-size="13.5" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(g["saved_val"])} <tspan fill="{TEXT_MUTED}" font-weight="500">/</tspan> {_esc(g["target_val"])}</text>'
                )
                y += 16
                bar_elems, y = _progress_bar(g["pct"], y)
                elems.extend(bar_elems)
            else:
                elems.append(
                    f'<text x="486" y="{y}" text-anchor="end" font-family="{FONT_STACK}" font-size="14.5" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(g["saved_val"])}</text>'
                )
                y += 10

    return _svg_to_png(_wrap_card_svg(width, y + 26, elems))


def render_budget_card(
    *,
    title: str,
    overall: dict | None,
    categories: list[dict],
) -> bytes:
    width = 520
    elems, y = _header_block(title)

    if overall:
        bar_elems, y = _progress_bar(overall["pct"], y + 4)
        elems.extend(bar_elems)
        y += 4
        elems.append(
            f'<text x="34" y="{y + 14}" font-family="{FONT_STACK}" font-size="13.5" font-weight="500" fill="{TEXT_LABEL}">{_esc(overall["spent_lbl"])}: <tspan font-weight="700" fill="{GREEN_AMOUNT}">{_esc(overall["spent_val"])}</tspan> <tspan fill="{TEXT_MUTED}">/</tspan> <tspan font-weight="700" fill="{GREEN_AMOUNT}">{_esc(overall["limit_val"])}</tspan></text>'
        )
        y += 24
        row_elems, y = _metric_row(overall["diff_lbl"], overall["diff_val"], y, highlight=True)
        elems.extend(row_elems)

    if categories:
        y += 6
        elems.append(
            f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
        )
        y += 10
        for item in categories:
            y += 22
            flag = f' · {item["flag"]}' if item.get("flag") else ""
            elems.append(
                f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="14" font-weight="700" fill="{TEXT_HEADING}">{_esc(_trunc(item["name"], 22))}<tspan font-weight="500" fill="{TEXT_MUTED}">{_esc(flag)}</tspan></text>'
            )
            elems.append(
                f'<text x="486" y="{y}" text-anchor="end" font-family="{FONT_STACK}" font-size="13.5" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(item["spent_val"])} <tspan fill="{TEXT_MUTED}" font-weight="500">/</tspan> {_esc(item["limit_val"])}</text>'
            )
            y += 15
            bar_elems, y = _progress_bar(item["pct"], y)
            elems.extend(bar_elems)

    return _svg_to_png(_wrap_card_svg(width, y + 26, elems))


def render_period_card(
    *,
    title: str,
    subtitle: str,
    income_lbl: str,
    income_val: str,
    expense_lbl: str,
    expense_val: str,
    balance_lbl: str,
    balance_val: str,
) -> bytes:
    width = 520
    elems, y = _header_block(title, subtitle)
    for lbl, val, hi in [
        (income_lbl, income_val, False),
        (expense_lbl, expense_val, False),
        (balance_lbl, balance_val, True),
    ]:
        row_elems, y = _metric_row(lbl, val, y, highlight=hi)
        elems.extend(row_elems)
    return _svg_to_png(_wrap_card_svg(width, y + 24, elems))


def render_ledger_card(
    *,
    title: str,
    rows: list[dict],
) -> bytes:
    width = 520
    elems, y = _header_block(title)

    for idx, r in enumerate(rows):
        if idx > 0:
            elems.append(
                f'<line x1="34" y1="{y}" x2="486" y2="{y}" stroke="{DIVIDER}" stroke-width="0.8" />'
            )
            y += 6
        y += 20
        elems.append(
            f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="14.5" font-weight="600" fill="{TEXT_HEADING}">{_esc(_trunc(r["desc"], 25))}</text>'
        )
        elems.append(
            f'<text x="486" y="{y}" text-anchor="end" font-family="{FONT_STACK}" font-size="15" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(r["amount_val"])}</text>'
        )
        y += 19
        elems.append(
            f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="12" font-weight="500" fill="{TEXT_MUTED}">{_esc(_trunc(r["meta"], 38))}</text>'
        )
        y += 10

    return _svg_to_png(_wrap_card_svg(width, y + 22, elems))


def render_receipt_card(
    *,
    header: str,
    category_or_goal: str,
    amount_val: str,
    detail_rows: list[tuple[str, str, bool]],
    progress: dict | None = None,
) -> bytes:
    width = 520
    elems, y = _header_block(header)

    # Prominent amount banner
    elems.append(
        f'<rect x="28" y="{y}" width="464" height="54" rx="13" fill="{GREEN_PILL_BG}" stroke="{GREEN_PILL_BORDER}" stroke-width="1" />'
    )
    elems.append(
        f'<text x="44" y="{y + 33}" font-family="{FONT_STACK}" font-size="15" font-weight="700" fill="{TEXT_HEADING}">{_esc(_trunc(category_or_goal, 22))}</text>'
    )
    elems.append(
        f'<text x="476" y="{y + 34}" text-anchor="end" font-family="{FONT_STACK}" font-size="19" font-weight="700" fill="{GREEN_HERO}">{_esc(amount_val)}</text>'
    )
    y += 66

    for lbl, val, is_money in detail_rows:
        text_y = y + 20
        elems.append(
            f'<text x="34" y="{text_y}" font-family="{FONT_STACK}" font-size="13.5" font-weight="500" fill="{TEXT_LABEL}">{_esc(lbl)}</text>'
        )
        val_color = GREEN_AMOUNT if is_money else TEXT_HEADING
        val_weight = "700" if is_money else "600"
        elems.append(
            f'<text x="486" y="{text_y}" text-anchor="end" font-family="{FONT_STACK}" font-size="14" font-weight="{val_weight}" fill="{val_color}">{_esc(_trunc(val, 26))}</text>'
        )
        y += 30

    if progress:
        y += 8
        elems.append(
            f'<line x1="32" y1="{y}" x2="488" y2="{y}" stroke="{DIVIDER}" stroke-width="1" />'
        )
        y += 22
        if progress.get("title"):
            elems.append(
                f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="13.5" font-weight="700" fill="{TEXT_HEADING}">{_esc(progress["title"])}</text>'
            )
            y += 14
        bar_elems, y = _progress_bar(progress["pct"], y)
        elems.extend(bar_elems)
        if progress.get("sub_left") and progress.get("sub_right"):
            y += 10
            elems.append(
                f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="13" font-weight="700" fill="{GREEN_AMOUNT}">{_esc(progress["sub_left"])} <tspan fill="{TEXT_MUTED}" font-weight="500">/</tspan> {_esc(progress["sub_right"])}</text>'
            )
            y += 10
        elif progress.get("sub_label") and progress.get("sub_val"):
            y += 10
            elems.append(
                f'<text x="34" y="{y}" font-family="{FONT_STACK}" font-size="13" font-weight="500" fill="{TEXT_LABEL}">{_esc(progress["sub_label"])}: <tspan font-weight="700" fill="{GREEN_AMOUNT}">{_esc(progress["sub_val"])}</tspan></text>'
            )
            y += 10

    return _svg_to_png(_wrap_card_svg(width, y + 24, elems))
