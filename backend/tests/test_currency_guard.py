from app.agents.fundamental import _currency_guard


def test_currency_mismatch_hides_pe_pb():
    val = {"pe": 1348.1, "pb": 456.9, "provider": {"pe": 14.7, "pb": 4.59}}
    quality = {"issues": [], "counts": {"warning": 0}}
    assert _currency_guard(val, quality) is True
    assert val["pe"] is None and val["pb"] is None
    assert quality["issues"][0]["code"] == "currency_mismatch"


def test_normal_difference_is_kept():
    val = {"pe": 18.67, "pb": 8.44, "provider": {"pe": 17.3, "pb": 7.6}}
    quality = {"issues": [], "counts": {"warning": 0}}
    assert _currency_guard(val, quality) is False
    assert val["pe"] == 18.67
