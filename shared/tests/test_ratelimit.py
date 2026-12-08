import pytest

from wiremit_common.ratelimit import Decision, Rate


def test_parse():
    assert Rate.parse("10/min") == Rate(10, 60)
    assert Rate.parse("5/sec") == Rate(5, 1)


@pytest.mark.parametrize("text", ["", "10", "0/min", "ten/min", "10/fortnight", "-1/min"])
def test_bad_rates_are_refused(text):
    with pytest.raises(ValueError):
        Rate.parse(text)


def test_a_refusal_tells_the_caller_when_to_retry():
    refused = Decision.from_script([0, 5200, 0], Rate(10, 60))
    assert not refused.allowed
    assert refused.headers()["Retry-After"] == "6"


def test_an_allowed_request_has_no_retry_header():
    assert "Retry-After" not in Decision.from_script([1, 0, 9], Rate(10, 60)).headers()
