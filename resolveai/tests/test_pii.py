from src.pii import luhn_ok, mask_obj, mask_pii


def test_masks_card_email_phone_ssn():
    text = "card 4242 4242 4242 4242, mail bob@gmail.com, call 555-123-4567, ssn 123-45-6789"
    masked, found = mask_pii(text)
    assert masked == "card [CARD], mail [EMAIL], call [PHONE], ssn [SSN]"
    assert found == {"CARD": 1, "EMAIL": 1, "SSN": 1, "PHONE": 1}


def test_order_ids_and_short_numbers_are_not_masked():
    text = "Order A1001 cost $49.99 and arrived 12 days ago, tracking 123456"
    assert mask_pii(text)[0] == text


def test_card_needs_luhn_to_be_masked():
    assert luhn_ok("4242424242424242")
    assert not luhn_ok("4242424242424243")
    masked, found = mask_pii("number 4242 4242 4242 4243")
    assert found["CARD"] == 0 and "4242" in masked


def test_mask_obj_masks_nested_values():
    out = mask_obj({"a": ["x@y.com", {"b": "call 555-123-4567"}], "n": 5})
    assert out == {"a": ["[EMAIL]", {"b": "call [PHONE]"}], "n": 5}
