from decimal import Decimal

from nectarbase.objects import Amount, value_to_decimal


def test_value_to_decimal_preserves_precision_above_2_53() -> None:
    assert value_to_decimal("9007199254.740993", 6) == Decimal("9007199254.740993")
    assert value_to_decimal("9007199254.740999", 6) == Decimal("9007199254.740999")


def test_amount_serializes_exact_64bit_vests_above_2_53() -> None:
    a1 = Amount("9007199254.740993 VESTS")
    assert a1.amount == 9007199254740993
    assert bytes(a1).hex() == "01000000000020000656455354530000"
    assert str(a1) == "9007199254.740993 VESTS"

    a2 = Amount("9007199254.740999 VESTS")
    assert a2.amount == 9007199254740999
    assert bytes(a2).hex() == "07000000000020000656455354530000"
    assert str(a2) == "9007199254.740999 VESTS"
