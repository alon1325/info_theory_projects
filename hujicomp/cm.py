"""Technique 1: context mixing.

Each byte is a walk down a binary decision tree. For every decision:
  1. nine contexts (orders 0-4 and 6, word, word pair, line start) each look up how often 0/1 followed;
     a match model adds the bit that followed the last occurrence of the recent 5 bytes;
  2. the predictions are added in the logistic domain with learned weights;
  3. an SSE stage corrects the result using what really happened at similar predictions;
  4. the arithmetic coder spends -log2 P(bit) bits; counts, weights and SSE then learn from the bit.
The decoder runs the same function, so it always holds the same model.
"""
from .coder import closing_bytes
from .priors import WARMUP
from .tables import (NEX0, NEX1, NSTATES, SQUASH, STRETCH, flat_tree, refresh, state_prior, stretch, text_tree)

BITS = 22
MASK = (1 << BITS) - 1
K = 0x9E3779B97F4A7C15


def run(src, n, decoding, text):
    """Encode `src` (n bytes), or decode n bytes from `src`. `text` selects the text prior."""
    warm = WARMUP if text else b""
    child, PATH = text_tree(WARMUP) if text else flat_tree()
    start, total = len(warm), len(warm) + n
    buf = bytearray(warm) if decoding else bytearray(warm) + src   # bytes known so far
    out = bytearray()
    lo, hi = 0, 0xFFFFFFFF
    code = int.from_bytes(src[:4].ljust(4, b"\0"), "big") if decoding else 0
    inp, ilen = 4, len(src)

    nex0, nex1, sq, st, NS = NEX0, NEX1, SQUASH, STRETCH, NSTATES
    T0 = bytearray(256)
    T1, T2, T3, T4, T5, T6, T7, T8 = [bytearray(1 << BITS) for _ in range(8)]
    prior = state_prior(0.4)
    X = [[stretch(p) for p in prior] for _ in range(9)]
    H = [[0] * (2 * NS) for _ in range(9)]
    X0, X1, X2, X3, X4, X5, X6, X7, X8 = X
    H0, H1, H2, H3, H4, H5, H6, H7, H8 = H
    nodehash = [(node + 1) * 0x9E3779B1 >> 7 & MASK for node in range(256)]
    WA = [[0.1] * 11 for _ in range(64 * 256)]       # weights chosen by match length / known orders, node
    WB = [[0.1] * 11 for _ in range(256)]            # weights chosen by the previous byte
    matchp = [0.5 + min(i, 28) / 60 for i in range(32)]
    matchsel = [(32 + (i if i < 16 else 16 + (i - 16) // 4)) * 256 for i in range(32)]
    sse = [sq[int((i - 16) * 85 + 2048)] if 0 < i < 32 else sq[0 if i == 0 else 4095] for i in range(33)] * 65536
    h1 = h2 = h3 = h4 = h5 = h6 = h7 = h8 = 0
    c1 = c2 = c3 = c4 = c5 = word = prev = line = col = 0
    last = {}
    mp = ml = 0
    rate = 0.02
    nextrefresh = 256

    for i in range(total):
        coding = i >= start
        known = not (decoding and coding)
        path = PATH[buf[i]] if known else ()
        if ml:
            mpath = PATH[buf[mp]]
            mq = ml if ml < 31 else 31
        s1base = c1 << 8
        wb = WB[c1]
        node = depth = 0
        while node < 256:
            nh = nodehash[node]
            i1 = h1 ^ nh; i2 = h2 ^ nh; i3 = h3 ^ nh; i4 = h4 ^ nh
            i5 = h5 ^ nh; i6 = h6 ^ nh; i7 = h7 ^ nh; i8 = h8 ^ nh
            s0 = T0[node]; s1 = T1[i1]; s2 = T2[i2]; s3 = T3[i3]; s4 = T4[i4]
            s5 = T5[i5]; s6 = T6[i6]; s7 = T7[i7]; s8 = T8[i8]
            x0 = X0[s0]; x1 = X1[s1]; x2 = X2[s2]; x3 = X3[s3]; x4 = X4[s4]
            x5 = X5[s5]; x6 = X6[s6]; x7 = X7[s7]; x8 = X8[s8]
            if ml:
                expect = mpath[depth]
                pm = matchp[mq]
                x9 = st[int(pm * 4095)]
                if not expect:
                    x9 = -x9
                wa = WA[matchsel[mq] + node]
            else:
                x9 = 0.0
                wa = WA[(3 if s5 else 2 if s4 else 1 if s3 else 0) << 8 | node]
            a0, a1, a2, a3, a4, a5, a6, a7, a8, a9, aa = wa
            b0, b1, b2, b3, b4, b5, b6, b7, b8, b9, ba = wb
            z = ((a0 + b0) * x0 + (a1 + b1) * x1 + (a2 + b2) * x2 + (a3 + b3) * x3 + (a4 + b4) * x4
                 + (a5 + b5) * x5 + (a6 + b6) * x6 + (a7 + b7) * x7 + (a8 + b8) * x8 + (a9 + b9) * x9
                 + (aa + ba) * 0.3)
            if z > 7.99:
                if z > 11.9:
                    z = 11.9
                y = 31.98
            elif z < -8.0:
                if z < -11.9:
                    z = -11.9
                y = 0.0
            else:
                y = (z + 8.0) * 2.0
            p = sq[int(z * 170 + 2048)]
            j = int(y)
            f = y - j
            j += (s1base | node) * 33
            pf = (p + sse[j] * (1.0 - f) + sse[j + 1] * f) * 0.5

            if coding:
                mid = lo + int((hi - lo) * pf)
                bit = path[depth] if known else 1 if code <= mid else 0
                if bit:
                    hi = mid
                else:
                    lo = mid + 1
                while not (lo ^ hi) & 0xFF000000:
                    if known:
                        out.append(hi >> 24)
                    else:
                        code = (code << 8) & 0xFFFFFFFF | (src[inp] if inp < ilen else 0)
                        inp += 1
                    lo = (lo << 8) & 0xFFFFFFFF
                    hi = (hi << 8) & 0xFFFFFFFF | 255
            else:
                bit = path[depth]

            if f > 0.5:
                j += 1
            e = (bit - p) * rate
            x0 *= e; x1 *= e; x2 *= e; x3 *= e; x4 *= e; x5 *= e; x6 *= e; x7 *= e; x8 *= e; x9 *= e
            e *= 0.3
            wa[:] = (a0 + x0, a1 + x1, a2 + x2, a3 + x3, a4 + x4, a5 + x5, a6 + x6, a7 + x7, a8 + x8, a9 + x9, aa + e)
            wb[:] = (b0 + x0, b1 + x1, b2 + x2, b3 + x3, b4 + x4, b5 + x5, b6 + x6, b7 + x7, b8 + x8, b9 + x9, ba + e)
            if ml:
                if expect == bit:
                    matchp[mq] = pm + (1.0 - pm) * 0.01
                else:
                    matchp[mq] = pm - pm * 0.01
                    ml = 0
            if bit:
                sse[j] += (1.0 - sse[j]) * 0.025
                T0[node] = nex1[s0]; T1[i1] = nex1[s1]; T2[i2] = nex1[s2]; T3[i3] = nex1[s3]; T4[i4] = nex1[s4]
                T5[i5] = nex1[s5]; T6[i6] = nex1[s6]; T7[i7] = nex1[s7]; T8[i8] = nex1[s8]
                H0[s0 + NS] += 1; H1[s1 + NS] += 1; H2[s2 + NS] += 1; H3[s3 + NS] += 1; H4[s4 + NS] += 1
                H5[s5 + NS] += 1; H6[s6 + NS] += 1; H7[s7 + NS] += 1; H8[s8 + NS] += 1
                node = child[node + node + 1]
            else:
                sse[j] -= sse[j] * 0.025
                T0[node] = nex0[s0]; T1[i1] = nex0[s1]; T2[i2] = nex0[s2]; T3[i3] = nex0[s3]; T4[i4] = nex0[s4]
                T5[i5] = nex0[s5]; T6[i6] = nex0[s6]; T7[i7] = nex0[s7]; T8[i8] = nex0[s8]
                H0[s0] += 1; H1[s1] += 1; H2[s2] += 1; H3[s3] += 1; H4[s4] += 1
                H5[s5] += 1; H6[s6] += 1; H7[s7] += 1; H8[s8] += 1
                node = child[node + node]
            depth += 1

        c = node - 256
        if not known:
            buf.append(c)
        if i == nextrefresh:
            nextrefresh += max(256, i >> 2)
            for values, hits in zip(X, H):
                refresh(values, hits, prior, 4)
        rate = 0.004 + (rate - 0.004) * 0.9995

        # contexts for the next byte
        c5 = c4; c4 = c3; c3 = c2; c2 = c1; c1 = c
        if 97 <= c | 32 <= 122 or c > 127:
            word = (word + (c | 32)) * 0x2F0B4C47 + 1 & 0xFFFFFFFF
        elif word:
            prev = word
            word = 0
        if c == 10:
            col = 0
            line = 0
        else:
            if not col:
                line = c
            col += 1
        h1 = (c1 + 1) * K >> 30 & MASK
        x = c1 | c2 << 8
        h2 = (x + 1) * K >> 30 & MASK
        x |= c3 << 16
        h3 = (x + 1) * K >> 30 & MASK
        x |= c4 << 24
        h4 = (x + 1) * K >> 30 & MASK
        x |= c5 << 32
        h5 = (x << 8 | (buf[i - 5] if i > 4 else 0)) * K >> 40 & MASK
        h6 = (word * 31 + prev * 7 + c1 + 1) * K >> 30 & MASK
        h7 = (word * 31 + c1 + 2) * K >> 30 & MASK
        h8 = ((col if col < 4 else 4) << 16 | line << 8 | c1) * K >> 30 & MASK
        # match model: continue the current match or look for a new one
        if ml:
            ml += 1
            mp += 1
        else:
            mp = last.get(x, 0)
            if mp:
                ml = 1
                while ml < 32 and ml < mp and buf[mp - 1 - ml] == buf[i - ml]:
                    ml += 1
        last[x] = i + 1

    if decoding:
        return bytes(buf[start:])
    return bytes(out) + closing_bytes(lo, hi)
