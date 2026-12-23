"""Stream filter yielding validated ``cortex_signal_v1`` operations with signer attached."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from nectar.blockchain import Blockchain

from .constants import (
    CUSTOM_JSON_ID,
    OP_CREATE_PROPOSAL,
    OP_LINK_WALLET,
    OP_SET_PROXY,
)
from .validation import (
    compute_proposal_id,
    is_valid_hive_account,
    normalize_proposal_kind,
    validate_op,
)


@dataclass(frozen=True)
class CortexSignalEvent:
    """A validated ``cortex_signal_v1`` operation extracted from a Hive block/op stream."""

    signer: str
    op: str
    payload: dict[str, Any]
    auth_type: str
    block_num: int | None = None
    timestamp: Any = None
    trx_id: str = ""
    trx_num: int | None = None
    raw_op: dict[str, Any] | None = None


def _extract_op_body(op_event: Any) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Normalize streamed op dicts (both ``raw_ops=False`` and ``raw_ops=True``)."""
    if not isinstance(op_event, dict):
        return None, {}

    # raw_ops=True shape: {"block_num": ..., "trx_num": ..., "timestamp": ..., "op": ["custom_json", {...}]}
    if "op" in op_event and isinstance(op_event["op"], (list, tuple)) and len(op_event["op"]) == 2:
        op_type, op_body = op_event["op"]
        if op_type != "custom_json" or not isinstance(op_body, dict):
            return None, {}
        meta = {
            "block_num": op_event.get("block_num"),
            "timestamp": op_event.get("timestamp"),
            "trx_id": op_event.get("trx_id", ""),
            "trx_num": op_event.get("trx_num"),
        }
        return op_body, meta

    # raw_ops=False shape: {"type": "custom_json", "id": ..., "json": ..., "required_posting_auths": ..., ...}
    op_type = op_event.get("type")
    if op_type is not None and op_type != "custom_json":
        return None, {}

    if "id" not in op_event or "json" not in op_event:
        return None, {}

    meta = {
        "block_num": op_event.get("block_num"),
        "timestamp": op_event.get("timestamp"),
        "trx_id": op_event.get("trx_id", ""),
        "trx_num": op_event.get("trx_num"),
    }
    return op_event, meta


def _extract_signer(op_body: dict[str, Any]) -> tuple[str | None, str | None]:
    """Extract ``(signer, auth_type)`` enforcing single non-conflicting authority."""
    posting = op_body.get("required_posting_auths") or []
    active = op_body.get("required_auths") or []

    if not isinstance(posting, list) or not isinstance(active, list):
        return None, None

    if len(posting) == 1 and len(active) == 0:
        signer = posting[0]
        auth_type = "posting"
    elif len(active) == 1 and len(posting) == 0:
        signer = active[0]
        auth_type = "active"
    else:
        return None, None

    if not isinstance(signer, str):
        return None, None
    signer_lower = signer.lower()
    if not is_valid_hive_account(signer_lower):
        return None, None
    return signer_lower, auth_type


def parse_custom_json_op(
    op_event: Any,
    *,
    custom_json_id: str = CUSTOM_JSON_ID,
) -> CortexSignalEvent | None:
    """Parse and validate a single streamed ``custom_json`` operation.

    Invalid, malformed, or unauthorized operations return ``None`` and never raise.
    """
    op_body, meta = _extract_op_body(op_event)
    if op_body is None or op_body.get("id") != custom_json_id:
        return None

    signer, auth_type = _extract_signer(op_body)
    if signer is None or auth_type is None:
        return None

    raw_json = op_body.get("json")
    if isinstance(raw_json, str):
        try:
            parsed = json.loads(raw_json)
        except (ValueError, TypeError):
            return None
    elif isinstance(raw_json, dict):
        parsed = raw_json
    else:
        return None

    if not isinstance(parsed, dict):
        return None

    # Per PROTOCOL.md §2.4, indexers ignore invalid display-only kind/subject on create_proposal
    # rather than rejecting a proposal whose fee may already be paid.
    candidate = parsed
    if parsed.get("op") == OP_CREATE_PROPOSAL and ("kind" in parsed or "subject" in parsed):
        clean_kind, clean_subject = normalize_proposal_kind(
            kind=parsed.get("kind"),
            subject=parsed.get("subject"),
        )
        candidate = dict(parsed)
        candidate.pop("kind", None)
        candidate.pop("subject", None)
        if clean_kind:
            candidate["kind"] = clean_kind
        if clean_subject:
            candidate["subject"] = clean_subject

    result = validate_op(candidate)
    if not result.valid or result.value is None:
        return None

    value = result.value
    op_name = value["op"]

    # Active authority is only allowed for atomic create_proposal.
    if auth_type == "active" and op_name != OP_CREATE_PROPOSAL:
        return None

    if op_name == OP_CREATE_PROPOSAL:
        expected_id = compute_proposal_id(
            author=signer,
            symbol=value["symbol"],
            title=value["title"],
            summary=value["summary"],
            options=value["options"],
            voting_mode=value["voting_mode"],
            weight_mode=value["weight_mode"],
            starts_at=value["starts_at"],
            ends_at=value["ends_at"],
        )
        if value["proposal_id"] != expected_id:
            return None

    elif op_name == OP_SET_PROXY:
        if value["proxy"] == signer:
            return None

    elif op_name == OP_LINK_WALLET:
        action = value["action"]
        primary = value["primary"]
        linked = value["linked"]
        if action == "request" and signer != primary:
            return None
        if action == "confirm" and signer != linked:
            return None
        if action == "revoke" and signer not in (primary, linked):
            return None

    return CortexSignalEvent(
        signer=signer,
        op=op_name,
        payload=value,
        auth_type=auth_type,
        block_num=meta.get("block_num"),
        timestamp=meta.get("timestamp"),
        trx_id=meta.get("trx_id", ""),
        trx_num=meta.get("trx_num"),
        raw_op=op_event,
    )


def filter_cortex_signal_ops(
    operations: Iterable[Any],
    *,
    custom_json_id: str = CUSTOM_JSON_ID,
    op_types: Iterable[str] | None = None,
) -> Iterator[CortexSignalEvent]:
    """Filter an iterable of streamed Hive operations, yielding valid ``CortexSignalEvent`` items."""
    allowed_ops = frozenset(op_types) if op_types is not None else None
    for op_event in operations:
        event = parse_custom_json_op(op_event, custom_json_id=custom_json_id)
        if event is None:
            continue
        if allowed_ops is not None and event.op not in allowed_ops:
            continue
        yield event


def stream_cortex_signal_ops(
    blockchain: Blockchain | None = None,
    *,
    custom_json_id: str = CUSTOM_JSON_ID,
    op_types: Iterable[str] | None = None,
    **stream_kwargs: Any,
) -> Iterator[CortexSignalEvent]:
    """Stream validated ``cortex_signal_v1`` operations from ``Blockchain.stream()``.

    Any additional keyword arguments (such as ``start``, ``stop``, ``max_batch_size``,
    ``threading``, ``thread_num``) are forwarded to ``Blockchain.stream(opNames=["custom_json"])``.
    """
    bc = blockchain if blockchain is not None else Blockchain()
    stream_kwargs.pop("opNames", None)
    raw_stream = bc.stream(opNames=["custom_json"], **stream_kwargs)
    yield from filter_cortex_signal_ops(
        raw_stream,
        custom_json_id=custom_json_id,
        op_types=op_types,
    )
