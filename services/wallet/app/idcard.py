"""
Reads the fields printed on a Zimbabwean national ID from the text that Idswyft saw on it. Idswyft does not know this card,
so it cannot name all of them itself.
"""

import re
from datetime import date

_LABELS = {
    "id_number": r"I\s*\.?\s*D\s*\.?\s*(?:NUMBER|NO\b\.?)",
    "surname": r"SURNAME",
    "first_names": r"FIRST\s*NAMES?|FORENAMES?|GIVEN\s*NAMES?",
    "date_of_birth": r"DATE\s*OF\s*BIRTH|D\s*\.?\s*O\s*\.?\s*B\b\.?",
    "village_of_origin": r"VILLAGE\s*OF\s*ORIGIN",
    "place_of_birth": r"PLACE\s*OF\s*BIRTH",
    "date_of_issue": r"DATE\s*OF\s*ISSUE|ISSUE\s*DATE|DATE\s*ISSUED",
}
_LABEL = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in _LABELS.items()))
_NUMBER = re.compile(r"\b(\d{2})\s*-?\s*(\d{6,7})\s*-?\s*([A-Z])\s*-?\s*(\d{2})\b")
_DATE = re.compile(r"\b(\d{1,2})\s*[/.\- ]\s*(\d{1,2}|[A-Z]{3})[A-Z]*\s*[/.\- ]\s*(\d{4})\b")
_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def read_date(text: str | None) -> date | None:
    """'14/06/1988', '14-06-1988', '14 JUN 1988' (day first, as printed) or '1988-06-14'"""
    text = (text or "").strip().upper()
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    match = _DATE.search(text)
    if not match:
        return None
    day, month, year = match.groups()
    try:
        return date(int(year), int(month) if month.isdigit() else _MONTHS.index(month) + 1, int(day))
    except ValueError:
        return None


def _words(text: str) -> str:
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    return " ".join(re.sub(r"[^A-Z\s'\-]", " ", first_line).split()).strip(" -'").title()


def read_card(text: str) -> dict:
    """Only what could be read: id_number, full_name, date_of_birth, place_of_birth, village_of_origin, date_of_issue."""
    text = text.upper()
    labels, values = list(_LABEL.finditer(text)), {}
    for this, following in zip(labels, [*labels[1:], None], strict=False):
        value = text[this.end() : following.start() if following else len(text)].strip(" :.-\t\r\n")
        if value:
            values.setdefault(this.lastgroup, value)

    read: dict = {}
    if number := _NUMBER.search(values.get("id_number", "") + " " + text):
        read["id_number"] = "".join(number.groups())
    for field in ("date_of_birth", "date_of_issue"):
        if when := read_date(values.get(field)):
            read[field] = when
    for field in ("place_of_birth", "village_of_origin"):
        if words := _words(values.get(field, "")):
            read[field] = words
    if name := " ".join(filter(None, (_words(values.get("first_names", "")), _words(values.get("surname", ""))))):
        read["full_name"] = name
    return read
