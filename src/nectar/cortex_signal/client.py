"""High-level ``CortexSignal`` client for broadcasting and streaming ``cortex_signal_v1`` ops."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from nectar.blockchain import Blockchain
from nectar.instance import shared_blockchain_instance

from .constants import (
    CUSTOM_JSON_ID,
    GLOBAL_PROXY_SYMBOL,
    SSC_CUSTOM_JSON_ID,
    SUBJECT_TYPE_TOKEN,
    TOKEN_FLAG_DEAD,
    VOTING_MODE_SINGLE,
    WEIGHT_MODE_STAKED_ONLY,
)
from .operations import (
    build_atomic_proposal_ops,
    build_link_wallet_op,
    build_nft_signal_op,
    build_set_proxy_op,
    build_set_token_policy_op,
    build_token_flag_op,
    build_token_opt_in_op,
    build_vote_op,
)
from .stream import CortexSignalEvent, stream_cortex_signal_ops


class CortexSignal:
    """High-level helper bound to a ``Hive`` instance for Cortex Signal operations.

    All operations are validated locally before signing or broadcasting.
    """

    def __init__(
        self,
        blockchain_instance: Any = None,
        *,
        custom_json_id: str = CUSTOM_JSON_ID,
        ssc_custom_json_id: str = SSC_CUSTOM_JSON_ID,
    ) -> None:
        self.blockchain = blockchain_instance or shared_blockchain_instance()
        self.custom_json_id = custom_json_id
        self.ssc_custom_json_id = ssc_custom_json_id

    def token_opt_in(
        self,
        account: str,
        *,
        symbol: str,
        action: str,
        tier: str = "core",
        note: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``token_opt_in`` operation using Posting authority."""
        op = build_token_opt_in_op(
            account,
            symbol=symbol,
            action=action,
            tier=tier,
            note=note,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def token_flag(
        self,
        account: str,
        *,
        symbol: str,
        action: str,
        flag: str = TOKEN_FLAG_DEAD,
        note: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``token_flag`` operation using Posting authority."""
        op = build_token_flag_op(
            account,
            symbol=symbol,
            action=action,
            flag=flag,
            note=note,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def nft_signal(
        self,
        account: str,
        *,
        symbol: str,
        signal: str,
        note: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast an ``nft_signal`` operation using Posting authority."""
        op = build_nft_signal_op(
            account,
            symbol=symbol,
            signal=signal,
            note=note,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def set_proxy(
        self,
        account: str,
        *,
        proxy: str | None,
        symbol: str = GLOBAL_PROXY_SYMBOL,
        note: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``set_proxy`` operation using Posting authority."""
        op = build_set_proxy_op(
            account,
            proxy=proxy,
            symbol=symbol,
            note=note,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def link_wallet(
        self,
        account: str,
        *,
        action: str,
        primary: str,
        linked: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``link_wallet`` operation using Posting authority."""
        op = build_link_wallet_op(
            account,
            action=action,
            primary=primary,
            linked=linked,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def create_proposal(
        self,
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
        **kwargs: Any,
    ) -> tuple[str, dict[str, Any]]:
        """Create and broadcast a proposal (atomically with its fee transfer when ``fee_quantity`` is set).

        When ``fee_quantity`` is provided, packs both ``create_proposal`` and the paired
        ``ssc-mainnet-hive`` transfer to ``open.mithril`` into a single transaction signed
        with Active authority. When ``fee_quantity`` is ``None`` (e.g. ``stake_gated``),
        broadcasts ``create_proposal`` alone with Posting authority.

        Returns ``(proposal_id, broadcast_result)``.
        """
        proposal_id, ops = build_atomic_proposal_ops(
            author,
            symbol=symbol,
            title=title,
            options=options,
            starts_at=starts_at,
            ends_at=ends_at,
            fee_quantity=fee_quantity,
            fee_precision=fee_precision,
            summary=summary,
            voting_mode=voting_mode,
            weight_mode=weight_mode,
            subject_type=subject_type,
            kind=kind,
            subject=subject,
            custom_json_id=self.custom_json_id,
            ssc_custom_json_id=self.ssc_custom_json_id,
        )
        permission = "active" if fee_quantity is not None else "posting"
        result = self.blockchain.finalizeOp(ops, author, permission, **kwargs)
        return proposal_id, result

    def vote(
        self,
        account: str,
        *,
        proposal_id: str,
        action: str = "cast",
        choice: list[int] | None = None,
        voter_memo: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``vote`` operation using Posting authority."""
        op = build_vote_op(
            account,
            proposal_id=proposal_id,
            action=action,
            choice=choice,
            voter_memo=voter_memo,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def set_token_policy(
        self,
        account: str,
        *,
        symbol: str,
        fee_amount: str | None = None,
        fallback_mode: str | None = None,
        min_stake_to_propose: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Broadcast a ``set_token_policy`` operation using Posting authority."""
        op = build_set_token_policy_op(
            account,
            symbol=symbol,
            fee_amount=fee_amount,
            fallback_mode=fallback_mode,
            min_stake_to_propose=min_stake_to_propose,
            custom_json_id=self.custom_json_id,
        )
        return self.blockchain.finalizeOp(op, account, "posting", **kwargs)

    def stream_ops(
        self,
        *,
        op_types: Iterable[str] | None = None,
        mode: str = "irreversible",
        **stream_kwargs: Any,
    ) -> Iterator[CortexSignalEvent]:
        """Stream validated ``cortex_signal_v1`` operations using this instance's Hive connection."""
        bc = Blockchain(blockchain_instance=self.blockchain, mode=mode)
        yield from stream_cortex_signal_ops(
            bc,
            custom_json_id=self.custom_json_id,
            op_types=op_types,
            **stream_kwargs,
        )
