"""Unit tests for Cortex Signal (``cortex_signal_v1``) protocol support."""

from __future__ import annotations

import json
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from nectar.cortex_signal import (
    APP_STRING,
    CUSTOM_JSON_ID,
    FEE_DESTINATION,
    OP_CREATE_PROPOSAL,
    OP_LINK_WALLET,
    OP_NFT_SIGNAL,
    OP_SET_PROXY,
    OP_SET_TOKEN_POLICY,
    OP_TOKEN_FLAG,
    OP_TOKEN_OPT_IN,
    OP_VOTE,
    SSC_CUSTOM_JSON_ID,
    CortexSignal,
    CortexSignalValidationError,
    build_atomic_proposal_ops,
    build_create_proposal_op,
    build_create_proposal_payload,
    build_fee_transfer_op,
    build_fee_transfer_payload,
    build_link_wallet_op,
    build_nft_signal_op,
    build_set_proxy_op,
    build_set_token_policy_op,
    build_token_flag_op,
    build_token_opt_in_op,
    build_vote_op,
    canonical_json,
    compute_proposal_id,
    compute_snapshot_sha256,
    filter_cortex_signal_ops,
    format_fee_memo,
    format_units,
    is_legacy_bridge_symbol,
    is_valid_hive_account,
    is_valid_nft_symbol,
    is_valid_symbol,
    normalize_proposal_kind,
    parse_custom_json_op,
    parse_fee_memo,
    parse_units,
    sha256_hex,
    validate_op,
    verify_snapshot,
)

# ---------------------------------------------------------------------------
# Golden test vectors from the JavaScript reference implementation (Issue #67)
# ---------------------------------------------------------------------------

VECTOR_1_CANONICAL = (
    '{"author":"alice","ends_at":"2027-01-08T00:00:00Z",'
    '"options":["Yes","No","Abstain"],"starts_at":"2027-01-01T00:00:00Z",'
    '"summary":"Should we keep staking rewards as they are?","symbol":"LEO",'
    '"title":"Keep staking rewards unchanged?","voting_mode":"single",'
    '"weight_mode":"staked_only"}'
)
VECTOR_1_ID = "bb30ca20c1c9795a441eb59d46cab8b11d9f6bf46de5fc1a1c490d4b67cfdc67"

VECTOR_2_CANONICAL = (
    '{"author":"bob","ends_at":"2027-02-01T00:00:00Z",'
    '"options":["A","B"],"starts_at":"2027-01-25T00:00:00Z",'
    '"summary":"","symbol":"PIMP","title":"Minimal",'
    '"voting_mode":"single","weight_mode":"staked_only"}'
)
VECTOR_2_ID = "87d46d09823e92db1622891dd405928fe3d2f1ecf036c8d6d6d222de5bdc6c71"


class TestGoldenVectors:
    def test_vector_1_all_fields(self) -> None:
        obj = {
            "author": "alice",
            "ends_at": "2027-01-08T00:00:00Z",
            "options": ["Yes", "No", "Abstain"],
            "starts_at": "2027-01-01T00:00:00Z",
            "summary": "Should we keep staking rewards as they are?",
            "symbol": "LEO",
            "title": "Keep staking rewards unchanged?",
            "voting_mode": "single",
            "weight_mode": "staked_only",
        }
        assert canonical_json(obj) == VECTOR_1_CANONICAL
        pid = compute_proposal_id(**obj)
        assert pid == VECTOR_1_ID

        fee_payload = build_fee_transfer_payload(
            symbol="LEO",
            quantity="1",
            precision=3,
            proposal_id=pid,
        )
        assert fee_payload == {
            "contractName": "tokens",
            "contractAction": "transfer",
            "contractPayload": {
                "symbol": "LEO",
                "to": "open.mithril",
                "quantity": "1.000",
                "memo": f"cortex-signal:{VECTOR_1_ID}",
            },
        }
        assert parse_fee_memo(fee_payload["contractPayload"]["memo"]) == VECTOR_1_ID

    def test_vector_2_defaults(self) -> None:
        pid = compute_proposal_id(
            author="bob",
            ends_at="2027-02-01T00:00:00Z",
            options=["A", "B"],
            starts_at="2027-01-25T00:00:00Z",
            symbol="PIMP",
            title="Minimal",
        )
        assert sha256_hex(VECTOR_2_CANONICAL) == VECTOR_2_ID
        assert pid == VECTOR_2_ID

    def test_vector_3_timestamp_hashed_verbatim(self) -> None:
        pid_z = compute_proposal_id(
            author="alice",
            ends_at="2027-01-08T00:00:00Z",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            summary="Should we keep staking rewards as they are?",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            voting_mode="single",
            weight_mode="staked_only",
        )
        pid_ms = compute_proposal_id(
            author="alice",
            ends_at="2027-01-08T00:00:00.000Z",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            summary="Should we keep staking rewards as they are?",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            voting_mode="single",
            weight_mode="staked_only",
        )
        assert pid_z == VECTOR_1_ID
        assert pid_ms != pid_z

    def test_canonical_json_preserves_utf8_non_ascii(self) -> None:
        # Must NOT escape non-ASCII like json.dumps default ensure_ascii=True
        encoded = canonical_json({"b": 1, "a": "café"})
        assert encoded == '{"a":"café","b":1}'
        assert "\\u00e9" not in encoded

    def test_kind_subject_and_subject_type_excluded_from_proposal_id(self) -> None:
        payload_plain = build_create_proposal_payload(
            author="alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
        )
        payload_with_meta = build_create_proposal_payload(
            author="alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
            kind="stewardship",
            subject=["alice", "bob"],
            subject_type="nft",
        )
        assert payload_plain["proposal_id"] == VECTOR_1_ID
        assert payload_with_meta["proposal_id"] == VECTOR_1_ID


class TestExactIntegerAmounts:
    def test_parse_and_format_units_basic(self) -> None:
        assert parse_units("1", 3) == 1000
        assert parse_units("1.000", 3) == 1000
        assert parse_units("0.001", 3) == 1
        assert parse_units("0", 8) == 0
        assert format_units(1000, 3) == "1.000"
        assert format_units(1, 3) == "0.001"
        assert format_units(42, 0) == "42"
        assert format_units(-1234, 3) == "-1.234"

    def test_large_amounts_above_2_64_no_float_loss(self) -> None:
        # 8-decimal token supply exceeding 2^64 in base units (10^20 > 2^64)
        huge = "1234567890123.45678901"
        raw = parse_units(huge, 8)
        assert raw == 123456789012345678901
        assert raw > 2**64
        assert format_units(raw, 8) == huge

    @pytest.mark.parametrize(
        "bad_value,precision,exc",
        [
            (1.5, 3, TypeError),
            (100, 3, TypeError),
            ("-1.0", 3, ValueError),
            (" 1.0", 3, ValueError),
            ("1.0 ", 3, ValueError),
            ("1e3", 3, ValueError),
            ("1.2345", 3, ValueError),
            ("1.0", 0, ValueError),
            ("", 3, ValueError),
            (".5", 3, ValueError),
            ("1.", 3, ValueError),
            ("1.0", -1, ValueError),
            ("1.0", 31, ValueError),
            ("1.0", True, ValueError),
        ],
    )
    def test_parse_units_rejects_invalid(self, bad_value, precision, exc) -> None:
        with pytest.raises(exc):
            parse_units(bad_value, precision)

    def test_format_units_rejects_bool_and_float(self) -> None:
        with pytest.raises(TypeError):
            format_units(cast(Any, 1.0), 3)
        with pytest.raises(TypeError):
            format_units(cast(Any, True), 3)


class TestIdentifiersAndMemos:
    @pytest.mark.parametrize(
        "name,expected",
        [
            ("alice", True),
            ("open.mithril", True),
            ("a-b", True),
            ("abc.def.ghi", True),
            ("ab", False),  # too short
            ("a" * 17, False),  # too long
            ("Alice", False),  # uppercase
            ("1alice", False),  # starts with digit
            ("alice-", False),  # ends with hyphen
            ("alice..bob", False),  # empty segment
            ("a.bob", False),  # segment < 3 chars
            ("alice\n", False),  # trailing newline
        ],
    )
    def test_hive_account_validation(self, name: str, expected: bool) -> None:
        assert is_valid_hive_account(name) is expected

    @pytest.mark.parametrize(
        "symbol,expected",
        [
            ("LEO", True),
            ("SWAP.HIVE", True),
            ("A_B-1.2", True),
            ("A" * 20, True),
            ("A" * 21, False),
            ("leo", False),
            ("", False),
            ("LEO\n", False),
            ("LEO!", False),
        ],
    )
    def test_symbol_validation(self, symbol: str, expected: bool) -> None:
        assert is_valid_symbol(symbol) is expected

    def test_nft_and_bridge_helpers(self) -> None:
        assert is_valid_nft_symbol("PUNK") is True
        assert is_valid_nft_symbol("NFT1234567") is True
        assert is_valid_nft_symbol("NFT12345678") is False
        assert is_valid_nft_symbol("SWAP.HIVE") is False
        assert is_legacy_bridge_symbol("SWAP.HIVE") is True
        assert is_legacy_bridge_symbol("LEO") is False

    def test_fee_memo_roundtrip_and_strict_parsing(self) -> None:
        memo = format_fee_memo(VECTOR_1_ID)
        assert memo == f"cortex-signal:{VECTOR_1_ID}"
        assert parse_fee_memo(memo) == VECTOR_1_ID
        assert parse_fee_memo(f"cortex-signal:{VECTOR_1_ID.upper()}") is None
        assert parse_fee_memo(f"cortex-signal:{VECTOR_1_ID} ") is None
        assert parse_fee_memo(f" {memo}") is None
        assert parse_fee_memo("cortex-signal:short") is None
        assert parse_fee_memo(None) is None


class TestValidationLimits:
    def _base_proposal(self, **overrides):
        base = {
            "app": APP_STRING,
            "op": OP_CREATE_PROPOSAL,
            "proposal_id": VECTOR_1_ID,
            "symbol": "LEO",
            "title": "Valid Title",
            "summary": "Valid summary",
            "options": ["Yes", "No"],
            "voting_mode": "single",
            "weight_mode": "staked_only",
            "starts_at": "2027-01-01T00:00:00Z",
            "ends_at": "2027-01-08T00:00:00Z",
        }
        base.update(overrides)
        return base

    def test_rejects_bad_envelope(self) -> None:
        assert not validate_op("not-a-dict").valid
        assert not validate_op({"app": "wrong", "op": OP_VOTE}).valid
        assert not validate_op({"app": APP_STRING, "op": "unknown_op"}).valid
        assert not validate_op({"app": APP_STRING, "op": OP_TOKEN_OPT_IN, "v": 2}).valid
        assert not validate_op({"app": APP_STRING, "op": OP_TOKEN_OPT_IN, "v": True}).valid

    @pytest.mark.parametrize(
        "overrides",
        [
            {"proposal_id": "not-a-sha256"},
            {"proposal_id": VECTOR_1_ID.upper()},
            {"symbol": "leo"},
            {"symbol": "A" * 21},
            {"title": ""},
            {"title": "   "},
            {"title": "x" * 141},
            {"summary": "x" * 4001},
            {"options": ["OnlyOne"]},
            {"options": [f"Opt {i}" for i in range(9)]},
            {"options": ["Yes", "Yes"]},
            {"options": ["Yes", " Yes "]},
            {"options": ["Yes", ""]},
            {"options": ["Yes", "x" * 81]},
            {"voting_mode": "quadratic"},
            {"weight_mode": "liquid_only"},
            {"starts_at": "2027-01-01 00:00:00Z"},
            {"starts_at": "2026-02-31T00:00:00Z"},  # impossible calendar date
            {"ends_at": "2027-01-01T00:00:00Z"},  # ends_at == starts_at
            {"ends_at": "2026-12-31T00:00:00Z"},  # ends_at < starts_at
            {"ends_at": "2027-04-02T00:00:01Z"},  # > 90 days (Jan 1 + 90d = Apr 1)
            {"kind": "invalid_kind"},
            {"kind": "stewardship", "subject": ["alice"]},  # needs 2 accounts
            {"subject": ["alice", "alice"]},  # duplicate accounts
            {"subject": ["alice", "bob", "charlie"]},  # > 2 accounts
            {"subject": ["BAD_ACCOUNT"]},
            {"subject_type": "nft", "symbol": "SWAP.HIVE"},  # dots invalid for NFT symbol
        ],
    )
    def test_create_proposal_rejects_limit_violations(self, overrides) -> None:
        res = validate_op(self._base_proposal(**overrides))
        assert not res.valid, f"Expected failure for {overrides}"

    def test_create_proposal_accepts_exact_90_day_duration(self) -> None:
        # 2027 is non-leap: Jan(31)+Feb(28)+Mar(31) = 90 days -> Apr 1 00:00:00Z
        res = validate_op(
            self._base_proposal(
                starts_at="2027-01-01T00:00:00Z",
                ends_at="2027-04-01T00:00:00Z",
            )
        )
        assert res.valid

    def test_vote_limits(self) -> None:
        assert not validate_op(
            {"app": APP_STRING, "op": OP_VOTE, "proposal_id": VECTOR_1_ID, "choice": []}
        ).valid
        assert not validate_op(
            {"app": APP_STRING, "op": OP_VOTE, "proposal_id": VECTOR_1_ID, "choice": [True]}
        ).valid
        assert not validate_op(
            {"app": APP_STRING, "op": OP_VOTE, "proposal_id": VECTOR_1_ID, "choice": [0, 0]}
        ).valid
        assert not validate_op(
            {"app": APP_STRING, "op": OP_VOTE, "proposal_id": VECTOR_1_ID, "choice": [8]}
        ).valid
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_VOTE,
                "proposal_id": VECTOR_1_ID,
                "choice": [0],
                "voter_memo": "x" * 281,
            }
        ).valid
        retract = validate_op(
            {"app": APP_STRING, "op": OP_VOTE, "proposal_id": VECTOR_1_ID, "action": "retract"}
        )
        assert retract.valid
        assert retract.value is not None
        assert retract.value["choice"] == []

    def test_set_token_policy_rejects_fee_destination_and_empty(self) -> None:
        assert not validate_op(
            {"app": APP_STRING, "op": OP_SET_TOKEN_POLICY, "symbol": "LEO"}
        ).valid
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_SET_TOKEN_POLICY,
                "symbol": "LEO",
                "fee_amount": "5.000",
                "fee_destination": "attacker",
            }
        ).valid
        assert validate_op(
            {
                "app": APP_STRING,
                "op": OP_SET_TOKEN_POLICY,
                "symbol": "LEO",
                "fee_amount": "5.000",
                "fallback_mode": "stake_gated",
                "min_stake_to_propose": "100.000",
            }
        ).valid

    def test_other_ops_limits(self) -> None:
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_TOKEN_OPT_IN,
                "symbol": "LEO",
                "action": "add",
                "note": "x" * 141,
            }
        ).valid
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_TOKEN_FLAG,
                "symbol": "LEO",
                "action": "add",
                "flag": "scam",
            }
        ).valid
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_NFT_SIGNAL,
                "symbol": "BAD.NFT",
                "signal": "important",
            }
        ).valid
        assert not validate_op(
            {
                "app": APP_STRING,
                "op": OP_LINK_WALLET,
                "action": "request",
                "primary": "alice",
                "linked": "alice",
            }
        ).valid
        assert not validate_op(
            {"app": APP_STRING, "op": OP_SET_PROXY, "proxy": "BAD_ACCT", "symbol": "*"}
        ).valid
        # Clearing proxy with "" normalizes to None
        cleared = validate_op({"app": APP_STRING, "op": OP_SET_PROXY, "proxy": "", "symbol": "*"})
        assert cleared.valid and cleared.value is not None and cleared.value["proxy"] is None

    def test_normalize_proposal_kind(self) -> None:
        assert normalize_proposal_kind(kind="stewardship", subject=["alice", "bob"]) == (
            "stewardship",
            ["alice", "bob"],
        )
        assert normalize_proposal_kind(kind="stewardship", subject=["alice"]) == ("", ["alice"])
        assert normalize_proposal_kind(kind="bogus", subject=["BAD"]) == ("", [])


class TestOperationBuildersAndClient:
    def test_all_eight_op_builders(self) -> None:
        ops = [
            build_token_opt_in_op("alice", symbol="LEO", action="add", tier="core", note="café"),
            build_token_flag_op("alice", symbol="DEADCOIN", action="add", note="inactive"),
            build_nft_signal_op("alice", symbol="PUNK", signal="important", note="active"),
            build_set_proxy_op("alice", proxy="bob", symbol="*"),
            build_link_wallet_op("alice", action="request", primary="alice", linked="alice-alt"),
            build_create_proposal_op(
                "alice",
                symbol="LEO",
                title="Keep staking rewards unchanged?",
                summary="Should we keep staking rewards as they are?",
                options=["Yes", "No", "Abstain"],
                starts_at="2027-01-01T00:00:00Z",
                ends_at="2027-01-08T00:00:00Z",
            ),
            build_vote_op("alice", proposal_id=VECTOR_1_ID, choice=[0], voter_memo="yes"),
            build_set_token_policy_op("alice", symbol="LEO", fee_amount="10.000"),
        ]
        for op in ops:
            data = op.json()
            assert data["id"] == CUSTOM_JSON_ID
            assert data["required_posting_auths"] == ["alice"]
            assert data["required_auths"] == []
            parsed = json.loads(data["json"])
            assert validate_op(parsed).valid

        # Verify UTF-8 non-ASCII is preserved in Custom_json payload string
        assert "café" in ops[0].json()["json"]

    def test_builders_validate_signer_rules(self) -> None:
        with pytest.raises(CortexSignalValidationError):
            build_set_proxy_op("alice", proxy="alice")
        with pytest.raises(CortexSignalValidationError):
            build_link_wallet_op("bob", action="request", primary="alice", linked="bob")
        with pytest.raises(CortexSignalValidationError):
            build_link_wallet_op("alice", action="confirm", primary="alice", linked="bob")
        with pytest.raises(CortexSignalValidationError):
            build_fee_transfer_op(
                "alice",
                symbol="LEO",
                quantity="1.000",
                proposal_id=VECTOR_1_ID,
                to="not.mithril",
            )

    def test_atomic_proposal_with_and_without_fee(self) -> None:
        pid, ops = build_atomic_proposal_ops(
            "alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
            fee_quantity="1",
            fee_precision=3,
        )
        assert pid == VECTOR_1_ID
        assert len(ops) == 2

        prop_json = ops[0].json()
        fee_json = ops[1].json()
        assert prop_json["id"] == CUSTOM_JSON_ID
        assert prop_json["required_auths"] == ["alice"]
        assert prop_json["required_posting_auths"] == []

        assert fee_json["id"] == SSC_CUSTOM_JSON_ID
        assert fee_json["required_auths"] == ["alice"]
        assert fee_json["required_posting_auths"] == []
        fee_body = json.loads(fee_json["json"])
        assert fee_body["contractPayload"]["to"] == FEE_DESTINATION
        assert fee_body["contractPayload"]["quantity"] == "1.000"
        assert fee_body["contractPayload"]["memo"] == f"cortex-signal:{VECTOR_1_ID}"

        # Without fee (stake_gated): single posting-key op
        pid2, ops2 = build_atomic_proposal_ops(
            "alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
            fee_quantity=None,
        )
        assert pid2 == VECTOR_1_ID
        assert len(ops2) == 1
        assert ops2[0].json()["required_posting_auths"] == ["alice"]
        assert ops2[0].json()["required_auths"] == []

    def test_cortex_signal_client_broadcasts_via_finalize_op(self) -> None:
        mock_hive = MagicMock()
        mock_hive.finalizeOp.return_value = {"trx_id": "deadbeef"}
        client = CortexSignal(mock_hive)

        pid, res = client.create_proposal(
            "alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
            fee_quantity="1",
            fee_precision=3,
        )
        assert pid == VECTOR_1_ID
        assert res == {"trx_id": "deadbeef"}
        ops_arg, acct_arg, perm_arg = mock_hive.finalizeOp.call_args.args
        assert len(ops_arg) == 2
        assert acct_arg == "alice"
        assert perm_arg == "active"

        client.vote("alice", proposal_id=VECTOR_1_ID, choice=[0])
        _, acct_arg, perm_arg = mock_hive.finalizeOp.call_args.args
        assert acct_arg == "alice"
        assert perm_arg == "posting"


class TestStreamFilter:
    def test_filters_valid_and_skips_invalid_ops(self) -> None:
        valid_vote_op = build_vote_op("alice", proposal_id=VECTOR_1_ID, choice=[1]).json()
        valid_proposal_ops = build_atomic_proposal_ops(
            "alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
            fee_quantity="1",
            fee_precision=3,
        )[1]
        active_proposal = valid_proposal_ops[0].json()
        fee_transfer = valid_proposal_ops[1].json()

        # Proposal with mismatched author vs proposal_id
        mismatched_proposal = dict(active_proposal)
        mismatched_proposal["required_auths"] = ["bob"]

        # Vote illegally signed with active key
        active_vote = dict(valid_vote_op)
        active_vote["required_auths"] = ["alice"]
        active_vote["required_posting_auths"] = []

        # Self-proxy
        self_proxy = {
            "type": "custom_json",
            "id": CUSTOM_JSON_ID,
            "required_auths": [],
            "required_posting_auths": ["alice"],
            "json": json.dumps(
                {"app": APP_STRING, "op": OP_SET_PROXY, "proxy": "alice", "symbol": "*"}
            ),
        }

        # Conflicting auths
        conflicting_auth = dict(valid_vote_op)
        conflicting_auth["required_auths"] = ["alice"]
        conflicting_auth["required_posting_auths"] = ["alice"]

        # Malformed JSON
        malformed = {
            "type": "custom_json",
            "id": CUSTOM_JSON_ID,
            "required_auths": [],
            "required_posting_auths": ["alice"],
            "json": "{not valid json",
        }

        # raw_ops=True format
        raw_opt_in = {
            "block_num": 1002,
            "trx_num": 3,
            "timestamp": "2027-01-02T00:00:00Z",
            "op": [
                "custom_json",
                build_token_opt_in_op("bob", symbol="LEO", action="add").json(),
            ],
        }

        stream = [
            {"type": "custom_json", "block_num": 1000, "trx_id": "tx1", **valid_vote_op},
            {"type": "custom_json", "block_num": 1001, "trx_id": "tx2", **active_proposal},
            {"type": "custom_json", "block_num": 1001, "trx_id": "tx2", **fee_transfer},
            {"type": "custom_json", "block_num": 1001, **mismatched_proposal},
            {"type": "custom_json", "block_num": 1001, **active_vote},
            self_proxy,
            conflicting_auth,
            malformed,
            raw_opt_in,
        ]

        events = list(filter_cortex_signal_ops(stream))
        assert len(events) == 3
        assert events[0].op == OP_VOTE
        assert events[0].signer == "alice"
        assert events[0].auth_type == "posting"
        assert events[0].block_num == 1000
        assert events[0].trx_id == "tx1"

        assert events[1].op == OP_CREATE_PROPOSAL
        assert events[1].signer == "alice"
        assert events[1].auth_type == "active"

        assert events[2].op == OP_TOKEN_OPT_IN
        assert events[2].signer == "bob"
        assert events[2].block_num == 1002

    def test_stream_tolerates_invalid_display_only_kind_on_proposal(self) -> None:
        payload = build_create_proposal_payload(
            author="alice",
            symbol="LEO",
            title="Keep staking rewards unchanged?",
            summary="Should we keep staking rewards as they are?",
            options=["Yes", "No", "Abstain"],
            starts_at="2027-01-01T00:00:00Z",
            ends_at="2027-01-08T00:00:00Z",
        )
        payload["kind"] = "unknown_future_kind"
        op_event = {
            "type": "custom_json",
            "id": CUSTOM_JSON_ID,
            "required_auths": [],
            "required_posting_auths": ["alice"],
            "json": json.dumps(payload),
        }
        event = parse_custom_json_op(op_event)
        assert event is not None
        assert event.op == OP_CREATE_PROPOSAL
        assert "kind" not in event.payload


class TestSnapshotVerifier:
    def _make_token_snapshot(self, weight_mode: str = "staked_only") -> dict:
        # Voter 1: alice (own 1000 staked, 500 liquid; proxied charlie 2000 staked, 100 liquid) -> choice [0]
        # Voter 2: bob (own 3000 staked, 400 liquid; no proxies) -> choice [1]
        alice_counted = "3600" if weight_mode == "staked_plus_liquid" else "3000"
        bob_counted = "3400" if weight_mode == "staked_plus_liquid" else "3000"
        total_counted = "7000" if weight_mode == "staked_plus_liquid" else "6000"

        body = {
            "proposal_id": VECTOR_1_ID,
            "symbol": "LEO",
            "network": "he-v1",
            "weight_mode": weight_mode,
            "captured_at": "2027-01-08T00:00:03Z",
            "hive_head_block": 100000000,
            "voters": [
                {
                    "account": "alice",
                    "bundle_primary": None,
                    "choice": [0],
                    "voter_memo": "",
                    "own_staked_raw": "1000",
                    "own_liquid_raw": "500",
                    "proxied_staked_raw": "2000",
                    "proxied_liquid_raw": "100",
                    "total_staked_raw": "3000",
                    "total_liquid_raw": "600",
                    "total_staked_plus_liquid_raw": "3600",
                    "proxied_count": 1,
                    "proxied_accounts": [
                        {"account": "charlie", "staked_raw": "2000", "liquid_raw": "100"}
                    ],
                    "liquid_raw": "600",
                    "staked_raw": "3000",
                    "counted_raw": alice_counted,
                    "weight_raw": alice_counted,
                    "weight_mode": weight_mode,
                    "block_num": 99999900,
                    "block_time": "2027-01-02T00:00:00Z",
                    "tx_id": "tx_alice",
                },
                {
                    "account": "bob",
                    "bundle_primary": None,
                    "choice": [1],
                    "voter_memo": "",
                    "own_staked_raw": "3000",
                    "own_liquid_raw": "400",
                    "proxied_staked_raw": "0",
                    "proxied_liquid_raw": "0",
                    "total_staked_raw": "3000",
                    "total_liquid_raw": "400",
                    "total_staked_plus_liquid_raw": "3400",
                    "proxied_count": 0,
                    "proxied_accounts": [],
                    "liquid_raw": "400",
                    "staked_raw": "3000",
                    "counted_raw": bob_counted,
                    "weight_raw": bob_counted,
                    "weight_mode": weight_mode,
                    "block_num": 99999910,
                    "block_time": "2027-01-03T00:00:00Z",
                    "tx_id": "tx_bob",
                },
            ],
            "tallies": {
                "total_voters": 2,
                "total_proxied_accounts": 1,
                "headcount": [1, 1, 0],
                "proxied_headcount": [1, 0, 0],
                "total_accounts": [2, 1, 0],
                "staked_weight_raw": ["3000", "3000", "0"],
                "liquid_weight_raw": ["600", "400", "0"],
                "staked_plus_liquid_weight_raw": ["3600", "3400", "0"],
                "weight_raw": [alice_counted, bob_counted, "0"],
                "total_staked_participating_raw": "6000",
                "total_liquid_participating_raw": "1000",
                "total_counted_participating_raw": total_counted,
                "opted_in_stake_raw": "6000",
            },
        }
        body["snapshot_sha256"] = compute_snapshot_sha256(body)
        return body

    def test_valid_token_snapshot_staked_only_and_staked_plus_liquid(self) -> None:
        for mode in ("staked_only", "staked_plus_liquid"):
            snap = self._make_token_snapshot(mode)
            # rpc_endpoint must be ignored by hash computation
            snap["rpc_endpoint"] = "https://api.hive.blog"
            res = verify_snapshot(snap)
            assert res.valid, res.errors
            assert res.sha256_valid
            assert res.tallies_valid

    def test_detects_tampered_sha256(self) -> None:
        snap = self._make_token_snapshot()
        snap["snapshot_sha256"] = "0" * 64
        res = verify_snapshot(snap)
        assert not res.valid
        assert not res.sha256_valid
        assert res.tallies_valid

    def test_detects_tampered_tallies_even_if_rehashed(self) -> None:
        snap = self._make_token_snapshot()
        snap["tallies"]["staked_weight_raw"][0] = "9999"
        snap["snapshot_sha256"] = compute_snapshot_sha256(snap)
        res = verify_snapshot(snap)
        assert not res.valid
        assert res.sha256_valid
        assert not res.tallies_valid

    def test_valid_and_tampered_nft_snapshot(self) -> None:
        body = {
            "proposal_id": VECTOR_2_ID,
            "symbol": "PUNK",
            "network": "he-v1",
            "weight_mode": "staked_only",
            "subject_type": "nft",
            "captured_at": "2027-02-01T00:00:03Z",
            "hive_head_block": 100000100,
            "voters": [
                {"account": "alice", "choice": [0], "standing": True},
                {"account": "bob", "choice": [1], "standing": False},
                {"account": "charlie", "choice": [0], "standing": None},
            ],
            "tallies": {
                "subject_type": "nft",
                "total_voters": 3,
                "counted_voters": 1,
                "without_standing": 1,
                "unchecked": 1,
                "headcount": [1, 0],
            },
        }
        body["snapshot_sha256"] = compute_snapshot_sha256(body)
        assert verify_snapshot(body).valid

        body["tallies"]["headcount"] = [2, 0]
        body["snapshot_sha256"] = compute_snapshot_sha256(body)
        res = verify_snapshot(body)
        assert not res.valid
        assert not res.tallies_valid
