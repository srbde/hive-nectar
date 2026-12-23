"""Example: stream and print valid ``cortex_signal_v1`` operations from Hive."""

from __future__ import annotations

import argparse
import json

from nectar import Hive
from nectar.blockchain import Blockchain
from nectar.cortex_signal import stream_cortex_signal_ops


def main() -> None:
    parser = argparse.ArgumentParser(description="Stream valid cortex_signal_v1 operations.")
    parser.add_argument("--start", type=int, default=None, help="Starting block number (optional)")
    parser.add_argument("--stop", type=int, default=None, help="Stopping block number (optional)")
    parser.add_argument(
        "--mode",
        choices=("irreversible", "head"),
        default="irreversible",
        help="Blockchain stream mode (default: irreversible)",
    )
    parser.add_argument(
        "--op",
        action="append",
        dest="op_types",
        default=None,
        help="Filter to specific cortex_signal_v1 op type(s) (repeatable)",
    )
    args = parser.parse_args()

    hive = Hive()
    bc = Blockchain(blockchain_instance=hive, mode=args.mode)

    stream_kwargs = {}
    if args.start is not None:
        stream_kwargs["start"] = args.start
    if args.stop is not None:
        stream_kwargs["stop"] = args.stop

    print(f"Streaming cortex_signal_v1 operations (mode={args.mode})...")
    for event in stream_cortex_signal_ops(bc, op_types=args.op_types, **stream_kwargs):
        print(
            f"[block {event.block_num}] {event.op} by @{event.signer} ({event.auth_type}) "
            f"tx={event.trx_id}: {json.dumps(event.payload, ensure_ascii=False)}"
        )


if __name__ == "__main__":
    main()
