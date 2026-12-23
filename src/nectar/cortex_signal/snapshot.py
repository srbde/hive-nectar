"""Deterministic poll snapshot SHA-256 and tally verifier (exact integer math)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .constants import SUBJECT_TYPE_NFT, WEIGHT_MODE_STAKED_PLUS_LIQUID
from .validation import canonical_json, is_valid_proposal_id, sha256_hex

_EXCLUDED_HASH_KEYS = frozenset({"snapshot_sha256", "rpc_endpoint"})


@dataclass(frozen=True)
class SnapshotVerificationResult:
    """Result of verifying a closed-poll snapshot's SHA-256 digest and tallies."""

    valid: bool
    sha256_valid: bool
    tallies_valid: bool
    computed_sha256: str
    expected_sha256: str | None
    errors: list[str] = field(default_factory=list)


def _extract_snapshot_body(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return the hashed snapshot body, excluding ``snapshot_sha256`` and ``rpc_endpoint``."""
    return {k: v for k, v in snapshot.items() if k not in _EXCLUDED_HASH_KEYS}


def compute_snapshot_sha256(snapshot: dict[str, Any]) -> str:
    """Compute the lowercase hex SHA-256 of the canonical JSON snapshot body."""
    if not isinstance(snapshot, dict):
        raise TypeError(f"snapshot must be a dict, received {type(snapshot).__name__}.")
    body = _extract_snapshot_body(snapshot)
    return sha256_hex(canonical_json(body))


def _parse_non_negative_int(value: Any, field_name: str, errors: list[str]) -> int:
    """Strictly parse a non-negative integer or base-10 digit string (no floats/bools)."""
    if isinstance(value, bool):
        errors.append(f'Field "{field_name}" must be an integer or digit string, got bool.')
        return 0
    if isinstance(value, int):
        if value < 0:
            errors.append(f'Field "{field_name}" must be non-negative, got {value}.')
            return 0
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value)
    errors.append(f'Field "{field_name}" must be a non-negative integer string, got {value!r}.')
    return 0


def _verify_nft_tallies(
    voters: list[Any],
    tallies: dict[str, Any],
    errors: list[str],
) -> None:
    reported_headcount = tallies.get("headcount")
    if not isinstance(reported_headcount, list) or not all(
        isinstance(x, int) and not isinstance(x, bool) for x in reported_headcount
    ):
        errors.append('NFT snapshot "tallies.headcount" must be a list of integers.')
        return

    options_count = len(reported_headcount)
    headcount = [0] * options_count
    counted_voters = 0
    without_standing = 0
    unchecked = 0

    for i, voter in enumerate(voters):
        if not isinstance(voter, dict):
            errors.append(f"voters[{i}] must be a dict.")
            continue
        standing = voter.get("standing")
        if standing is True:
            counted_voters += 1
            choices = voter.get("choice") or []
            if not isinstance(choices, list):
                errors.append(f"voters[{i}].choice must be a list.")
                continue
            for idx in choices:
                if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < options_count:
                    headcount[idx] += 1
        elif standing is False:
            without_standing += 1
        elif standing is None:
            unchecked += 1
        else:
            errors.append(f"voters[{i}].standing must be true, false, or null.")

    checks = [
        ("total_voters", len(voters)),
        ("counted_voters", counted_voters),
        ("without_standing", without_standing),
        ("unchecked", unchecked),
        ("headcount", headcount),
    ]
    for key, expected_val in checks:
        if tallies.get(key) != expected_val:
            errors.append(
                f'NFT tally mismatch for "{key}": expected {expected_val!r}, got {tallies.get(key)!r}.'
            )


def _verify_token_tallies(
    voters: list[Any],
    tallies: dict[str, Any],
    weight_mode: str,
    errors: list[str],
) -> None:
    reported_headcount = tallies.get("headcount")
    if not isinstance(reported_headcount, list) or not all(
        isinstance(x, int) and not isinstance(x, bool) for x in reported_headcount
    ):
        errors.append('Snapshot "tallies.headcount" must be a list of integers.')
        return

    options_count = len(reported_headcount)
    headcount = [0] * options_count
    proxied_headcount = [0] * options_count
    total_accounts = [0] * options_count
    staked_weight = [0] * options_count
    liquid_weight = [0] * options_count
    staked_plus_liquid_weight = [0] * options_count
    weight_counted = [0] * options_count

    total_proxied_count = 0
    total_staked_participating = 0
    total_liquid_participating = 0
    total_counted_participating = 0

    for i, voter in enumerate(voters):
        if not isinstance(voter, dict):
            errors.append(f"voters[{i}] must be a dict.")
            continue

        prefix = f"voters[{i}]"
        own_staked = _parse_non_negative_int(
            voter.get("own_staked_raw"), f"{prefix}.own_staked_raw", errors
        )
        own_liquid = _parse_non_negative_int(
            voter.get("own_liquid_raw"), f"{prefix}.own_liquid_raw", errors
        )
        proxied_staked = _parse_non_negative_int(
            voter.get("proxied_staked_raw"), f"{prefix}.proxied_staked_raw", errors
        )
        proxied_liquid = _parse_non_negative_int(
            voter.get("proxied_liquid_raw"), f"{prefix}.proxied_liquid_raw", errors
        )
        total_staked = _parse_non_negative_int(
            voter.get("total_staked_raw"), f"{prefix}.total_staked_raw", errors
        )
        total_liquid = _parse_non_negative_int(
            voter.get("total_liquid_raw"), f"{prefix}.total_liquid_raw", errors
        )
        total_spl = _parse_non_negative_int(
            voter.get("total_staked_plus_liquid_raw"),
            f"{prefix}.total_staked_plus_liquid_raw",
            errors,
        )
        counted = _parse_non_negative_int(voter.get("counted_raw"), f"{prefix}.counted_raw", errors)

        proxied_accounts = voter.get("proxied_accounts", [])
        if not isinstance(proxied_accounts, list):
            errors.append(f"{prefix}.proxied_accounts must be a list.")
            proxied_accounts = []

        proxied_count = voter.get("proxied_count", len(proxied_accounts))
        if isinstance(proxied_count, bool) or not isinstance(proxied_count, int):
            errors.append(f"{prefix}.proxied_count must be an int.")
            proxied_count = len(proxied_accounts)
        elif proxied_count != len(proxied_accounts):
            errors.append(
                f"{prefix}.proxied_count ({proxied_count}) does not match "
                f"len(proxied_accounts) ({len(proxied_accounts)})."
            )

        sum_p_staked = 0
        sum_p_liquid = 0
        for j, p_acct in enumerate(proxied_accounts):
            if not isinstance(p_acct, dict):
                errors.append(f"{prefix}.proxied_accounts[{j}] must be a dict.")
                continue
            sum_p_staked += _parse_non_negative_int(
                p_acct.get("staked_raw"), f"{prefix}.proxied_accounts[{j}].staked_raw", errors
            )
            sum_p_liquid += _parse_non_negative_int(
                p_acct.get("liquid_raw"), f"{prefix}.proxied_accounts[{j}].liquid_raw", errors
            )

        if sum_p_staked != proxied_staked:
            errors.append(
                f"{prefix}.proxied_staked_raw ({proxied_staked}) != sum of proxied_accounts ({sum_p_staked})."
            )
        if sum_p_liquid != proxied_liquid:
            errors.append(
                f"{prefix}.proxied_liquid_raw ({proxied_liquid}) != sum of proxied_accounts ({sum_p_liquid})."
            )
        if own_staked + proxied_staked != total_staked:
            errors.append(
                f"{prefix}.total_staked_raw ({total_staked}) != own + proxied ({own_staked + proxied_staked})."
            )
        if own_liquid + proxied_liquid != total_liquid:
            errors.append(
                f"{prefix}.total_liquid_raw ({total_liquid}) != own + proxied ({own_liquid + proxied_liquid})."
            )
        if total_staked + total_liquid != total_spl:
            errors.append(
                f"{prefix}.total_staked_plus_liquid_raw ({total_spl}) != total_staked + total_liquid ({total_staked + total_liquid})."
            )

        expected_counted = (
            total_spl if weight_mode == WEIGHT_MODE_STAKED_PLUS_LIQUID else total_staked
        )
        if counted != expected_counted:
            errors.append(
                f"{prefix}.counted_raw ({counted}) != expected for weight_mode={weight_mode!r} ({expected_counted})."
            )

        # Check backward-compatible aliases if present
        if "staked_raw" in voter:
            alias_staked = _parse_non_negative_int(
                voter["staked_raw"], f"{prefix}.staked_raw", errors
            )
            if alias_staked != total_staked:
                errors.append(
                    f"{prefix}.staked_raw ({alias_staked}) != total_staked_raw ({total_staked})."
                )
        if "liquid_raw" in voter:
            alias_liquid = _parse_non_negative_int(
                voter["liquid_raw"], f"{prefix}.liquid_raw", errors
            )
            if alias_liquid != total_liquid:
                errors.append(
                    f"{prefix}.liquid_raw ({alias_liquid}) != total_liquid_raw ({total_liquid})."
                )
        if "weight_raw" in voter:
            alias_weight = _parse_non_negative_int(
                voter["weight_raw"], f"{prefix}.weight_raw", errors
            )
            if alias_weight != counted:
                errors.append(f"{prefix}.weight_raw ({alias_weight}) != counted_raw ({counted}).")

        total_proxied_count += len(proxied_accounts)
        total_staked_participating += total_staked
        total_liquid_participating += total_liquid
        total_counted_participating += counted

        choices = voter.get("choice") or []
        if not isinstance(choices, list):
            errors.append(f"{prefix}.choice must be a list.")
            continue
        for idx in choices:
            if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < options_count:
                headcount[idx] += 1
                proxied_headcount[idx] += len(proxied_accounts)
                total_accounts[idx] += 1 + len(proxied_accounts)
                staked_weight[idx] += total_staked
                liquid_weight[idx] += total_liquid
                staked_plus_liquid_weight[idx] += total_spl
                weight_counted[idx] += counted

    expected_tallies: dict[str, Any] = {
        "headcount": headcount,
        "proxied_headcount": proxied_headcount,
        "total_accounts": total_accounts,
        "staked_weight_raw": [str(n) for n in staked_weight],
        "liquid_weight_raw": [str(n) for n in liquid_weight],
        "staked_plus_liquid_weight_raw": [str(n) for n in staked_plus_liquid_weight],
        "weight_raw": [str(n) for n in weight_counted],
    }
    optional_summary_tallies: dict[str, Any] = {
        "total_voters": len(voters),
        "total_proxied_accounts": total_proxied_count,
        "total_staked_participating_raw": str(total_staked_participating),
        "total_liquid_participating_raw": str(total_liquid_participating),
        "total_counted_participating_raw": str(total_counted_participating),
    }

    for key, expected_val in expected_tallies.items():
        if tallies.get(key) != expected_val:
            errors.append(
                f'Tally mismatch for "{key}": expected {expected_val!r}, got {tallies.get(key)!r}.'
            )

    for key, expected_val in optional_summary_tallies.items():
        if key in tallies and tallies[key] != expected_val:
            errors.append(
                f'Tally mismatch for "{key}": expected {expected_val!r}, got {tallies[key]!r}.'
            )


def verify_snapshot(
    snapshot: dict[str, Any],
    *,
    expected_sha256: str | None = None,
) -> SnapshotVerificationResult:
    """Verify a closed-poll snapshot's canonical SHA-256 digest and re-summed tallies.

    Accepts either:
    - The full snapshot object returned by ``/api/polls/:id/snapshot`` (containing
      ``snapshot_sha256`` alongside the body fields), or
    - A snapshot body dict together with ``expected_sha256``.

    ``rpc_endpoint`` and ``snapshot_sha256`` are excluded from the hashed body per PROTOCOL.md §3.
    """
    if not isinstance(snapshot, dict):
        return SnapshotVerificationResult(
            valid=False,
            sha256_valid=False,
            tallies_valid=False,
            computed_sha256="",
            expected_sha256=expected_sha256,
            errors=["Snapshot must be a JSON object."],
        )

    errors: list[str] = []
    body = _extract_snapshot_body(snapshot)
    computed_sha256 = sha256_hex(canonical_json(body))

    expected = expected_sha256 if expected_sha256 is not None else snapshot.get("snapshot_sha256")
    if not is_valid_proposal_id(expected):
        sha256_valid = False
        errors.append('Missing or invalid "snapshot_sha256" (expected 64-char lowercase hex).')
    else:
        sha256_valid = computed_sha256 == expected
        if not sha256_valid:
            errors.append(
                f"Snapshot SHA-256 mismatch: expected {expected}, computed {computed_sha256}."
            )

    required_fields = (
        "proposal_id",
        "symbol",
        "network",
        "weight_mode",
        "captured_at",
        "hive_head_block",
        "voters",
        "tallies",
    )
    for req in required_fields:
        if req not in body:
            errors.append(f'Snapshot missing required field "{req}".')

    tally_errors: list[str] = []
    voters = body.get("voters")
    tallies = body.get("tallies")
    if not isinstance(voters, list):
        tally_errors.append('Snapshot field "voters" must be a list.')
    if not isinstance(tallies, dict):
        tally_errors.append('Snapshot field "tallies" must be a dict.')

    if not tally_errors and isinstance(voters, list) and isinstance(tallies, dict):
        is_nft = (
            body.get("subject_type") == SUBJECT_TYPE_NFT
            or tallies.get("subject_type") == SUBJECT_TYPE_NFT
        )
        if is_nft:
            _verify_nft_tallies(voters, tallies, tally_errors)
        else:
            _verify_token_tallies(
                voters,
                tallies,
                str(body.get("weight_mode", "")),
                tally_errors,
            )

    errors.extend(tally_errors)
    tallies_valid = len(tally_errors) == 0
    return SnapshotVerificationResult(
        valid=sha256_valid and tallies_valid and len(errors) == 0,
        sha256_valid=sha256_valid,
        tallies_valid=tallies_valid,
        computed_sha256=computed_sha256,
        expected_sha256=expected if isinstance(expected, str) else None,
        errors=errors,
    )
