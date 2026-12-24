"""
Bluetooth Mesh cryptographic primitives used by the Häfele integration.

Extracted into a separate pure-Python module (no Home Assistant or Bleak
imports) so the crypto can be unit-tested in isolation against the
BT Mesh spec test vectors.
"""

from __future__ import annotations

from typing import Any


def aes_ccm_encrypt(key: bytes, nonce: bytes, plaintext: bytes, tag_length: int = 4) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESCCM
    cipher = AESCCM(key, tag_length=tag_length)
    return cipher.encrypt(nonce, plaintext, None)


def aes_ccm_decrypt(key: bytes, nonce: bytes, ciphertext_with_tag: bytes, tag_length: int = 4) -> bytes:
    """Decrypt AES-CCM. Raises cryptography.exceptions.InvalidTag on MIC failure."""
    from cryptography.hazmat.primitives.ciphers.aead import AESCCM
    cipher = AESCCM(key, tag_length=tag_length)
    return cipher.decrypt(nonce, ciphertext_with_tag, None)


def aes_ecb(key: bytes, data: bytes) -> bytes:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    cipher = Cipher(algorithms.AES(key), modes.ECB(), backend=default_backend())
    e = cipher.encryptor()
    return e.update(data[:16]) + e.finalize()


def aes_cmac(key: bytes, data: bytes) -> bytes:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import algorithms
    from cryptography.hazmat.primitives.cmac import CMAC
    c = CMAC(algorithms.AES(key), backend=default_backend())
    c.update(data)
    return c.finalize()


def s1(m: bytes) -> bytes:
    """Mesh Profile spec 3.8.2.4: s1(M) = AES-CMAC_ZERO(M)."""
    return aes_cmac(b"\x00" * 16, m)


def k1(n: bytes, salt: bytes, p: bytes) -> bytes:
    """Mesh Profile spec 3.8.2.5: k1(N, SALT, P) = AES-CMAC_T(P), T = AES-CMAC_SALT(N)."""
    t = aes_cmac(salt, n)
    return aes_cmac(t, p)


def beacon_key(net_key: bytes) -> bytes:
    """Mesh Profile spec 3.8.6.3.4: BeaconKey = k1(NetKey, s1("nkbk"), "id128" || 0x01)."""
    return k1(net_key, s1(b"nkbk"), b"id128\x01")


def secure_beacon_auth(
    key: bytes, flags: int, network_id: bytes, iv_index: int,
) -> bytes:
    """Mesh Profile spec 3.9.3.1: 8-byte Authentication Value of a Secure Network Beacon."""
    msg = bytes([flags & 0xFF]) + network_id + iv_index.to_bytes(4, "big")
    return aes_cmac(key, msg)[:8]


def k2(n: bytes, p: bytes) -> tuple[int, bytes, bytes]:
    """Mesh Profile spec 3.8.2.6: derive (NID, EncryptionKey, PrivacyKey) from a NetKey."""
    salt = s1(b"smk2")
    t = aes_cmac(salt, n)
    t1 = aes_cmac(t, p + b"\x01")
    t2 = aes_cmac(t, t1 + p + b"\x02")
    t3 = aes_cmac(t, t2 + p + b"\x03")
    k = (t1 + t2 + t3)[-33:]
    # k layout: 1 bit pad | 7 bits NID | 128 bits EncKey | 128 bits PrivKey
    nid = k[0] & 0x7F
    enc = k[1:17]
    priv = k[17:33]
    return nid, enc, priv


def k4(n: bytes) -> int:
    """Mesh Profile spec 3.8.2.8: derive AID (6-bit) from an AppKey."""
    salt = s1(b"smk4")
    t = aes_cmac(salt, n)
    k = aes_cmac(t, b"id6\x01")
    # AID is the low 6 bits of the last byte (2 bits pad | 6 bits AID)
    return k[-1] & 0x3F


def k3(n: bytes) -> bytes:
    """Mesh Profile spec 3.8.2.7: derive the 8-byte Network ID from a NetKey."""
    salt = s1(b"smk3")
    t = aes_cmac(salt, n)
    k = aes_cmac(t, b"id64\x01")
    return k[-8:]


def network_id_hex(net_key_hex: Any) -> str | None:
    """Network ID of a hex NetKey: names the network without giving the key away.

    Every proxy advertises it anyway. None if the key is not a valid one.
    """
    try:
        net_key = bytes.fromhex(net_key_hex)
    except (TypeError, ValueError):
        return None
    return k3(net_key).hex() if len(net_key) == 16 else None
