from decimal import Decimal

import pytest

from wiremit_common.fees import calculate_fee


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        # The five cases in the brief.
        ("10.00", "2.00"),
        ("50.00", "2.00"),
        ("66.67", "2.00"),
        ("100.00", "3.00"),
        ("1000.00", "30.00"),
        # Where the minimum stops applying: 3% of 66.83 is 2.0049, 3% of 67.00 is 2.01.
        ("66.83", "2.00"),
        ("66.84", "2.01"),
        ("67.00", "2.01"),
        # Cents survive (the original rounded to whole dollars).
        ("80.00", "2.40"),
        ("999.99", "30.00"),
        # Half a cent rounds up: 3% of 83.50 is exactly 2.505. Python's round() would give 2.50.
        ("83.50", "2.51"),
    ],
)
def test_fee(amount, expected):
    assert calculate_fee(Decimal(amount)) == Decimal(expected)


def test_fee_always_has_two_decimal_places():
    assert str(calculate_fee(Decimal("100"))) == "3.00"
    assert str(calculate_fee(Decimal("10"))) == "2.00"


@pytest.mark.parametrize("amount", [100.0, 100, "100", None])
def test_only_decimals_are_accepted(amount):
    with pytest.raises(TypeError):
        calculate_fee(amount)
