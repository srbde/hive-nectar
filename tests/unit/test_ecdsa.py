from binascii import unhexlify

import pytest

import nectargraphenebase.ecdsasig as ecda
from nectargraphenebase.account import PrivateKey

wif = "5J4KCbg1G3my9b9hCaQXnHSm6vrwW9xQTJS6ZciW2Kek7cCkCEk"


@pytest.mark.parametrize("module", ["cryptography", "secp256k1", "ecdsa"])
def test_sign_message(module):
    pub_key = PrivateKey(wif).pubkey.compressed()
    signature = ecda.sign_message("Foobar", wif)
    pub_key_sig = ecda.verify_message("Foobar", signature)
    assert pub_key_sig == unhexlify(pub_key)


@pytest.mark.parametrize("module", ["cryptography", "secp256k1"])
def test_sign_message_cross(module):
    pub_key = PrivateKey(wif).pubkey.compressed()
    signature = ecda.sign_message("Foobar", wif)
    pub_key_sig = ecda.verify_message("Foobar", signature)
    assert pub_key_sig == unhexlify(pub_key)


@pytest.mark.parametrize("module", ["cryptography", "secp256k1", "ecdsa"])
def test_wrong_signature(module):
    pub_key = PrivateKey(wif).pubkey.compressed()
    signature = ecda.sign_message("Foobar", wif)
    # Corrupt the signature by changing the last byte
    corrupted_signature = signature[:-1] + bytes([signature[-1] ^ 0xFF])
    pub_key_sig = ecda.verify_message("Foobar", corrupted_signature)
    assert pub_key_sig != unhexlify(pub_key)


def test_verify_message_uncompressed_recovery_header():
    pub_key = PrivateKey(wif).pubkey.compressed()
    signature = ecda.sign_message("Foobar", wif)
    assert 31 <= signature[0] <= 34
    # Convert compressed header (31..34) to uncompressed Hive header (27..30)
    uncompressed_sig = bytes([signature[0] - 4]) + signature[1:]
    assert 27 <= uncompressed_sig[0] <= 30
    recovered = ecda.verify_message("Foobar", uncompressed_sig)
    assert recovered == unhexlify(pub_key)


@pytest.mark.parametrize("bad_header", [0, 26, 35, 255])
def test_verify_message_rejects_out_of_range_header(bad_header):
    signature = ecda.sign_message("Foobar", wif)
    bad_sig = bytes([bad_header]) + signature[1:]
    assert ecda.verify_message("Foobar", bad_sig) is None


def test_verify_message_rejects_wrong_length():
    assert ecda.verify_message("Foobar", b"") is None
    assert ecda.verify_message("Foobar", b"\x1f" * 64) is None
    assert ecda.verify_message("Foobar", b"\x1f" * 66) is None
