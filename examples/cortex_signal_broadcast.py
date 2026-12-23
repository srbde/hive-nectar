"""Example: build and broadcast a Cortex Signal proposal (with fee transfer) and a vote.

Runs with ``nobroadcast=True`` by default so it is safe to execute without spending fees
or publishing on-chain. Pass ``--broadcast`` and provide keys via environment variables
(``HIVE_ACTIVE_KEY`` for proposal creation, ``HIVE_POSTING_KEY`` for voting) to broadcast.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone

from nectar import Hive
from nectar.cortex_signal import (
    CortexSignal,
    build_atomic_proposal_ops,
    build_vote_op,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build/broadcast a Cortex Signal proposal and vote."
    )
    parser.add_argument("--account", default="alice", help="Hive account name")
    parser.add_argument("--symbol", default="LEO", help="Hive-Engine token symbol")
    parser.add_argument("--fee", default="1", help="Proposal fee amount in whole/decimal tokens")
    parser.add_argument("--precision", type=int, default=3, help="Token precision (decimals)")
    parser.add_argument(
        "--broadcast",
        action="store_true",
        help="Actually sign and broadcast (default: dry-run with nobroadcast=True)",
    )
    args = parser.parse_args()

    now = datetime.now(timezone.utc).replace(microsecond=0)
    starts_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    ends_at = (now + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. Build operations offline first (validates inputs and derives proposal_id).
    proposal_id, proposal_ops = build_atomic_proposal_ops(
        args.account,
        symbol=args.symbol,
        title="Keep staking rewards unchanged?",
        summary="Should we keep staking rewards as they are?",
        options=["Yes", "No", "Abstain"],
        starts_at=starts_at,
        ends_at=ends_at,
        fee_quantity=args.fee,
        fee_precision=args.precision,
    )
    vote_op = build_vote_op(
        args.account,
        proposal_id=proposal_id,
        action="cast",
        choice=[0],
        voter_memo="Supporting option 0",
    )

    print(f"Derived proposal_id: {proposal_id}")
    print(f"Atomic proposal transaction ops ({len(proposal_ops)}):")
    for op in proposal_ops:
        print(" ", op.json())
    print("Vote op:")
    print(" ", vote_op.json())

    if not args.broadcast:
        print("\nDry run complete. Re-run with --broadcast and keys to publish on-chain.")
        return

    keys = [k for k in (os.getenv("HIVE_ACTIVE_KEY"), os.getenv("HIVE_POSTING_KEY")) if k]
    hive = Hive(keys=keys, nobroadcast=not args.broadcast)
    client = CortexSignal(hive)

    # 2. Broadcast atomic proposal + paired fee transfer (Active key).
    pid, proposal_tx = client.create_proposal(
        args.account,
        symbol=args.symbol,
        title="Keep staking rewards unchanged?",
        summary="Should we keep staking rewards as they are?",
        options=["Yes", "No", "Abstain"],
        starts_at=starts_at,
        ends_at=ends_at,
        fee_quantity=args.fee,
        fee_precision=args.precision,
    )
    print(f"\nBroadcasted proposal {pid}: {proposal_tx.get('trx_id', proposal_tx)}")

    # 3. Broadcast a vote on that proposal (Posting key).
    vote_tx = client.vote(
        args.account,
        proposal_id=pid,
        action="cast",
        choice=[0],
        voter_memo="Supporting option 0",
    )
    print(f"Broadcasted vote: {vote_tx.get('trx_id', vote_tx)}")


if __name__ == "__main__":
    main()
