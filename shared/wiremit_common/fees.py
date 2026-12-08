"""
The transfer fee: 3% of the amount, and never less than USD 2.00.

What was wrong with the original:

    def calculate_fee(amount):
        fee = amount * 0.3      # 1. 0.3 is 30%, not 3%
        if fee < 2:
            fee == 2            # 2. == compares and throws the answer away; the minimum was never applied
        return round(fee)       # 3. rounds to whole dollars, so 2.40 became 2
                                # 4. round() sends halves to the even number: round(2.5) is 2
                                # 5. floats cannot hold most cents exactly, so sums drift
"""
from decimal import ROUND_HALF_UP, Decimal

FEE_RATE = Decimal("0.03")
MINIMUM_FEE = Decimal("2.00")
MINIMUM_AMOUNT = Decimal("10.00")
MAXIMUM_AMOUNT = Decimal("1000.00")
CENT = Decimal("0.01")


def calculate_fee(amount: Decimal) -> Decimal:
    """The fee in USD, rounded half up to the cent."""
    if not isinstance(amount, Decimal):
        # Refuse floats loudly instead of losing a cent quietly.
        raise TypeError("amount must be a Decimal")
    fee = (amount * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
    return max(fee, MINIMUM_FEE)
