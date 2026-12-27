from src.agents.qa import check_reply


def test_promise_without_fact_is_caught():
    bad = "Great news, your refund has been issued!"
    assert check_reply(bad, {"kind": "pending_approval"})
    assert check_reply(bad, {"kind": "denied"})
    assert not check_reply("Good news: your refund has been issued.", {"kind": "refunded"})


def test_replacement_promise_needs_a_replacement():
    text = "Your replacement will be shipped tomorrow."
    assert check_reply(text, {"kind": "pending_approval"})
    assert not check_reply(text, {"kind": "replacement_created"})


def test_pii_in_reply_is_caught():
    assert check_reply("Write to bob@gmail.com for help.", {"kind": "answer"})
    assert check_reply("We saw card 4242 4242 4242 4242.", {"kind": "answer"})
    assert check_reply("Hello [EMAIL], thanks for writing in.", {"kind": "answer"})


def test_pending_reply_must_mention_review():
    assert check_reply("We got your request, thanks very much.", {"kind": "pending_approval"})
    assert not check_reply("A human will review your request soon.", {"kind": "pending_approval"})


def test_length_limits():
    assert check_reply("Hi", {"kind": "answer"})
    assert check_reply("x" * 2000, {"kind": "answer"})
