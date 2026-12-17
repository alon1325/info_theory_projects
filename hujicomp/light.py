"""Lighter context mixing (orders 1-3) used for inputs far above 66 KB, to bound time and memory."""
from .coder import closing_bytes
from .tables import NEX0, NEX1, SQUASH, STRETCH, flat_tree, state_prior, stretch

BITS = 22
MASK = (1 << BITS) - 1
K = 0x9E3779B97F4A7C15


def run(src, n, decoding):
    child, PATH = flat_tree()
    out = bytearray()
    lo, hi = 0, 0xFFFFFFFF
    code = int.from_bytes(src[:4].ljust(4, b"\0"), "big") if decoding else 0
    inp, ilen = 4, len(src)
    nex0, nex1, sq, st = NEX0, NEX1, SQUASH, STRETCH
    P1 = [0.5] * 65536
    T2, T3 = bytearray(1 << BITS), bytearray(1 << BITS)
    X = [stretch(p) for p in state_prior(0.4)]
    weights = [[0.3, 0.3, 0.4] for _ in range(256)]
    nodehash = [(node + 1) * 0x9E3779B1 >> 7 & MASK for node in range(256)]
    h2 = h3 = c1 = c2 = c3 = 0
    for i in range(n):
        path = () if decoding else PATH[src[i]]
        node = depth = 0
        base = c1 << 8
        while node < 256:
            nh = nodehash[node]
            i1 = base | node; i2 = h2 ^ nh; i3 = h3 ^ nh
            p1 = P1[i1]; s2 = T2[i2]; s3 = T3[i3]
            x1 = st[int(p1 * 4095)]; x2 = X[s2]; x3 = X[s3]
            w = weights[node]
            w1, w2, w3 = w
            z = w1 * x1 + w2 * x2 + w3 * x3
            z = 11.9 if z > 11.9 else -11.9 if z < -11.9 else z
            p = sq[int(z * 170 + 2048)]
            mid = lo + int((hi - lo) * p)
            bit = (1 if code <= mid else 0) if decoding else path[depth]
            e = (bit - p) * 0.004
            w[:] = (w1 + e * x1, w2 + e * x2, w3 + e * x3)
            if bit:
                hi = mid
                P1[i1] = p1 + (1.0 - p1) * 0.03
                T2[i2] = nex1[s2]; T3[i3] = nex1[s3]
            else:
                lo = mid + 1
                P1[i1] = p1 - p1 * 0.03
                T2[i2] = nex0[s2]; T3[i3] = nex0[s3]
            while not (lo ^ hi) & 0xFF000000:
                if decoding:
                    code = (code << 8) & 0xFFFFFFFF | (src[inp] if inp < ilen else 0)
                    inp += 1
                else:
                    out.append(hi >> 24)
                lo = (lo << 8) & 0xFFFFFFFF
                hi = (hi << 8) & 0xFFFFFFFF | 255
            node = child[node + node + bit]
            depth += 1
        c3 = c2; c2 = c1; c1 = node - 256
        if decoding:
            out.append(c1)
        x = c1 | c2 << 8
        h2 = (x + 1) * K >> 30 & MASK
        h3 = ((x | c3 << 16) + 1) * K >> 30 & MASK
    return bytes(out) if decoding else bytes(out) + closing_bytes(lo, hi)
