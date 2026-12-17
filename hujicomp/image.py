"""Technique 3b: noisy 8-bit grey images stored row by row.

For every pixel:
  1. predict its brightness from 18 neighbours with weights learned online (recursive least squares);
  2. code "is it zero?" separately, because sensors clip dark noise to exactly 0;
  3. code the value by bisection. At each step the probability is a logistic mix of
     - a logistic bell curve around the prediction, as wide as the recent errors near this pixel,
     - four count-based contexts (prediction; left and upper pixel together; each of them alone),
     followed by SSE, as in cm.py.
"""
from operator import mul

from .coder import Coder
from .tables import NEX0, NEX1, NSTATES, SQUASH, STRETCH, refresh, state_prior, stretch

# (rows up, columns left) of the neighbours used for prediction, nearest first
NEIGHBOURS = ((0, 1), (1, 0), (1, 1), (1, -1), (0, 2), (2, 0), (1, -2), (1, 2), (2, -1), (2, 1), (2, -2), (2, 2),
              (0, 3), (3, 0), (1, -3), (1, 3), (3, -1), (3, 1))
INPUTS = len(NEIGHBOURS) + 5                # plus a constant and four "neighbour is zero" flags
BITS = 22
MASK = (1 << BITS) - 1
K = 0x9E3779B97F4A7C15


def find_width(data):
    """Row width = lag (16..4096) at which the pixels correlate best; 0 if it is not an image."""
    n = len(data)
    if n < 8192:
        return 0
    top = min(4096, n // 4)
    part = 400
    starts = [top + (n - top - part) * j // 3 for j in range(4)]
    mean = sum(data) / n
    x = [a - mean for a in data]
    energy = sum(sum(map(mul, x[s:s + part], x[s:s + part])) for s in starts)
    if energy < part:
        return 0

    def cor(lag):
        return sum(sum(map(mul, x[s:s + part], x[s - lag:s - lag + part])) for s in starts) / energy

    side = cor(1)
    if side < 0.4:
        return 0
    c = [cor(lag) for lag in range(16, top)]
    best = max(c)
    lag = next(i for i, a in enumerate(c) if a > 0.9 * best)
    while lag + 1 < len(c) and c[lag + 1] > c[lag]:
        lag += 1
    ordered = sorted(c)
    return lag + 16 if best > 0.4 and best > ordered[len(c) // 2] + 0.15 else 0


def _bisection(centre):
    """Intervals for coding 1..255, split where a bell shape around `centre` has half its weight."""
    cum = [0.0, 0.0]
    for c in range(1, 256):
        cum.append(cum[-1] + 1 / (1 + ((c - centre) / 12) ** 2))
    split, child, todo = [], [], [(1, 256)]
    for a, b in todo:                        # the list grows while we walk it
        m = min(range(a + 1, b), key=lambda i: abs(2 * cum[i] - cum[a] - cum[b]))
        split.append(m)
        for lo, hi in ((a, m), (m, b)):
            if hi - lo == 1:
                child.append(1000 + lo)
            else:
                child.append(len(todo))
                todo.append((lo, hi))
    return split, child


def run(data, n, width, centre, src=None):
    """Encode the pixels `data` (src is None) or decode n pixels from `src`."""
    coder = Coder(src)
    code = coder.code
    decoding = coder.decoding
    sq, st, nex0, nex1, NS = SQUASH, STRETCH, NEX0, NEX1, NSTATES
    split, child = _bisection(centre)
    # `pix` holds pixels, `est` the same with zeros replaced by half their prediction; both padded in front
    pad = 3 * width + 4
    pix = [centre] * pad + ([0] * n if decoding else list(data))
    est = [float(centre)] * pad + [0.0] * n
    error = [4.0] * (pad + n)
    offs = [r * width + c for r, c in NEIGHBOURS]
    o1, o2, o3, o4, o5, o6, o7, o8, o9, o10, o11, o12, o13, o14, o15, o16, o17, o18 = offs

    weight = [0.0, 0.5, 0.5] + [0.0] * (INPUTS - 3)
    cov = [[0.001 if a == b else 0.0 for b in range(INPUTS)] for a in range(INPUTS)]
    level = [0] * 2048                      # quantised logarithm of the neighbouring errors
    step, edge_value = 0, 0.6
    for a in range(2048):
        while a / 8 + 0.5 > edge_value:
            step += 1
            edge_value *= 1.18
        level[a] = step if step < 40 else 39
    spread = [0.6 * 1.18 ** i * 0.6 + 0.5 for i in range(40)]

    prior = state_prior(0.4)
    X = [[stretch(p) for p in prior] for _ in range(4)]
    H = [[0] * (2 * NS) for _ in range(4)]
    X0, X1, X2, X3 = X
    H0, H1, H2, H3 = H
    T0, T1, T2, T3 = [bytearray(1 << BITS) for _ in range(4)]
    nodehash = [(i + 1) * 0x9E3779B1 >> 7 & MASK for i in range(256)]
    mix = [[1.0, 0.1, 0.1, 0.1, 0.1, 0.0] for _ in range(256)]
    sse = [sq[int((i - 16) * 85 + 2048)] if 0 < i < 32 else sq[0 if i == 0 else 4095] for i in range(33)] * 256
    zmix = [[0.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0] for _ in range(2)]
    zp1, zn1 = [0.13] * 2048, [0] * 2048
    zp2, zn2 = [0.13] * 1024, [0] * 1024
    nextrefresh = 2048

    for i in range(pad, pad + n):
        last = (i - pad) % width == width - 1
        # --- 1. prediction
        w = pix[i - o1]; nn = pix[i - o2]; nw = pix[i - o3]; ne = pix[i - o4]; ww = pix[i - o5]; n2 = pix[i - o6]
        fw = 0.0 if w else 8.0
        fn = 0.0 if nn else 8.0
        fnw = 0.0 if nw else 8.0
        fne = 0.0 if ne else 8.0
        f = [8.0, est[i - o1], est[i - o2], est[i - o3], est[i - o4], est[i - o5], est[i - o6], est[i - o7], est[i - o8],
             est[i - o9], est[i - o10], est[i - o11], est[i - o12], est[i - o13], est[i - o14], est[i - o15],
             est[i - o16], est[i - o17], est[i - o18], fw, fn, fnw, fne]
        raw = sum(map(mul, weight, f))
        mu = 1.0 if raw < 1.0 else 255.0 if raw > 255.0 else raw
        q = level[int(2 * (error[i - o1] + error[i - o2]) + error[i - o3] + error[i - o4] + error[i - o5] + error[i - o6])]
        imu = int(mu)
        # --- 2. is the pixel zero?
        v = pix[i]
        a = ((not w) | (not nn) << 1 | (not nw) << 2 | (not ne) << 3 | (not ww) << 4 | (not n2) << 5) << 5 | (
            imu // 3 if imu < 63 else 20)
        b = ((w >> 2 if w < 64 else 15) << 4 | (nn >> 2 if nn < 64 else 15)) << 2 | (not nw) + (not ne)
        pa, pb = zp1[a], zp2[b]
        g = (st[int(pa * 4095)], st[int(pb * 4095)], 0.3, (mu - 25) / 10, fw / 8, fn / 8, (fnw + fne) / 8,
             (not ww) + (not n2), (q - 15) / 10)
        m = zmix[last]
        z = sum(map(mul, m, g))
        z = 11.9 if z > 11.9 else -11.9 if z < -11.9 else z
        p = sq[int(z * 170 + 2048)]
        bit = code(v == 0, p)
        e = (bit - p) * 0.002
        m[:] = [x + e * y for x, y in zip(m, g)]
        zn1[a] += 1
        zn2[b] += 1
        e = 1 / (zn1[a] + 1.5)
        zp1[a] = pa + (bit - pa) * (e if e > 0.004 else 0.004)
        e = 1 / (zn2[b] + 1.5)
        zp2[b] = pb + (bit - pb) * (e if e > 0.004 else 0.004)
        if bit:
            pix[i] = 0
            est[i] = mu * 0.5
            error[i] = error[i - 1]
            continue
        # --- 3. the value 1..255
        scale = 170 / spread[q]
        base = 2048 - (mu + 0.5) * scale
        low, high = 0.0, 1.0                 # bell-curve probability below the interval / below its end
        if last:
            h0, h1, h2, h3 = 1 << 20, 2 << 20, 3 << 20, 1 << 21
        else:
            h0 = (imu + 1) * K >> 30 & MASK
            h1 = (w // 3 << 8 | nn // 3) * K + 77 >> 30 & MASK
            h2 = w << 8
            h3 = nn << 8
        node = 0
        while node < 1000:
            s = split[node]
            x = int(s * scale + base)
            mid = sq[x if 0 < x < 4095 else 0 if x <= 0 else 4095]
            d = high - low
            p = (high - mid) / d if d > 1e-9 else 0.5
            xp = st[int(p * 4095) if 0 < p < 1 else 0 if p <= 0 else 4095]
            h = nodehash[node]
            i0 = h0 ^ h; i1 = h1 ^ h; i2 = h2 | node; i3 = h3 | node
            s0 = T0[i0]; s1 = T1[i1]; s2 = T2[i2]; s3 = T3[i3]
            x0 = X0[s0]; x1 = X1[s1]; x2 = X2[s2]; x3 = X3[s3]
            m = mix[node]
            mp, m0, m1, m2, m3, mb = m
            z = mp * xp + m0 * x0 + m1 * x1 + m2 * x2 + m3 * x3 + mb * 0.3
            if z > 7.99:
                y = 31.98
                if z > 11.9:
                    z = 11.9
            elif z < -8.0:
                y = 0.0
                if z < -11.9:
                    z = -11.9
            else:
                y = (z + 8.0) * 2.0
            p = sq[int(z * 170 + 2048)]
            j = int(y)
            y -= j
            j += node * 33
            bit = code(v >= s, (p + sse[j] * (1.0 - y) + sse[j + 1] * y) * 0.5)
            if y > 0.5:
                j += 1
            e = (bit - p) * 0.003
            m[:] = (mp + e * xp, m0 + e * x0, m1 + e * x1, m2 + e * x2, m3 + e * x3, mb + e * 0.3)
            if bit:
                sse[j] += (1.0 - sse[j]) * 0.015
                T0[i0] = nex1[s0]; T1[i1] = nex1[s1]; T2[i2] = nex1[s2]; T3[i3] = nex1[s3]
                H0[s0 + NS] += 1; H1[s1 + NS] += 1; H2[s2 + NS] += 1; H3[s3 + NS] += 1
                low = mid
                node = child[node + node + 1]
            else:
                sse[j] -= sse[j] * 0.015
                T0[i0] = nex0[s0]; T1[i1] = nex0[s1]; T2[i2] = nex0[s2]; T3[i3] = nex0[s3]
                H0[s0] += 1; H1[s1] += 1; H2[s2] += 1; H3[s3] += 1
                high = mid
                node = child[node + node]
        v = node - 1000
        pix[i] = v
        # --- learn
        e = v - mu
        a = e if e > 0 else -e
        error[i] = a if a < 250 else 250.0
        if last:
            est[i] = mu
            continue
        est[i] = float(v)
        spread[q] += (a * 0.6 - spread[q]) * 0.01
        if spread[q] < 0.2:
            spread[q] = 0.2
        if i % 6 == 0:                       # recursive least squares, every 6th pixel for speed
            g = [sum(map(mul, r, f)) for r in cov]
            d = 1 / (0.998 + sum(map(mul, f, g)))
            e = (v - raw) * d
            weight = [x + e * y for x, y in zip(weight, g)]
            for a, r in enumerate(cov):
                h = g[a] * d
                cov[a] = [(x - h * y) * 1.002004 for x, y in zip(r, g)]
        if i > nextrefresh:
            nextrefresh = i + 4096
            for values, hits in zip(X, H):
                refresh(values, hits, prior, 4)
    return bytes(pix[pad:]) if decoding else coder.finish()
