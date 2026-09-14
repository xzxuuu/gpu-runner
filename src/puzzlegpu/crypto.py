from __future__ import annotations

import hashlib
import hmac

from coincurve import PrivateKey
from Crypto.Hash import keccak

CURVE_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
PATH = (44 | 0x80000000, 60 | 0x80000000, 0 | 0x80000000, 0, 0)
VECTOR_MNEMONIC = " ".join(["abandon"] * 11 + ["about"])
VECTOR_ADDRESS = "0x9858effd232b4033e47d90003d41ec34ecaeda94"


def checksum_valid_indices(indices: tuple[int, ...]) -> bool:
    if len(indices) != 12 or any(index < 0 or index >= 2048 for index in indices):
        return False
    accumulator = 0
    for index in indices:
        accumulator = (accumulator << 11) | index
    checksum = accumulator & 0xF
    entropy = (accumulator >> 4).to_bytes(16, "big")
    return hashlib.sha256(entropy).digest()[0] >> 4 == checksum


def entropy_to_indices(entropy: bytes) -> tuple[int, ...]:
    if len(entropy) != 16:
        raise ValueError("CUDA v1 supports 128-bit entropy / 12-word mnemonics")
    checksum = hashlib.sha256(entropy).digest()[0] >> 4
    combined = (int.from_bytes(entropy, "big") << 4) | checksum
    return tuple((combined >> (11 * (11 - index))) & 0x7FF for index in range(12))


def entropy_to_mnemonic(entropy: bytes, wordlist: tuple[str, ...]) -> str:
    if len(wordlist) != 2048:
        raise ValueError("wordlist must contain 2,048 entries")
    return " ".join(wordlist[index] for index in entropy_to_indices(entropy))


def derive_address(mnemonic: str) -> str:
    seed = hashlib.pbkdf2_hmac("sha512", mnemonic.encode(), b"mnemonic", 2048)
    digest = hmac.new(b"Bitcoin seed", seed, hashlib.sha512).digest()
    private = int.from_bytes(digest[:32], "big")
    chain_code = digest[32:]
    if not 0 < private < CURVE_ORDER:
        raise ValueError("invalid BIP32 master private key")

    for child_number in PATH:
        if child_number & 0x80000000:
            data = b"\x00" + private.to_bytes(32, "big")
        else:
            data = PrivateKey(private.to_bytes(32, "big")).public_key.format(
                compressed=True
            )
        data += child_number.to_bytes(4, "big")
        digest = hmac.new(chain_code, data, hashlib.sha512).digest()
        tweak = int.from_bytes(digest[:32], "big")
        if tweak >= CURVE_ORDER:
            raise ValueError("invalid BIP32 child tweak; retry semantics not implemented")
        private = (private + tweak) % CURVE_ORDER
        if private == 0:
            raise ValueError("invalid zero BIP32 child key; retry semantics not implemented")
        chain_code = digest[32:]

    public = PrivateKey(private.to_bytes(32, "big")).public_key.format(
        compressed=False
    )[1:]
    digest_keccak = keccak.new(digest_bits=256)
    digest_keccak.update(public)
    return "0x" + digest_keccak.digest()[-20:].hex()


def selftest() -> None:
    actual = derive_address(VECTOR_MNEMONIC)
    if actual != VECTOR_ADDRESS:
        raise RuntimeError(f"canonical vector mismatch: {actual} != {VECTOR_ADDRESS}")
