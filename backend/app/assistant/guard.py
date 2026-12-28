"""Checks around the language model that do not depend on the model: clinical questions, customer names, numbers."""
import re
from decimal import Decimal

from sqlalchemy import select

from app.db import get_session_factory
from app.models import Customer

# ---- clinical questions: refused here, before any model call. Narrow on purpose, so that stock questions about
# medicines pass; the system prompt covers what these patterns miss.
_CLINICAL_EN = re.compile(r"""
    \b(dosage(?!\s+forms?)|side\s+effects?|contraindicat\w*|drug\s+interactions?|overdose|diagnose)\b
  | \b(what|which|right|correct|safe|maximum|max|recommended)\b.{0,30}\bdose\b
  | \bdose\b.{0,25}\b(child|children|kids?|adults?|infants?|baby|kg|pregnan\w*)\b
  | \b(safe|ok|okay|allowed)\b.{0,40}\b(pregnan\w*|breast-?feeding|child|children|infants?|baby|babies)\b
  | \b(take|give|mix|combine)\b.{0,40}\b(together|with\s+alcohol|while\s+pregnant)\b
  | \b(treat|treats|cure|cures|good\s+for|works?\s+for|take\s+for|give\s+for)\b.{0,25}
    \b(headaches?|fever|cough|pain|infections?|diabetes|flu|cold|rash|allerg\w+|hypertension|asthma)\b
""", re.I | re.X)
_CLINICAL_AR = re.compile(r"""
    (?<!\w)(ما|ايه|ماهي|مقدار|كام|كم)\s+(هي\s+)?الجرعه
  | (?<!\w)(ما|ايه|ماهي|مقدار)\s+(هي\s+)?جرعه
  | جرعه.{0,30}(لطفل|للاطفال|للطفل|للكبار|للرضع|القصوي|المناسبه|الصحيحه|لكل\s+كيلو)
  | (اعراض|الاعراض|اثار|الاثار)\s+(ال)?جانبيه
  | تداخل\w*\s+(ال)?(دوائي|ادويه|دواء)
  | موانع\s+(ال)?استعمال
  | (?<!\w)(امن|امنه|ينفع|يصلح|يجوز|مسموح|خطر)(?!\w).{0,40}(حامل|الحمل|للحوامل|رضاع|لطفل|للطفل|للاطفال|الرضع)
  | (?<!\w)(ينفع|يصلح|يعالج|بيعالج|اعطي|ادي|اخد|اخذ|ياخد|ياخذ)(?!\w).{0,30}(صداع|سخونيه|حراره|كحه|سعال|الم|التهاب|ضغط|سكر|حساسيه|برد|انفلونزا)
""", re.X)
_DIACRITICS = re.compile("[\u064b-\u0652\u0640]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})


def is_clinical(question: str) -> bool:
    plain = _DIACRITICS.sub("", question).translate(_LETTERS)
    return bool(_CLINICAL_EN.search(question) or _CLINICAL_AR.search(plain))


# ---- customer names

def hide_customers(texts: list[str]) -> list[str]:
    """Replace the full names and phone numbers of recorded customers. A nickname or another spelling is not found."""
    with get_session_factory()() as s:
        known = {v.strip() for row in s.execute(select(Customer.name, Customer.phone)) for v in row if v and len(v.strip()) > 2}
    if not known:
        return texts
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(known, key=len, reverse=True)) + r")(?!\w)", re.I)
    return [pattern.sub("[customer]", t) for t in texts]


# ---- numbers

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_SCALE = {"thousand": 3, "k": 3, "ألف": 3, "الف": 3, "آلاف": 3, "الاف": 3, "million": 6, "m": 6, "مليون": 6, "ملايين": 6}
_NUMBER = re.compile(r"(\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.(\d+))?(?:\s?(" + "|".join(_SCALE) + r")(?!\w))?", re.I)
_LIST_MARK = re.compile(r"^\s*(\d{1,2})[.)]\s+(?=\S)")


def _numbers(text: str) -> list[tuple[str, Decimal, Decimal]]:
    """(as written, value, size of the last digit shown). Signs are ignored: "fell 18%" is -18.0 in a tool result."""
    out = []
    for m in _NUMBER.finditer(text.translate(_DIGITS)):
        scale = Decimal(10) ** _SCALE.get((m[3] or "").lower(), 0)
        value = Decimal(m[1].replace(",", "") + ("." + m[2] if m[2] else ""))
        out.append((m[0].strip(), value * scale, scale / Decimal(10) ** len(m[2] or "")))
    return out


def _without_list_marks(text: str) -> str:
    """Drop the 1. 2. 3. in front of list lines. Only when they count up from 1, so that a figure is not dropped."""
    lines, expected = [], 1
    for line in text.translate(_DIGITS).splitlines():
        m = _LIST_MARK.match(line)
        if m and int(m[1]) == expected:
            line, expected = line[m.end():], expected + 1
        lines.append(line)
    return "\n".join(lines)


def unverified_numbers(answer: str, known: list[str]) -> list[str]:
    """Numbers in `answer` that match nothing in `known`, also not after rounding. A sum or difference the model
    worked out by itself is listed too: the backend does the arithmetic. Numbers written as words are not seen."""
    values = {v for text in known for _, v, _ in _numbers(text)}

    def matches(value: Decimal, unit: Decimal) -> bool:
        if unit <= 1 and any(abs(v - value) <= unit / 2 for v in values):
            return True
        zeros = len(str(int(value))) - len(str(int(value)).rstrip("0")) if value == int(value) and value else 0
        unit = max(unit, Decimal(10) ** zeros)  # "about 12,000" for 11,987.50
        return unit > 1 and any(abs(v - value) <= min(unit / 2, value / 20) for v in values)

    return list(dict.fromkeys(shown for shown, value, unit in _numbers(_without_list_marks(answer)) if not matches(value, unit)))
