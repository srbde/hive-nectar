"""Typed operation payload and ``Custom_json`` builders for ``cortex_signal_v1``."""

from __future__ import annotations

import json
from typing import Any, Literal

from nectarbase.operations import Custom_json

from .amounts import format_units, parse_units
from .constants import (
    APP_STRING,
    CUSTOM_JSON_ID,
    FEE_DESTINATION,
    GLOBAL_PROXY_SYMBOL,
    OP_CREATE_PROPOSAL,
    OP_LINK_WALLET,
    OP_NFT_SIGNAL,
    OP_SET_PROXY,
    OP_SET_TOKEN_POLICY,
    OP_TOKEN_FLAG,
    OP_TOKEN_OPT_IN,
    OP_VOTE,
    SCHEMA_VERSION,
    SSC_CUSTOM_JSON_ID,
    SUBJECT_TYPE_NFT,
    SUBJECT_TYPE_TOKEN,
    TOKEN_FLAG_DEAD,
    VOTING_MODE_SINGLE,
    WEIGHT_MODE_STAKED_ONLY,
)
from .validation import (
    CortexSignalValidationError,
    compute_proposal_id,
    format_fee_memo,
    is_valid_hive_account,
    is_valid_proposal_id,
    is_valid_symbol,
    validate_op,
)

AuthType = Literal["posting", "active"]


def _serialize_json(payload: dict[str, Any]) -> str:
    """Serialize payload to compact UTF-8 JSON without escaping non-ASCII characters."""
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _require_valid_account(account: str, field_name: str = "account") -> str:
    if not is_valid_hive_account(account):
        raise CortexSignalValidationError(
            f'Field "{field_name}" must be a valid Hive account name.'
        )
    return account


def _validate_or_raise(payload: dict[str, Any]) -> dict[str, Any]:
    result = validate_op(payload)
    if not result.valid or result.value is None:
        raise CortexSignalValidationError(result.errors)
    return result.value


def build_custom_json_op(
    account: str,
    payload: dict[str, Any],
    *,
    auth_type: AuthType = "posting",
    custom_json_id: str = CUSTOM_JSON_ID,
    validate: bool = True,
) -> Custom_json:
    """Build a ``nectarbase.operations.Custom_json`` operation for a ``cortex_signal_v1`` payload."""
    _require_valid_account(account)
    if auth_type not in ("posting", "active"):
        raise CortexSignalValidationError('Field "auth_type" must be "posting" or "active".')

    if validate:
        payload = _validate_or_raise(payload)
        if auth_type == "active" and payload.get("op") != OP_CREATE_PROPOSAL:
            raise CortexSignalValidationError(
                'Active authority is only permitted for "create_proposal" operations.'
            )

    is_active = auth_type == "active"
    return Custom_json(
        required_auths=[account] if is_active else [],
        required_posting_auths=[] if is_active else [account],
        id=custom_json_id,
        json=_serialize_json(payload),
    )


# ---------------------------------------------------------------------------
# Payload builders (validate before returning)
# ---------------------------------------------------------------------------


def build_token_opt_in_payload(
    *,
    symbol: str,
    action: str,
    tier: str = "core",
    note: str = "",
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``token_opt_in`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_TOKEN_OPT_IN,
        "v": v,
        "symbol": symbol,
        "action": action,
        "tier": tier,
        "note": note,
    }
    return _validate_or_raise(payload)


def build_token_flag_payload(
    *,
    symbol: str,
    action: str,
    flag: str = TOKEN_FLAG_DEAD,
    note: str = "",
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``token_flag`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_TOKEN_FLAG,
        "v": v,
        "symbol": symbol,
        "flag": flag,
        "action": action,
        "note": note,
    }
    return _validate_or_raise(payload)


def build_nft_signal_payload(
    *,
    symbol: str,
    signal: str,
    note: str = "",
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate an ``nft_signal`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_NFT_SIGNAL,
        "v": v,
        "symbol": symbol,
        "signal": signal,
        "note": note,
    }
    return _validate_or_raise(payload)


def build_set_proxy_payload(
    *,
    proxy: str | None,
    symbol: str = GLOBAL_PROXY_SYMBOL,
    note: str = "",
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``set_proxy`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_SET_PROXY,
        "v": v,
        "proxy": proxy,
        "symbol": symbol,
        "note": note,
    }
    return _validate_or_raise(payload)


def build_link_wallet_payload(
    *,
    action: str,
    primary: str,
    linked: str,
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``link_wallet`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_LINK_WALLET,
        "v": v,
        "action": action,
        "primary": primary,
        "linked": linked,
    }
    return _validate_or_raise(payload)


def build_create_proposal_payload(
    *,
    author: str,
    symbol: str,
    title: str,
    options: list[str],
    starts_at: str,
    ends_at: str,
    summary: str = "",
    voting_mode: str = VOTING_MODE_SINGLE,
    weight_mode: str = WEIGHT_MODE_STAKED_ONLY,
    subject_type: str = SUBJECT_TYPE_TOKEN,
    kind: str | None = None,
    subject: list[str] | None = None,
    proposal_id: str | None = None,
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build, derive ``proposal_id`` (or verify a supplied one), and validate a ``create_proposal`` payload."""
    _require_valid_account(author, "author")

    derived_id = compute_proposal_id(
        author=author,
        symbol=symbol,
        title=title,
        summary=summary,
        options=options,
        voting_mode=voting_mode,
        weight_mode=weight_mode,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    if proposal_id is not None and proposal_id != derived_id:
        raise CortexSignalValidationError(
            f'Supplied "proposal_id" ({proposal_id}) does not match derived id ({derived_id}).'
        )

    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_CREATE_PROPOSAL,
        "v": v,
        "proposal_id": derived_id,
        "symbol": symbol,
        "title": title,
        "summary": summary,
        "options": list(options),
        "voting_mode": voting_mode,
        "weight_mode": weight_mode,
        "starts_at": starts_at,
        "ends_at": ends_at,
    }
    if subject_type != SUBJECT_TYPE_TOKEN:
        payload["subject_type"] = subject_type
    if kind is not None:
        payload["kind"] = kind
    if subject is not None:
        payload["subject"] = list(subject)

    return _validate_or_raise(payload)


def build_vote_payload(
    *,
    proposal_id: str,
    action: str = "cast",
    choice: list[int] | None = None,
    voter_memo: str = "",
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``vote`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_VOTE,
        "v": v,
        "proposal_id": proposal_id,
        "action": action,
        "choice": [] if choice is None else list(choice),
        "voter_memo": voter_memo,
    }
    return _validate_or_raise(payload)


def build_set_token_policy_payload(
    *,
    symbol: str,
    fee_amount: str | None = None,
    fallback_mode: str | None = None,
    min_stake_to_propose: str | None = None,
    v: int = SCHEMA_VERSION,
) -> dict[str, Any]:
    """Build and validate a ``set_token_policy`` payload."""
    payload: dict[str, Any] = {
        "app": APP_STRING,
        "op": OP_SET_TOKEN_POLICY,
        "v": v,
        "symbol": symbol,
    }
    if fee_amount is not None:
        payload["fee_amount"] = fee_amount
    if fallback_mode is not None:
        payload["fallback_mode"] = fallback_mode
    if min_stake_to_propose is not None:
        payload["min_stake_to_propose"] = min_stake_to_propose
    return _validate_or_raise(payload)


# ---------------------------------------------------------------------------
# Typed Custom_json operation constructors
# ---------------------------------------------------------------------------


def build_token_opt_in_op(
    account: str,
    *,
    symbol: str,
    action: str,
    tier: str = "core",
    note: str = "",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``token_opt_in``."""
    payload = build_token_opt_in_payload(symbol=symbol, action=action, tier=tier, note=note)
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_token_flag_op(
    account: str,
    *,
    symbol: str,
    action: str,
    flag: str = TOKEN_FLAG_DEAD,
    note: str = "",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``token_flag``."""
    payload = build_token_flag_payload(symbol=symbol, action=action, flag=flag, note=note)
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_nft_signal_op(
    account: str,
    *,
    symbol: str,
    signal: str,
    note: str = "",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``nft_signal``."""
    payload = build_nft_signal_payload(symbol=symbol, signal=signal, note=note)
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_set_proxy_op(
    account: str,
    *,
    proxy: str | None,
    symbol: str = GLOBAL_PROXY_SYMBOL,
    note: str = "",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``set_proxy``."""
    _require_valid_account(account)
    payload = build_set_proxy_payload(proxy=proxy, symbol=symbol, note=note)
    if payload["proxy"] == account:
        raise CortexSignalValidationError('Field "proxy" cannot equal the signing account.')
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_link_wallet_op(
    account: str,
    *,
    action: str,
    primary: str,
    linked: str,
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``link_wallet``."""
    _require_valid_account(account)
    payload = build_link_wallet_payload(action=action, primary=primary, linked=linked)
    if action == "request" and account != primary:
        raise CortexSignalValidationError('Action "request" must be signed by "primary".')
    if action == "confirm" and account != linked:
        raise CortexSignalValidationError('Action "confirm" must be signed by "linked".')
    if action == "revoke" and account not in (primary, linked):
        raise CortexSignalValidationError(
            'Action "revoke" must be signed by "primary" or "linked".'
        )
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_create_proposal_op(
    author: str,
    *,
    symbol: str,
    title: str,
    options: list[str],
    starts_at: str,
    ends_at: str,
    summary: str = "",
    voting_mode: str = VOTING_MODE_SINGLE,
    weight_mode: str = WEIGHT_MODE_STAKED_ONLY,
    subject_type: str = SUBJECT_TYPE_TOKEN,
    kind: str | None = None,
    subject: list[str] | None = None,
    proposal_id: str | None = None,
    auth_type: AuthType = "posting",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``create_proposal``."""
    payload = build_create_proposal_payload(
        author=author,
        symbol=symbol,
        title=title,
        summary=summary,
        options=options,
        voting_mode=voting_mode,
        weight_mode=weight_mode,
        starts_at=starts_at,
        ends_at=ends_at,
        subject_type=subject_type,
        kind=kind,
        subject=subject,
        proposal_id=proposal_id,
    )
    return build_custom_json_op(
        author, payload, auth_type=auth_type, custom_json_id=custom_json_id, validate=False
    )


def build_vote_op(
    account: str,
    *,
    proposal_id: str,
    action: str = "cast",
    choice: list[int] | None = None,
    voter_memo: str = "",
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``vote``."""
    payload = build_vote_payload(
        proposal_id=proposal_id, action=action, choice=choice, voter_memo=voter_memo
    )
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


def build_set_token_policy_op(
    account: str,
    *,
    symbol: str,
    fee_amount: str | None = None,
    fallback_mode: str | None = None,
    min_stake_to_propose: str | None = None,
    custom_json_id: str = CUSTOM_JSON_ID,
) -> Custom_json:
    """Build a validated ``Custom_json`` operation for ``set_token_policy``."""
    payload = build_set_token_policy_payload(
        symbol=symbol,
        fee_amount=fee_amount,
        fallback_mode=fallback_mode,
        min_stake_to_propose=min_stake_to_propose,
    )
    return build_custom_json_op(
        account, payload, auth_type="posting", custom_json_id=custom_json_id, validate=False
    )


# ---------------------------------------------------------------------------
# Fee transfer & atomic proposal builders
# ---------------------------------------------------------------------------


def build_fee_transfer_payload(
    *,
    symbol: str,
    quantity: str,
    proposal_id: str,
    precision: int | None = None,
    to: str = FEE_DESTINATION,
) -> dict[str, Any]:
    """Build a Hive-Engine ``ssc-mainnet-hive`` token transfer payload for a proposal fee.

    When ``precision`` is provided, ``quantity`` is parsed and formatted using exact integer
    base-unit math (never floats) so e.g. ``quantity="1", precision=3`` becomes ``"1.000"``.
    ``to`` must be ``open.mithril`` (the fixed protocol destination).
    """
    if not is_valid_symbol(symbol):
        raise CortexSignalValidationError('Field "symbol" must be an uppercase token symbol.')
    if to != FEE_DESTINATION:
        raise CortexSignalValidationError(
            f'Proposal fee destination is fixed to "{FEE_DESTINATION}", got "{to}".'
        )
    if not is_valid_proposal_id(proposal_id):
        raise CortexSignalValidationError(
            'Field "proposal_id" must be a lowercase 64-character SHA-256 hex string.'
        )

    if precision is not None:
        raw = parse_units(quantity, precision)
        if raw <= 0:
            raise CortexSignalValidationError('Fee "quantity" must be strictly positive.')
        formatted_qty = format_units(raw, precision)
    else:
        if not isinstance(quantity, str):
            raise TypeError(f"Fee quantity must be a string, received {type(quantity).__name__}.")
        # Validate exact decimal syntax without floats.
        frac_len = len(quantity.split(".", 1)[1]) if "." in quantity else 0
        raw = parse_units(quantity, frac_len)
        if raw <= 0:
            raise CortexSignalValidationError('Fee "quantity" must be strictly positive.')
        formatted_qty = quantity

    return {
        "contractName": "tokens",
        "contractAction": "transfer",
        "contractPayload": {
            "symbol": symbol,
            "to": to,
            "quantity": formatted_qty,
            "memo": format_fee_memo(proposal_id),
        },
    }


def build_fee_transfer_op(
    from_account: str,
    *,
    symbol: str,
    quantity: str,
    proposal_id: str,
    precision: int | None = None,
    to: str = FEE_DESTINATION,
    ssc_custom_json_id: str = SSC_CUSTOM_JSON_ID,
) -> Custom_json:
    """Build an Active-key ``Custom_json`` operation for a Hive-Engine proposal fee transfer."""
    _require_valid_account(from_account, "from_account")
    payload = build_fee_transfer_payload(
        symbol=symbol,
        quantity=quantity,
        proposal_id=proposal_id,
        precision=precision,
        to=to,
    )
    return Custom_json(
        required_auths=[from_account],
        required_posting_auths=[],
        id=ssc_custom_json_id,
        json=_serialize_json(payload),
    )


def build_atomic_proposal_ops(
    author: str,
    *,
    symbol: str,
    title: str,
    options: list[str],
    starts_at: str,
    ends_at: str,
    fee_quantity: str | None = None,
    fee_precision: int | None = None,
    summary: str = "",
    voting_mode: str = VOTING_MODE_SINGLE,
    weight_mode: str = WEIGHT_MODE_STAKED_ONLY,
    subject_type: str = SUBJECT_TYPE_TOKEN,
    kind: str | None = None,
    subject: list[str] | None = None,
    custom_json_id: str = CUSTOM_JSON_ID,
    ssc_custom_json_id: str = SSC_CUSTOM_JSON_ID,
) -> tuple[str, list[Custom_json]]:
    """Build an atomic list of ``Custom_json`` operations for proposal creation.

    Returns ``(proposal_id, ops)``:
    - When ``fee_quantity`` is provided (liquid-fee proposal), both ``create_proposal`` and the
      paired ``ssc-mainnet-hive`` fee transfer use Active auth so they can be broadcast together
      in a single transaction.
    - When ``fee_quantity`` is ``None`` (e.g. ``stake_gated``), only ``create_proposal`` is
      returned, using Posting auth.
    """
    if fee_quantity is not None and subject_type == SUBJECT_TYPE_NFT:
        raise CortexSignalValidationError(
            "NFT polls pay their fee via an NFT transfer, not a liquid token fee_quantity."
        )

    payload = build_create_proposal_payload(
        author=author,
        symbol=symbol,
        title=title,
        summary=summary,
        options=options,
        voting_mode=voting_mode,
        weight_mode=weight_mode,
        starts_at=starts_at,
        ends_at=ends_at,
        subject_type=subject_type,
        kind=kind,
        subject=subject,
    )
    proposal_id: str = payload["proposal_id"]
    auth_type: AuthType = "active" if fee_quantity is not None else "posting"

    proposal_op = build_custom_json_op(
        author,
        payload,
        auth_type=auth_type,
        custom_json_id=custom_json_id,
        validate=False,
    )
    ops: list[Custom_json] = [proposal_op]

    if fee_quantity is not None:
        fee_op = build_fee_transfer_op(
            author,
            symbol=symbol,
            quantity=fee_quantity,
            precision=fee_precision,
            proposal_id=proposal_id,
            ssc_custom_json_id=ssc_custom_json_id,
        )
        ops.append(fee_op)

    return proposal_id, ops
