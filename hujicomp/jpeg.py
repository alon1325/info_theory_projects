"""Technique 2: JPEG recompression.

The Huffman layer of a JPEG is undone (jpeg_bits.py) and the quantised DCT coefficients are
coded with a much better model. For every 8x8 block:
  1. the number of nonzero AC coefficients, predicted from the blocks to the left and above;
  2. the AC coefficients in zigzag order until all nonzeros are placed: zero or not, size, sign;
  3. the DC coefficient, predicted from the neighbouring blocks.
Brightness is continuous across block borders. Equating both sides of a border gives an estimate
of every coefficient, including its sign, from the finished blocks to the left and above.
Each binary decision mixes the statistics of three contexts and is then arithmetic coded.
"""
from .coder import closing_bytes
from .jpeg_bits import ZIGZAG
from .tables import SQUASH, STRETCH

ROOT_HALF = 0.7071067811865476
# magnitude classes used inside contexts, for |x| in steps of 1/8
_CLASS = [0 if a < 0.3 else 1 if a < 0.7 else 2 if a < 1.2 else 3 if a < 2 else 4 if a < 3.2 else 5 if a < 5
          else 6 if a < 8 else 7 if a < 13 else 8 if a < 22 else 9 for a in [i / 16 for i in range(400)]]


def _cls(x):
    i = int((x if x >= 0 else -x) * 16)
    return _CLASS[i] if i < 400 else 9


def _signed(x):
    return 10 + _cls(x) if x > 0 else _cls(x)


def quant_tables(data, frame_ids):
    """Quantisation tables (natural order) from the last DQT segments in `data`; flat if absent."""
    tables = {}
    pos = data.find(b"\xff\xdb")
    while pos >= 0:
        length = int.from_bytes(data[pos + 2:pos + 4], "big")
        body = data[pos + 4:pos + 2 + length]
        while len(body) >= 65 and body[0] < 4 and 0 not in body[1:65]:
            t = [0] * 64
            for k in range(64):
                t[ZIGZAG[k]] = body[1 + k]
            tables[body[0]] = t
            body = body[65:]
        pos = data.find(b"\xff\xdb", pos + 2)
    return [tables.get(i, [16] * 64) for i in frame_ids]


class Model:
    """Coefficient coder. Statistics carry over from one JPEG tile to the next."""

    def __init__(self, src=None):
        self.decoding = src is not None
        self.bit, self.finish = self._make_coder(src)

    def _make_coder(self, src):
        """bit(b, sel, c0, c1, c2): code decision b given three contexts; `sel` picks the mixing weights."""
        decoding = self.decoding
        S0, S1, S2 = {}, {}, {}                      # context -> [probability of 1, observations]
        weights = [[0.33, 0.33, 0.33, 0.0] for _ in range(1000)]
        sq, st = SQUASH, STRETCH
        trust = [n / (n + 1.5) if n < 30 else 1.0 for n in range(256)]   # few observations -> weak vote
        speed = [1 / (n + 1.6) for n in range(256)]                      # running average, then slow drift
        out = bytearray()
        lo, hi, inp = 0, 0xFFFFFFFF, 4
        value = int.from_bytes(src[:4].ljust(4, b"\0"), "big") if decoding else 0
        size = len(src) if decoding else 0

        def bit(b, sel, c0, c1, c2):
            nonlocal lo, hi, value, inp
            a0 = S0.get(c0)
            if a0 is None:
                a0 = S0[c0] = [0.5, 0]
            a1 = S1.get(c1)
            if a1 is None:
                a1 = S1[c1] = [0.5, 0]
            a2 = S2.get(c2)
            if a2 is None:
                a2 = S2[c2] = [0.5, 0]
            p0, n0 = a0
            p1, n1 = a1
            p2, n2 = a2
            x0 = st[int(p0 * 4095)] * trust[n0]
            x1 = st[int(p1 * 4095)] * trust[n1]
            x2 = st[int(p2 * 4095)] * trust[n2]
            w = weights[sel]
            w0, w1, w2, wb = w
            z = w0 * x0 + w1 * x1 + w2 * x2 + wb * 0.3
            if z > 11.9:
                z = 11.9
            elif z < -11.9:
                z = -11.9
            p = sq[int(z * 170 + 2048)]
            mid = lo + int((hi - lo) * p)
            if decoding:
                b = 1 if value <= mid else 0
            if b:
                hi = mid
            else:
                lo = mid + 1
            while not (lo ^ hi) & 0xFF000000:
                if decoding:
                    value = (value << 8) & 0xFFFFFFFF | (src[inp] if inp < size else 0)
                    inp += 1
                else:
                    out.append(hi >> 24)
                lo = (lo << 8) & 0xFFFFFFFF
                hi = (hi << 8) & 0xFFFFFFFF | 255
            e = (b - p) * 0.004
            w[:] = (w0 + e * x0, w1 + e * x1, w2 + e * x2, wb + e * 0.3)
            a0[0] = p0 + (b - p0) * speed[n0]
            a1[0] = p1 + (b - p1) * speed[n1]
            a2[0] = p2 + (b - p2) * speed[n2]
            if n0 < 200:
                a0[1] = n0 + 1
            if n1 < 200:
                a1[1] = n1 + 1
            if n2 < 200:
                a2[1] = n2 + 1
            return b

        def finish():
            return bytes(out) + closing_bytes(lo, hi)
        return bit, finish

    def number(self, v, sel, c0, c1, c2):
        """Positive integer: bit length in unary, then the bits; the first two are modelled."""
        bit = self.bit
        n = v.bit_length() - 1 if v else 0
        j = 0
        while j < 24 and bit(n > j, sel + min(j, 15), (c0, j), (c1, j), (c2, j)):
            j += 1
        n = j
        r = 1
        for j in range(n - 1, -1, -1):
            if j >= n - 2:
                b = bit(v >> j & 1, sel + 16 + min(n, 15) * 2 + (j == n - 1), (c0, r, n), (c1, r, n), (c2, r, n))
            else:
                b = bit(v >> j & 1, sel + 48, -1, -1, -1)
            r = r + r + b
        return r

    def run(self, blocks, count, frame, quant):
        """Encode `blocks` (or decode `count` of them, returned) for one scan."""
        bit, number, decoding = self.bit, self.number, self.decoding
        cls, signed = _cls, _signed
        zz = ZIGZAG
        per_mcu = len(frame.layout)
        ncomp = len(frame.sampling)
        # finished blocks: position -> (coefficients, nonzero count, right border sums, lower border sums)
        planes = [{} for _ in range(ncomp)]
        last_dc = [0] * ncomp
        usual = [0] * ncomp
        result = []
        empty = [0] * 64
        signs = [ROOT_HALF, -1, 1, -1, 1, -1, 1, -1]
        # scale of each coefficient when its border equation is solved
        near = [[1 / (1 + 4 * u) for u in range(8)], [1.0 if u else ROOT_HALF for u in range(8)]]
        share, norm = near
        for index in range(count):
            c, dx, dy = frame.layout[index % per_mcu]
            mcu = index // per_mcu
            h, v = frame.sampling[c]
            x = mcu % frame.columns * h + dx
            y = mcu // frame.columns * v + dy
            plane = planes[c]
            left, above = plane.get((x - 1, y)), plane.get((x, y - 1))
            diag = plane.get((x - 1, y - 1), (empty,))[0]
            q = quant[c]
            kind = 1 if c else 0
            src = None if decoding else blocks[index]
            # border sums not yet explained by this block's own coefficients
            if left:
                L, nl, sl, _ = left
                sl = sl[:]
            else:
                L, nl, sl = empty, above[1] if above else usual[c], [0.0] * 8
            if above:
                A, na, _, sa = above
                sa = sa[:]
            else:
                A, na, sa = empty, nl, [0.0] * 8
            # --- 1. number of nonzero AC coefficients
            nz = 0 if decoding else 63 - src[1:].count(0)
            if c == 2 and (x, y) in planes[1]:
                other = planes[1][x, y][1]
            else:
                other = nl
            node = 1
            c0, c1, c3 = (nl + na + 1 >> 1) * 4 + c, (nl // 3 * 32 + na // 3) * 4 + c, (other // 2 * 64 + (nl + na) // 6) * 4 + c
            for j in (5, 4, 3, 2, 1, 0):
                node += node + bit(nz >> j & 1, node + 64 * kind, c0 << 6 | node, c1 << 6 | node, c3 << 6 | node)
            nz = node - 64
            usual[c] = (usual[c] * 3 + nz + 2) // 4
            # --- 2. AC coefficients
            B = [0] * 64
            chroma = planes[1][x, y][0] if c == 2 and (x, y) in planes[1] else None
            remaining = nz
            k = 1
            while remaining and k < 64:
                n = zz[k]
                u, w = n & 7, n >> 3
                qn = q[n]
                if left:
                    pl = sl[w] / norm[u] / qn
                    if above:
                        pa = sa[u] / norm[w] / qn
                        a, b = share[u], share[w]
                        pred = (pl * a + pa * b) / (a + b)
                        near_mag = (13 * (abs(L[n]) + abs(A[n])) + 6 * abs(diag[n])) / 32
                    else:
                        pa = 0.0
                        pred = pl
                        near_mag = abs(L[n])
                elif above:
                    pl = 0.0
                    pred = pa = sa[u] / norm[w] / qn
                    near_mag = abs(A[n])
                else:
                    pl = pa = pred = near_mag = 0.0
                a = 0
                if u:
                    a = 2 * abs(B[n - 1])
                    if w:
                        a += abs(B[n - 9])
                if w:
                    a += 2 * abs(B[n - 8])
                inner = cls(a * 0.5)
                nc = cls(near_mag)
                pc = cls(pred)
                rq = remaining if remaining <= 20 else 20 + (remaining - 20) // 6
                places = 64 - k
                density = (16 * remaining + places) // (2 * places)
                if places > remaining:
                    nonzero = bit(src[k] != 0 if src else 0, 128 + (k + 64 * kind),
                                  (k * 64 + rq) * 4 + c << 7,
                                  ((k * 10 + nc) * 10 + inner) * 4 + c << 7,
                                  ((k * 10 + pc) * 8 + density) * 4 + c << 7)
                    if not nonzero:
                        k += 1
                        continue
                remaining -= 1
                value = src[k] if src else 0
                mag = value if value > 0 else -value
                # size: is it more than 1, 2, 3, 4? then the rest as a number
                c0 = ((k * 10 + nc) * 10 + inner) * 2 + kind << 7
                c1 = ((nc * 10 + pc) * 10 + inner) * 2 + kind << 7
                c2 = (k * 32 + rq) * 4 + c << 7
                sel = 256 + kind + (24 if k < 6 else 48 if k < 15 else 0)
                i = 1
                while i < 5 and bit(mag > i, sel + i + i, c0 | i, c1 | i, c2 | i):
                    i += 1
                if i == 5:
                    a = int(abs(pred) / 3)
                    i = 4 + number(mag - 4, 340, k * 2 + kind, a if a < 30 else 30, nc * 10 + inner)
                mag = i
                # sign: mostly decided by the border prediction
                pc = signed(pred)
                a = chroma[n] if chroma else 0
                i = bit(value < 0, 400 + (mag if mag < 4 else 4) + (0 if u and w else 8) + 16 * kind,
                        (pc * 64 + k) * 2 + kind << 7 | 9,
                        (signed(pl) * 20 + signed(pa)) * 64 + k << 7 | 9,
                        -3 - ((((a > 0) - (a < 0) + 1) * 20 + pc) * 64 + k) if chroma else
                        (pc * 12 + (mag if mag < 11 else 11)) * 4 + (0 if u and w else 2) + kind << 7 | 9)
                value = -mag if i else mag
                B[n] = value
                value *= qn
                sl[w] -= value * norm[u]
                sa[u] -= value * norm[w]
                k += 1
            # --- 3. DC
            pl, pa = sl[0] / ROOT_HALF / q[0], sa[0] / ROOT_HALF / q[0]
            if left and above:
                pred = (pl + pa) / 2
                gap = cls(pl - pa)
                plane_guess = L[0] + A[0] - diag[0]
            else:
                pred = pl if left else pa if above else 0.0
                gap = 6
                plane_guess = pred
            guess = int(pred + 4096.5) - 4096
            tilt = cls((plane_guess - guess) / 2)
            nq = nz if nz < 31 else 31
            e = 0 if decoding else last_dc[c] + src[0] - guess
            mag = e if e > 0 else -e
            mag = number(mag + 1, 460 + 50 * kind, 1000 + (gap * 10 + tilt) * 4 + c, 1000 + nq * 4 + c,
                         1000 + gap * 32 + nq) - 1
            if mag:
                a = (plane_guess > guess) * 2 + (pl > pa)
                if bit(e < 0, 570 + kind, -5000 - a * 10 - tilt, -7000 - (a * 10 + tilt) * 10 - gap, -8000 - a):
                    mag = -mag
            B[0] = dc = guess + mag
            # border sums for the blocks to the right and below
            f = [a * b for a, b in zip(B, q)]
            right = [sum([a * b for a, b in zip(f[r:r + 8], signs)]) for r in (0, 8, 16, 24, 32, 40, 48, 56)]
            lower = [sum([a * b for a, b in zip(f[r::8], signs)]) for r in (0, 1, 2, 3, 4, 5, 6, 7)]
            plane[x, y] = (B, nz, right, lower)
            if decoding:
                b = [B[n] for n in zz]
                b[0] = dc - last_dc[c]
                result.append(b)
            last_dc[c] = dc
        return result
