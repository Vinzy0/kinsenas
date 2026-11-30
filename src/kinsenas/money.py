"""The one place where amounts get rounded.

No agency (SSS, PhilHealth, Pag-IBIG, BIR) states a rounding rule. Vince chose half-up to the
centavo on each final amount (rates/SOURCES.md, "Decisions"). Intermediate steps stay exact.
"""

from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")


def centavos(amount: Decimal) -> Decimal:
    return amount.quantize(CENTAVO, rounding=ROUND_HALF_UP)
