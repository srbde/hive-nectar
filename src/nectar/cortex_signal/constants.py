"""Protocol constants, enums, regex patterns, and limits for ``cortex_signal_v1``."""

from __future__ import annotations

import re

CUSTOM_JSON_ID = "cortex_signal_v1"
APP_STRING = "cortex-signal/1"
SCHEMA_VERSION = 1
MEMO_PREFIX = "cortex-signal:"
SSC_CUSTOM_JSON_ID = "ssc-mainnet-hive"

# Fixed proposal-fee destination. Not configurable per token, config, or policy.
FEE_DESTINATION = "open.mithril"

OP_TOKEN_OPT_IN = "token_opt_in"
OP_TOKEN_FLAG = "token_flag"
OP_NFT_SIGNAL = "nft_signal"
OP_SET_PROXY = "set_proxy"
OP_LINK_WALLET = "link_wallet"
OP_CREATE_PROPOSAL = "create_proposal"
OP_VOTE = "vote"
OP_SET_TOKEN_POLICY = "set_token_policy"

VALID_OPS: frozenset[str] = frozenset(
    {
        OP_TOKEN_OPT_IN,
        OP_TOKEN_FLAG,
        OP_NFT_SIGNAL,
        OP_SET_PROXY,
        OP_LINK_WALLET,
        OP_CREATE_PROPOSAL,
        OP_VOTE,
        OP_SET_TOKEN_POLICY,
    }
)

TOKEN_FLAG_DEAD = "dead"
VALID_TOKEN_FLAGS: frozenset[str] = frozenset({TOKEN_FLAG_DEAD})

PROPOSAL_KIND_SENTIMENT = "sentiment"
PROPOSAL_KIND_STEWARDSHIP = "stewardship"
PROPOSAL_KIND_CHANGE = "change"
VALID_PROPOSAL_KINDS: frozenset[str] = frozenset(
    {
        PROPOSAL_KIND_SENTIMENT,
        PROPOSAL_KIND_STEWARDSHIP,
        PROPOSAL_KIND_CHANGE,
    }
)
MAX_SUBJECT_ACCOUNTS = 2

SUBJECT_TYPE_TOKEN = "token"
SUBJECT_TYPE_NFT = "nft"
VALID_SUBJECT_TYPES: frozenset[str] = frozenset({SUBJECT_TYPE_TOKEN, SUBJECT_TYPE_NFT})

NFT_SIGNAL_IMPORTANT = "important"
NFT_SIGNAL_DEAD = "dead"
NFT_SIGNAL_NONE = "none"
VALID_NFT_SIGNALS: frozenset[str] = frozenset(
    {
        NFT_SIGNAL_IMPORTANT,
        NFT_SIGNAL_DEAD,
        NFT_SIGNAL_NONE,
    }
)

GLOBAL_PROXY_SYMBOL = "*"
MAX_PROXY_DEPTH = 4

WEIGHT_MODE_STAKED_ONLY = "staked_only"
WEIGHT_MODE_STAKED_PLUS_LIQUID = "staked_plus_liquid"
VALID_WEIGHT_MODES: frozenset[str] = frozenset(
    {
        WEIGHT_MODE_STAKED_ONLY,
        WEIGHT_MODE_STAKED_PLUS_LIQUID,
    }
)

VOTING_MODE_SINGLE = "single"
VOTING_MODE_MULTI = "multi"
VALID_VOTING_MODES: frozenset[str] = frozenset({VOTING_MODE_SINGLE, VOTING_MODE_MULTI})

FEE_GATE_MODE_LIQUID_FEE = "liquid_fee"
FEE_GATE_MODE_STAKE_GATED = "stake_gated"
VALID_FALLBACK_MODES: frozenset[str] = frozenset(
    {
        FEE_GATE_MODE_LIQUID_FEE,
        FEE_GATE_MODE_STAKE_GATED,
    }
)
NFT_FEE_MODE = "nft_fee"
NFT_FEE_GRACE_HOURS = 72

VALID_OPT_IN_ACTIONS: frozenset[str] = frozenset({"add", "remove"})
VALID_OPT_IN_TIERS: frozenset[str] = frozenset({"core", "watch"})
VALID_LINK_ACTIONS: frozenset[str] = frozenset({"request", "confirm", "revoke"})
VALID_VOTE_ACTIONS: frozenset[str] = frozenset({"cast", "retract"})

SYMBOL_REGEX = re.compile(r"^[A-Z0-9._-]{1,20}\Z")
NFT_SYMBOL_REGEX = re.compile(r"^[A-Z0-9]{1,10}\Z")
PROPOSAL_ID_REGEX = re.compile(r"^[a-f0-9]{64}\Z")
HIVE_ACCOUNT_REGEX = re.compile(r"^[a-z][a-z0-9.-]{1,14}[a-z0-9]\Z")
HIVE_ACCOUNT_SEGMENT_REGEX = re.compile(r"^[a-z][a-z0-9-]{1,14}[a-z0-9]\Z")
DECIMAL_STRING_REGEX = re.compile(r"^\d+(?:\.\d+)?\Z")
ISO_UTC_REGEX = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?Z\Z")

MAX_DECIMAL_STRING_LENGTH = 64
MAX_PRECISION = 30
MIN_PROPOSAL_OPTIONS = 2
MAX_PROPOSAL_OPTIONS = 8
MAX_OPTION_LENGTH = 80
MAX_TITLE_LENGTH = 140
MAX_SUMMARY_LENGTH = 4000
MAX_NOTE_LENGTH = 140
MAX_VOTER_MEMO_LENGTH = 280
MAX_PROPOSAL_DURATION_DAYS = 90
MAX_PROPOSAL_DURATION_SECONDS = MAX_PROPOSAL_DURATION_DAYS * 24 * 60 * 60
