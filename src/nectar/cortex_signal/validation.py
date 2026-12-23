"""Canonical JSON, SHA-256 ``proposal_id`` derivation, memo parsing, and op validators."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .constants import (
    APP_STRING,
    DECIMAL_STRING_REGEX,
    GLOBAL_PROXY_SYMBOL,
    HIVE_ACCOUNT_SEGMENT_REGEX,
    ISO_UTC_REGEX,
    MAX_DECIMAL_STRING_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_OPTION_LENGTH,
    MAX_PROPOSAL_DURATION_DAYS,
    MAX_PROPOSAL_DURATION_SECONDS,
    MAX_PROPOSAL_OPTIONS,
    MAX_SUBJECT_ACCOUNTS,
    MAX_SUMMARY_LENGTH,
    MAX_TITLE_LENGTH,
    MAX_VOTER_MEMO_LENGTH,
    MEMO_PREFIX,
    MIN_PROPOSAL_OPTIONS,
    NFT_SYMBOL_REGEX,
    OP_CREATE_PROPOSAL,
    OP_LINK_WALLET,
    OP_NFT_SIGNAL,
    OP_SET_PROXY,
    OP_SET_TOKEN_POLICY,
    OP_TOKEN_FLAG,
    OP_TOKEN_OPT_IN,
    OP_VOTE,
    PROPOSAL_ID_REGEX,
    PROPOSAL_KIND_STEWARDSHIP,
    SCHEMA_VERSION,
    SUBJECT_TYPE_NFT,
    SUBJECT_TYPE_TOKEN,
    SYMBOL_REGEX,
    TOKEN_FLAG_DEAD,
    VALID_FALLBACK_MODES,
    VALID_LINK_ACTIONS,
    VALID_NFT_SIGNALS,
    VALID_OPS,
    VALID_OPT_IN_ACTIONS,
    VALID_OPT_IN_TIERS,
    VALID_PROPOSAL_KINDS,
    VALID_SUBJECT_TYPES,
    VALID_TOKEN_FLAGS,
    VALID_VOTE_ACTIONS,
    VALID_VOTING_MODES,
    VALID_WEIGHT_MODES,
    VOTING_MODE_SINGLE,
    WEIGHT_MODE_STAKED_ONLY,
)


class CortexSignalValidationError(ValueError):
    """Raised when a ``cortex_signal_v1`` payload or parameter fails validation."""

    def __init__(self, errors: list[str] | str):
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class ValidationResult:
    """Structured result returned by ``validate_envelope`` and ``validate_op``."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    value: dict[str, Any] | None = None


def canonical_json(value: Any) -> str:
    """Serialize ``value`` to deterministic canonical JSON.

    Object keys are sorted recursively, separators have no extra whitespace,
    and non-ASCII characters are preserved verbatim as UTF-8 (``ensure_ascii=False``).
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    """Return the lowercase 64-char hex SHA-256 digest of UTF-8 ``text``."""
    if not isinstance(text, str):
        raise TypeError(f"sha256_hex expects a str, received {type(text).__name__}.")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_valid_hive_account(name: Any) -> bool:
    """Validate a Hive account name (3-16 chars, dot-separated valid segments)."""
    if not isinstance(name, str):
        return False
    if len(name) < 3 or len(name) > 16:
        return False
    for segment in name.split("."):
        if not HIVE_ACCOUNT_SEGMENT_REGEX.fullmatch(segment):
            return False
    return True


def is_valid_symbol(symbol: Any) -> bool:
    """Validate an uppercase Hive-Engine token symbol (``^[A-Z0-9._-]{1,20}$``)."""
    return isinstance(symbol, str) and bool(SYMBOL_REGEX.fullmatch(symbol))


def is_valid_nft_symbol(symbol: Any) -> bool:
    """Validate an uppercase Hive-Engine NFT collection symbol (``^[A-Z0-9]{1,10}$``)."""
    return isinstance(symbol, str) and bool(NFT_SYMBOL_REGEX.fullmatch(symbol))


def is_legacy_bridge_symbol(symbol: Any) -> bool:
    """Return True if ``symbol`` is a legacy custodial bridge asset (e.g. ``SWAP.HIVE``)."""
    return isinstance(symbol, str) and symbol.upper().startswith("SWAP.")


def is_valid_proposal_id(proposal_id: Any) -> bool:
    """Validate a lowercase 64-character SHA-256 hex proposal identifier."""
    return isinstance(proposal_id, str) and bool(PROPOSAL_ID_REGEX.fullmatch(proposal_id))


def parse_iso_utc(value: Any) -> tuple[int, int] | None:
    """Parse a strict ISO-8601 UTC (``Z``) timestamp into ``(epoch_seconds, frac_nanoseconds)``.

    Rejects impossible calendar dates (e.g. ``2026-02-31T00:00:00Z``) and non-UTC formats.
    Returns ``None`` if invalid. Uses exact integer arithmetic (no floats).
    """
    if not isinstance(value, str):
        return None
    match = ISO_UTC_REGEX.fullmatch(value)
    if not match:
        return None

    year = int(match.group(1))
    month = int(match.group(2))
    day = int(match.group(3))
    hour = int(match.group(4))
    minute = int(match.group(5))
    second = int(match.group(6))
    frac_str = match.group(7) or ""

    try:
        dt = datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
    except ValueError:
        return None

    epoch_seconds = int((dt - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds())
    # Keep nanosecond precision for exact duration comparison without floats.
    frac_ns = int(frac_str[:9].ljust(9, "0")) if frac_str else 0
    return (epoch_seconds, frac_ns)


def _timestamp_to_ns(ts: tuple[int, int]) -> int:
    return ts[0] * 1_000_000_000 + ts[1]


def format_fee_memo(proposal_id: str) -> str:
    """Format the required Hive-Engine transfer memo ``cortex-signal:<proposal_id>``."""
    if not is_valid_proposal_id(proposal_id):
        raise CortexSignalValidationError(
            'Field "proposal_id" must be a lowercase 64-character SHA-256 hex string.'
        )
    return f"{MEMO_PREFIX}{proposal_id}"


def parse_fee_memo(memo: Any) -> str | None:
    """Extract a validated ``proposal_id`` from ``cortex-signal:<64-hex>``, or return ``None``."""
    if not isinstance(memo, str) or not memo.startswith(MEMO_PREFIX):
        return None
    proposal_id = memo[len(MEMO_PREFIX) :]
    return proposal_id if is_valid_proposal_id(proposal_id) else None


def compute_proposal_id(
    *,
    author: str,
    symbol: str,
    title: str,
    options: list[str],
    starts_at: str,
    ends_at: str,
    summary: str | None = "",
    voting_mode: str | None = VOTING_MODE_SINGLE,
    weight_mode: str | None = WEIGHT_MODE_STAKED_ONLY,
) -> str:
    """Compute the deterministic lowercase hex SHA-256 ``proposal_id``.

    Hashes the canonical JSON of exactly the nine protocol fields:
    ``author``, ``ends_at``, ``options``, ``starts_at``, ``summary``, ``symbol``,
    ``title``, ``voting_mode``, ``weight_mode``.

    Timestamps are hashed verbatim as written, never re-formatted.
    ``kind``, ``subject``, and ``subject_type`` are deliberately excluded.
    """
    canonical_obj = {
        "author": author,
        "ends_at": ends_at,
        "options": list(options),
        "starts_at": starts_at,
        "summary": "" if summary is None else summary,
        "symbol": symbol,
        "title": title,
        "voting_mode": VOTING_MODE_SINGLE if voting_mode is None else voting_mode,
        "weight_mode": WEIGHT_MODE_STAKED_ONLY if weight_mode is None else weight_mode,
    }
    return sha256_hex(canonical_json(canonical_obj))


def normalize_proposal_kind(*, kind: Any = None, subject: Any = None) -> tuple[str, list[str]]:
    """Lenient normalizer for optional display-only ``kind`` / ``subject`` fields.

    Indexers use this so invalid display-only metadata never rejects a proposal whose
    fee may already be paid.
    """
    clean_kind = kind if isinstance(kind, str) and kind in VALID_PROPOSAL_KINDS else ""
    clean_subject: list[str] = []
    if (
        isinstance(subject, list)
        and len(subject) <= MAX_SUBJECT_ACCOUNTS
        and all(isinstance(acct, str) and is_valid_hive_account(acct) for acct in subject)
        and len(set(subject)) == len(subject)
    ):
        clean_subject = list(subject)
    if clean_kind == PROPOSAL_KIND_STEWARDSHIP and len(clean_subject) != 2:
        clean_kind = ""
    return clean_kind, clean_subject


def validate_envelope(payload: Any) -> ValidationResult:
    """Validate the common ``cortex_signal_v1`` envelope fields."""
    if not isinstance(payload, dict):
        return ValidationResult(valid=False, errors=["Payload must be a JSON object."])

    errors: list[str] = []
    if payload.get("app") != APP_STRING:
        errors.append(f'Field "app" must equal "{APP_STRING}".')

    op = payload.get("op")
    if not isinstance(op, str) or op not in VALID_OPS:
        valid_list = ", ".join(sorted(VALID_OPS))
        errors.append(f'Field "op" must be one of: {valid_list}.')

    if "v" in payload and payload["v"] is not None:
        v = payload["v"]
        if isinstance(v, bool) or v != SCHEMA_VERSION:
            errors.append(f'Field "v" must equal {SCHEMA_VERSION} when provided.')

    return ValidationResult(valid=len(errors) == 0, errors=errors)


def validate_op(payload: Any) -> ValidationResult:
    """Validate a full ``cortex_signal_v1`` operation payload.

    Returns a ``ValidationResult`` with ``valid=True`` and normalized ``value`` on success,
    or ``valid=False`` and a list of human-readable ``errors`` on failure.
    """
    envelope = validate_envelope(payload)
    if not envelope.valid:
        return envelope

    errors: list[str] = []
    op = payload["op"]
    base: dict[str, Any] = {
        "app": payload["app"],
        "op": op,
        "v": SCHEMA_VERSION if payload.get("v") is None else payload["v"],
    }

    if op == OP_TOKEN_OPT_IN:
        symbol = payload.get("symbol")
        if not is_valid_symbol(symbol):
            errors.append(
                'Field "symbol" must be an uppercase token symbol (1-20 chars: A-Z, 0-9, ., _, -).'
            )
        action = payload.get("action")
        if not isinstance(action, str) or action not in VALID_OPT_IN_ACTIONS:
            errors.append('Field "action" must be "add" or "remove".')
        tier = "core" if payload.get("tier") is None else payload.get("tier")
        if not isinstance(tier, str) or tier not in VALID_OPT_IN_TIERS:
            errors.append('Field "tier" must be "core" or "watch".')
        note = "" if payload.get("note") is None else payload.get("note")
        if not isinstance(note, str) or len(note) > MAX_NOTE_LENGTH:
            errors.append(f'Field "note" must be a string with max {MAX_NOTE_LENGTH} characters.')
        if not errors:
            return ValidationResult(
                valid=True,
                value={**base, "symbol": symbol, "action": action, "tier": tier, "note": note},
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_TOKEN_FLAG:
        symbol = payload.get("symbol")
        if not is_valid_symbol(symbol):
            errors.append(
                'Field "symbol" must be an uppercase token symbol (1-20 chars: A-Z, 0-9, ., _, -).'
            )
        flag = TOKEN_FLAG_DEAD if payload.get("flag") is None else payload.get("flag")
        if not isinstance(flag, str) or flag not in VALID_TOKEN_FLAGS:
            errors.append(f'Field "flag" must be one of: {", ".join(sorted(VALID_TOKEN_FLAGS))}.')
        action = payload.get("action")
        if not isinstance(action, str) or action not in VALID_OPT_IN_ACTIONS:
            errors.append('Field "action" must be "add" or "remove".')
        note = "" if payload.get("note") is None else payload.get("note")
        if not isinstance(note, str) or len(note) > MAX_NOTE_LENGTH:
            errors.append(f'Field "note" must be a string with max {MAX_NOTE_LENGTH} characters.')
        if not errors:
            return ValidationResult(
                valid=True,
                value={
                    **base,
                    "symbol": symbol,
                    "flag": flag,
                    "action": action,
                    "note": note,
                },
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_NFT_SIGNAL:
        symbol = payload.get("symbol")
        if not is_valid_nft_symbol(symbol):
            errors.append('Field "symbol" must be an NFT collection symbol (1-10 chars: A-Z, 0-9).')
        signal = payload.get("signal")
        if not isinstance(signal, str) or signal not in VALID_NFT_SIGNALS:
            errors.append(f'Field "signal" must be one of: {", ".join(sorted(VALID_NFT_SIGNALS))}.')
        note = "" if payload.get("note") is None else payload.get("note")
        if not isinstance(note, str) or len(note) > MAX_NOTE_LENGTH:
            errors.append(f'Field "note" must be a string with max {MAX_NOTE_LENGTH} characters.')
        if not errors:
            return ValidationResult(
                valid=True,
                value={**base, "symbol": symbol, "signal": signal, "note": note},
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_SET_PROXY:
        raw_proxy = payload.get("proxy")
        proxy: str | None = None
        if "proxy" not in payload:
            errors.append(
                'Field "proxy" is required (valid Hive account name, empty string, or null).'
            )
        elif raw_proxy is None or raw_proxy == "":
            proxy = None
        elif is_valid_hive_account(raw_proxy):
            proxy = raw_proxy
        else:
            errors.append('Field "proxy" must be a valid Hive account name, empty string, or null.')

        symbol = GLOBAL_PROXY_SYMBOL if payload.get("symbol") is None else payload.get("symbol")
        if symbol != GLOBAL_PROXY_SYMBOL and not is_valid_symbol(symbol):
            errors.append(
                f'Field "symbol" must be "{GLOBAL_PROXY_SYMBOL}" or an uppercase token symbol.'
            )
        note = "" if payload.get("note") is None else payload.get("note")
        if not isinstance(note, str) or len(note) > MAX_NOTE_LENGTH:
            errors.append(f'Field "note" must be a string with max {MAX_NOTE_LENGTH} characters.')
        if not errors:
            return ValidationResult(
                valid=True,
                value={**base, "proxy": proxy, "symbol": symbol, "note": note},
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_LINK_WALLET:
        action = payload.get("action")
        if not isinstance(action, str) or action not in VALID_LINK_ACTIONS:
            errors.append('Field "action" must be "request", "confirm", or "revoke".')
        primary = payload.get("primary")
        if not is_valid_hive_account(primary):
            errors.append('Field "primary" must be a valid Hive account name.')
        linked = payload.get("linked")
        if not is_valid_hive_account(linked):
            errors.append('Field "linked" must be a valid Hive account name.')
        if isinstance(primary, str) and isinstance(linked, str) and primary == linked:
            errors.append('Fields "primary" and "linked" must be different accounts.')
        if not errors:
            return ValidationResult(
                valid=True,
                value={**base, "action": action, "primary": primary, "linked": linked},
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_CREATE_PROPOSAL:
        proposal_id = payload.get("proposal_id")
        if not is_valid_proposal_id(proposal_id):
            errors.append(
                'Field "proposal_id" must be a lowercase 64-character SHA-256 hex string.'
            )

        symbol = payload.get("symbol")
        if not is_valid_symbol(symbol):
            errors.append('Field "symbol" must be an uppercase token symbol.')

        title = payload.get("title")
        if not isinstance(title, str) or len(title.strip()) == 0 or len(title) > MAX_TITLE_LENGTH:
            errors.append(
                f'Field "title" must be a non-empty string (max {MAX_TITLE_LENGTH} chars).'
            )

        summary = "" if payload.get("summary") is None else payload.get("summary")
        if not isinstance(summary, str) or len(summary) > MAX_SUMMARY_LENGTH:
            errors.append(f'Field "summary" must be a string (max {MAX_SUMMARY_LENGTH} chars).')

        options = payload.get("options")
        if not isinstance(options, list):
            errors.append('Field "options" must be an array of strings.')
        else:
            if len(options) < MIN_PROPOSAL_OPTIONS or len(options) > MAX_PROPOSAL_OPTIONS:
                errors.append(
                    f'Field "options" must contain between {MIN_PROPOSAL_OPTIONS} and '
                    f"{MAX_PROPOSAL_OPTIONS} entries."
                )
            seen: set[str] = set()
            for opt in options:
                if (
                    not isinstance(opt, str)
                    or len(opt.strip()) == 0
                    or len(opt) > MAX_OPTION_LENGTH
                ):
                    errors.append(
                        f"Each option must be a non-empty string (max {MAX_OPTION_LENGTH} chars)."
                    )
                    break
                normalized = opt.strip()
                if normalized in seen:
                    errors.append('Field "options" must contain unique entries.')
                    break
                seen.add(normalized)

        voting_mode = (
            VOTING_MODE_SINGLE if payload.get("voting_mode") is None else payload.get("voting_mode")
        )
        if not isinstance(voting_mode, str) or voting_mode not in VALID_VOTING_MODES:
            errors.append('Field "voting_mode" must be "single" or "multi".')

        weight_mode = (
            WEIGHT_MODE_STAKED_ONLY
            if payload.get("weight_mode") is None
            else payload.get("weight_mode")
        )
        if not isinstance(weight_mode, str) or weight_mode not in VALID_WEIGHT_MODES:
            errors.append('Field "weight_mode" must be "staked_only" or "staked_plus_liquid".')

        subject_type = (
            SUBJECT_TYPE_TOKEN
            if payload.get("subject_type") is None
            else payload.get("subject_type")
        )
        if not isinstance(subject_type, str) or subject_type not in VALID_SUBJECT_TYPES:
            errors.append('Field "subject_type" must be "token" or "nft".')
        elif subject_type == SUBJECT_TYPE_NFT and not is_valid_nft_symbol(symbol):
            errors.append(
                'For an NFT poll, "symbol" must be an NFT collection symbol (1-10 chars: A-Z, 0-9).'
            )

        has_kind = "kind" in payload and payload["kind"] is not None
        has_subject = "subject" in payload and payload["subject"] is not None
        if has_kind and (
            not isinstance(payload["kind"], str) or payload["kind"] not in VALID_PROPOSAL_KINDS
        ):
            errors.append(
                f'Field "kind" must be one of: {", ".join(sorted(VALID_PROPOSAL_KINDS))}.'
            )
        if has_subject:
            subj = payload["subject"]
            if (
                not isinstance(subj, list)
                or len(subj) > MAX_SUBJECT_ACCOUNTS
                or not all(isinstance(a, str) and is_valid_hive_account(a) for a in subj)
                or len(set(subj)) != len(subj)
            ):
                errors.append(
                    f'Field "subject" must be an array of up to {MAX_SUBJECT_ACCOUNTS} '
                    "distinct valid Hive account names."
                )
        if payload.get("kind") == PROPOSAL_KIND_STEWARDSHIP and not (
            isinstance(payload.get("subject"), list) and len(payload["subject"]) == 2
        ):
            errors.append(
                'A "stewardship" proposal needs "subject": [currentAccount, proposedAccount].'
            )

        starts_ts = parse_iso_utc(payload.get("starts_at"))
        ends_ts = parse_iso_utc(payload.get("ends_at"))
        if starts_ts is None:
            errors.append('Field "starts_at" must be a valid ISO-8601 UTC timestamp.')
        if ends_ts is None:
            errors.append('Field "ends_at" must be a valid ISO-8601 UTC timestamp.')
        if starts_ts is not None and ends_ts is not None:
            diff_ns = _timestamp_to_ns(ends_ts) - _timestamp_to_ns(starts_ts)
            if diff_ns <= 0:
                errors.append('Field "ends_at" must be strictly after "starts_at".')
            elif diff_ns > MAX_PROPOSAL_DURATION_SECONDS * 1_000_000_000:
                errors.append(f"Proposal duration cannot exceed {MAX_PROPOSAL_DURATION_DAYS} days.")

        if not errors:
            value: dict[str, Any] = {
                **base,
                "proposal_id": proposal_id,
                "symbol": symbol,
                "title": title,
                "summary": summary,
                "options": list(options),
                "voting_mode": voting_mode,
                "weight_mode": weight_mode,
                "starts_at": payload["starts_at"],
                "ends_at": payload["ends_at"],
            }
            if subject_type == SUBJECT_TYPE_NFT:
                value["subject_type"] = SUBJECT_TYPE_NFT
            if has_kind:
                value["kind"] = payload["kind"]
            if has_subject:
                value["subject"] = list(payload["subject"])
            return ValidationResult(valid=True, value=value)
        return ValidationResult(valid=False, errors=errors)

    if op == OP_VOTE:
        proposal_id = payload.get("proposal_id")
        if not is_valid_proposal_id(proposal_id):
            errors.append(
                'Field "proposal_id" must be a lowercase 64-character SHA-256 hex string.'
            )
        action = "cast" if payload.get("action") is None else payload.get("action")
        if not isinstance(action, str) or action not in VALID_VOTE_ACTIONS:
            errors.append('Field "action" must be "cast" or "retract".')

        choice: list[int] = []
        if action == "cast":
            raw_choice = payload.get("choice")
            if not isinstance(raw_choice, list) or len(raw_choice) == 0:
                errors.append(
                    'Field "choice" must be a non-empty array of option indices when action is "cast".'
                )
            elif len(raw_choice) > MAX_PROPOSAL_OPTIONS:
                errors.append(
                    f'Field "choice" cannot contain more than {MAX_PROPOSAL_OPTIONS} option indices.'
                )
            else:
                seen_idx: set[int] = set()
                for idx in raw_choice:
                    if (
                        isinstance(idx, bool)
                        or not isinstance(idx, int)
                        or idx < 0
                        or idx >= MAX_PROPOSAL_OPTIONS
                    ):
                        errors.append(
                            f'Each entry in "choice" must be an integer index in range 0..{MAX_PROPOSAL_OPTIONS - 1}.'
                        )
                        break
                    if idx in seen_idx:
                        errors.append('Field "choice" must not contain duplicate indices.')
                        break
                    seen_idx.add(idx)
                choice = list(raw_choice)

        voter_memo = "" if payload.get("voter_memo") is None else payload.get("voter_memo")
        if not isinstance(voter_memo, str) or len(voter_memo) > MAX_VOTER_MEMO_LENGTH:
            errors.append(
                f'Field "voter_memo" must be a string (max {MAX_VOTER_MEMO_LENGTH} chars).'
            )
        if not errors:
            return ValidationResult(
                valid=True,
                value={
                    **base,
                    "proposal_id": proposal_id,
                    "action": action,
                    "choice": choice,
                    "voter_memo": voter_memo,
                },
            )
        return ValidationResult(valid=False, errors=errors)

    if op == OP_SET_TOKEN_POLICY:
        symbol = payload.get("symbol")
        if not is_valid_symbol(symbol):
            errors.append('Field "symbol" must be an uppercase token symbol.')

        has_fee_amount = "fee_amount" in payload and payload["fee_amount"] is not None
        has_fallback_mode = "fallback_mode" in payload and payload["fallback_mode"] is not None
        has_min_stake = (
            "min_stake_to_propose" in payload and payload["min_stake_to_propose"] is not None
        )

        if not has_fee_amount and not has_fallback_mode and not has_min_stake:
            errors.append(
                "At least one policy field (fee_amount, fallback_mode, min_stake_to_propose) is required."
            )

        if "fee_destination" in payload:
            errors.append(
                'Field "fee_destination" is not supported: proposal fees always go to open.mithril.'
            )

        if has_fee_amount:
            fee_amount = payload["fee_amount"]
            if (
                not isinstance(fee_amount, str)
                or len(fee_amount) > MAX_DECIMAL_STRING_LENGTH
                or not DECIMAL_STRING_REGEX.fullmatch(fee_amount)
            ):
                errors.append(
                    f'Field "fee_amount" must be a non-negative decimal string (max {MAX_DECIMAL_STRING_LENGTH} chars).'
                )

        if has_fallback_mode:
            fallback_mode = payload["fallback_mode"]
            if not isinstance(fallback_mode, str) or fallback_mode not in VALID_FALLBACK_MODES:
                errors.append('Field "fallback_mode" must be "liquid_fee" or "stake_gated".')

        if has_min_stake:
            min_stake = payload["min_stake_to_propose"]
            if (
                not isinstance(min_stake, str)
                or len(min_stake) > MAX_DECIMAL_STRING_LENGTH
                or not DECIMAL_STRING_REGEX.fullmatch(min_stake)
            ):
                errors.append(
                    f'Field "min_stake_to_propose" must be a non-negative decimal string (max {MAX_DECIMAL_STRING_LENGTH} chars).'
                )

        if not errors:
            value = {**base, "symbol": symbol}
            if has_fee_amount:
                value["fee_amount"] = payload["fee_amount"]
            if has_fallback_mode:
                value["fallback_mode"] = payload["fallback_mode"]
            if has_min_stake:
                value["min_stake_to_propose"] = payload["min_stake_to_propose"]
            return ValidationResult(valid=True, value=value)
        return ValidationResult(valid=False, errors=errors)

    return ValidationResult(valid=False, errors=[f'Unsupported operation "{op}".'])
