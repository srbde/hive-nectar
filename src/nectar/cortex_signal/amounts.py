"""Exact integer base-unit amount parsing and formatting (no floating point)."""

from __future__ import annotations

from .constants import DECIMAL_STRING_REGEX, MAX_PRECISION


def assert_valid_precision(precision: int) -> None:
    """Validate that a token precision is an integer between 0 and 30 inclusive."""
    if isinstance(precision, bool) or not isinstance(precision, int):
        raise ValueError(
            f"Invalid precision: {precision!r}. Expected integer between 0 and {MAX_PRECISION}."
        )
    if precision < 0 or precision > MAX_PRECISION:
        raise ValueError(
            f"Invalid precision: {precision}. Expected integer between 0 and {MAX_PRECISION}."
        )


def parse_units(value: str, precision: int) -> int:
    """Parse a non-negative decimal token string (e.g. ``"12.345"``) into integer base units.

    Strictly rejects floats, ints, negative values, whitespace, scientific notation,
    and excess fractional digits. Never uses ``float`` or ``Decimal`` rounding.
    """
    assert_valid_precision(precision)

    if not isinstance(value, str):
        raise TypeError(f"Token amount must be a string, received {type(value).__name__}.")

    if not DECIMAL_STRING_REGEX.fullmatch(value):
        raise ValueError(f'Invalid decimal token amount: "{value}".')

    if "." not in value:
        return int(value) * (10**precision)

    if precision == 0:
        raise ValueError(
            f'Amount "{value}" contains fractional digits, which is invalid for precision 0.'
        )

    int_part, frac_part = value.split(".", 1)
    if len(frac_part) > precision:
        raise ValueError(
            f'Amount "{value}" exceeds precision {precision} ({len(frac_part)} fractional digits).'
        )

    return int(int_part + frac_part.ljust(precision, "0"))


def format_units(raw: int, precision: int) -> str:
    """Format integer base units into a fixed-precision decimal string without floating point."""
    assert_valid_precision(precision)

    if isinstance(raw, bool) or not isinstance(raw, int):
        raise TypeError(f"Raw token amount must be an int, received {type(raw).__name__}.")

    if precision == 0:
        return str(raw)

    is_negative = raw < 0
    abs_str = str(-raw if is_negative else raw).rjust(precision + 1, "0")
    split_at = len(abs_str) - precision
    int_part = abs_str[:split_at]
    frac_part = abs_str[split_at:]
    return f"{'-' if is_negative else ''}{int_part}.{frac_part}"
