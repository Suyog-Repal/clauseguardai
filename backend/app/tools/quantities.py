"""Compare quantities and find them in quoted text without a model."""
import math
import re
from typing import Literal

from app.schemas.facts import NumberValue

FEE_MONTHS = {"months_of_fees": 1, "years_of_fees": 12}
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10 - 2] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _words(n % 100))


WORDS = {_words(n): n for n in range(1000)}
_word = "|".join([*ONES, *TENS, "hundred"])
NUMBER = re.compile(rf"(?<![\w.,])(?:(\d[\d,]*(?:\.\d+)?)|((?:{_word})(?:[\s-]+(?:and\s+)?(?:{_word}))*))(?!\w)", re.I)
PERIOD = re.compile(
    r"[\s)–-]*(?:\([^)]{1,30}\)\s*)?(?:(business|working)|calendar|consecutive|full)?[\s-]*"
    r"(day|week|month|year)", re.I)

# Skips the stock phrases "including without limitation" and "but not limited to".
UNCAPPED = re.compile(
    r"\b(?:unlimited|uncapped|(?<!including )(?<!including, )without limit(?:ation)?|no (?:limit|cap)"
    r"|(?<!but )not (?:be )?(?:limited|capped))\b", re.I)


def _days(amount: float, unit: str) -> tuple[float, float] | None:
    """Shortest and longest length in calendar days."""
    if unit == "days":
        return amount, amount
    if unit == "weeks":
        return amount * 7, amount * 7
    if unit == "business_days":  # generous upper bound for weekends and holidays
        return amount, amount * 2 + 4
    if unit == "months":
        return max(0, math.floor(amount * 365 / 12) - 2), math.ceil(amount * 366 / 12) + 1
    if unit == "years":
        return amount * 365, math.ceil(amount * 366)
    return None


def compare(value: NumberValue, operator: str, limit: float,
            unit: str) -> Literal["pass", "fail", "imprecise", "unit_mismatch"]:
    if value.unlimited:
        # Uncapped exceeds any maximum. An unlimited minimum is not meaningful.
        return "fail" if operator == "lte" and value.unit in FEE_MONTHS and unit in FEE_MONTHS \
            else "imprecise"
    assert value.amount is not None
    if value.unit == unit and unit not in ("currency", "other"):
        left, right = (value.amount,) * 2, (limit,) * 2
    elif value.unit in FEE_MONTHS and unit in FEE_MONTHS:
        left = (value.amount * FEE_MONTHS[value.unit],) * 2
        right = (limit * FEE_MONTHS[unit],) * 2
    else:
        observed, bound = _days(value.amount, value.unit), _days(limit, unit)
        if observed is None or bound is None:
            return "unit_mismatch"
        left, right = observed, bound
    if operator == "gte":
        left, right = right, left
    # Now test left <= right across the whole possible range.
    if left[1] <= right[0]:
        return "pass"
    return "fail" if left[0] > right[1] else "imprecise"


def periods(text: str) -> list[str]:
    """List every period the text states, such as "3 months", as reading hints."""
    found: list[str] = []
    for match in NUMBER.finditer(text):
        period = PERIOD.match(text, match.end())
        words = " ".join(w for w in re.split(r"[\s-]+", (match[2] or "").lower()) if w and w != "and")
        amount = float(match[1].replace(",", "")) if match[1] else WORDS.get(words)
        if period and amount is not None:
            found.append(f"{amount:g} {'business ' if period[1] else ''}{period[2].lower()}s")
    return list(dict.fromkeys(found))


def stated_in(value: NumberValue, quote: str) -> bool:
    """Check that the quote states this amount with a matching unit."""
    if value.unlimited:
        return UNCAPPED.search(quote) is not None
    fees = value.unit in FEE_MONTHS
    unit = value.unit.removesuffix("_of_fees").removeprefix("business_").removesuffix("s")
    for match in NUMBER.finditer(quote):
        if match[1]:
            amount = float(match[1].replace(",", ""))
        else:
            words = " ".join(w for w in re.split(r"[\s-]+", match[2].lower()) if w != "and")
            amount = WORDS.get(words, math.nan)
        if amount != value.amount:
            continue
        if unit not in ("day", "week", "month", "year"):
            return True
        period = PERIOD.match(quote, match.end())
        if period:
            if period[2].lower() == unit and bool(period[1]) == (value.unit == "business_days") \
                    and (not fees or re.search(r"\b(?:fees?|charges|amounts?|paid|payable)\b", quote, re.I)):
                return True
        elif value.unit == "days" and re.search(r"\bnet[\s-]*$", quote[:match.start()], re.I):
            return True
    return False
