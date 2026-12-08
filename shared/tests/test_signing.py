import time

from wiremit_common.signing import headers, is_genuine, sign


def check(sent, body=b"hello", secret="s3cret"):
    return is_genuine(secret, body, sent["X-Timestamp"], sent["X-Signature"])


def test_a_signed_message_is_genuine():
    assert check(headers("s3cret", b"hello"))


def test_a_changed_message_or_another_secret_is_not():
    sent = headers("s3cret", b"hello")
    assert not check(sent, body=b"hullo")
    assert not check(sent, secret="other")
    assert not check({**sent, "X-Signature": ""})
    assert not check({**sent, "X-Timestamp": "soon"})


def test_an_old_message_is_not():
    old = str(int(time.time()) - 301)
    assert not is_genuine("s3cret", b"hello", old, sign("s3cret", b"hello", old))
