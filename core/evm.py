"""Zero-dependency secp256k1 + Keccak-256 for EVM identity. Stdlib only.

Implements exactly what the mesh core needs: derive an address from a private
key, sign an EIP-191 personal message, recover the signer. No third-party code.
"""

import hashlib
import hmac
import secrets

# ---------------------------------------------------------------- Keccak-256

_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
        [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_MASK = (1 << 64) - 1


def _rol(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & _MASK if n else x


def _keccak_f(a):
    for rc in _RC:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [a[i] ^ d[i % 5] for i in range(25)]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rol(a[x + 5 * y], _ROT[x][y])
        a = [b[i] ^ ((~b[(i + 1) % 5 + 5 * (i // 5)]) & b[(i + 2) % 5 + 5 * (i // 5)])
             for i in range(25)]
        a[0] ^= rc
    return a


def keccak256(data: bytes) -> bytes:
    rate = 136
    msg = bytearray(data) + b"\x01"
    while len(msg) % rate:
        msg += b"\x00"
    msg[-1] |= 0x80
    a = [0] * 25
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            a[i] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        a = _keccak_f(a)
    out = b""
    for i in range(4):
        out += a[i].to_bytes(8, "little")
    return out


# ---------------------------------------------------------------- secp256k1

P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
G = (GX, GY)


def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0] and (p[1] + q[1]) % P == 0:
        return None
    if p == q:
        lam = (3 * p[0] * p[0]) * pow(2 * p[1], -1, P) % P
    else:
        lam = (q[1] - p[1]) * pow(q[0] - p[0], -1, P) % P
    x = (lam * lam - p[0] - q[0]) % P
    return (x, (lam * (p[0] - x) - p[1]) % P)


def _mul(k, p):
    r = None
    while k:
        if k & 1:
            r = _add(r, p)
        p = _add(p, p)
        k >>= 1
    return r


def _addr(pub):
    return keccak256(pub[0].to_bytes(32, "big") + pub[1].to_bytes(32, "big"))[-20:]


def address_from_key(priv_hex: str) -> str:
    d = int(priv_hex, 16)
    return "0x" + _addr(_mul(d, G)).hex()


def eip191_hash(message: str) -> int:
    prefix = f"\x19Ethereum Signed Message:\n{len(message)}".encode()
    return int.from_bytes(keccak256(prefix + message.encode()), "big")


def _rfc6979(d: int, z: int):
    """Deterministic nonce so a signature is reproducible from the same inputs."""
    x = d.to_bytes(32, "big")
    h1 = z.to_bytes(32, "big")
    v = b"\x01" * 32
    k = b"\x00" * 32
    k = hmac.new(k, v + b"\x00" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x + h1, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        cand = int.from_bytes(v, "big")
        if 1 <= cand < N:
            yield cand
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def sign(message: str, priv_hex: str):
    d = int(priv_hex, 16)
    z = eip191_hash(message)
    for k in _rfc6979(d, z):
        R = _mul(k, G)
        r = R[0] % N
        if r == 0:
            continue
        s = (pow(k, -1, N) * (z + r * d)) % N
        if s == 0:
            continue
        v = 27 + (R[1] & 1) + (2 if R[0] >= N else 0)
        return "0x" + (r.to_bytes(32, "big") + s.to_bytes(32, "big")).hex(), v
    raise RuntimeError("no nonce")


def recover(message: str, signature_hex: str, v: int) -> str:
    sig = signature_hex[2:] if signature_hex.startswith("0x") else signature_hex
    r = int(sig[:64], 16)
    s = int(sig[64:], 16)
    z = eip191_hash(message)
    x = r + (N if v >= 35 and (v - 35) >= 2 else 0)
    alpha = (pow(x, 3, P) + 7) % P
    beta = pow(alpha, (P + 1) // 4, P)
    y = beta if (beta & 1) == ((v - 27) & 1) else P - beta
    R = (x, y)
    rinv = pow(r, -1, N)
    Q = _add(_mul((-z * rinv) % N, G), _mul((s * rinv) % N, R))
    return "0x" + _addr(Q).hex()


def new_key() -> str:
    return "0x" + secrets.token_hex(32)
