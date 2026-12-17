"""TIFF tile tables: remove the redundancy between tile sizes and tile offsets.

A tiled TIFF stores the byte size and the file offset of every tile. Offsets are normally the
running sum of the sizes, so only exceptions are stored. Sizes are predicted from neighbouring
tiles; the most common size (blank tiles) gets its own flag.
"""
from .coder import Coder
from .tables import SQUASH


def find_tables(head, start, size):
    """Locate (position of sizes, position of offsets, number of tiles, tiles per row) or None.

    Uses only bytes in front of both tables, so the decoder finds the same answer after
    the tables have been cut out. `size` is the length of the whole original file.
    """
    def num(pos, length):
        return int.from_bytes(head[pos:pos + length], "little")

    if head[start:start + 4] != b"II*\0":
        return None
    ifd = start + num(start + 4, 4)
    count = num(ifd, 2)
    if ifd + 2 + 12 * count > len(head):
        return None
    tags = {}
    for p in range(ifd + 2, ifd + 2 + 12 * count, 12):
        kind = num(p + 2, 2)
        tags[num(p, 2)] = (kind, num(p + 4, 4), num(p + 8, 2 if kind == 3 else 4))
    need = [tags.get(t) for t in (256, 322, 324, 325)]
    if None in need:
        return None
    width, tile, offsets, sizes = need
    n = sizes[1]
    if offsets[0] != 4 or sizes[0] != 4 or offsets[1] != n or not 16 <= n <= 65536 or not tile[2]:
        return None
    a, b = start + sizes[2], start + offsets[2]
    if min(a, b) < ifd + 2 + 12 * count or max(a, b) + 4 * n > size or abs(a - b) < 4 * n:
        return None
    return a, b, n, max(1, -(-width[2] // tile[2]))


def code_sizes(coder, values, n, columns):
    """Encode `values`, or decode n values when `values` is None."""
    code = coder.code
    decoding = coder.decoding

    def raw(v, bits):
        r = 0
        for j in range(bits - 1, -1, -1):
            r += r + code(v >> j & 1, 0.5)
        return r

    common = raw(0 if decoding else max(set(values), key=lambda a: (values.count(a), a)), 32)
    bits = raw(0 if decoding else max(values).bit_length(), 6)
    flags = {}
    scale = [3000.0, 3000.0]
    mean = 0.0
    out = []
    for i in range(n):
        near = [out[i - d] if i >= d else None for d in (1, columns, columns + 1, columns - 1 or 1)]
        ctx = tuple(a == common for a in near)
        seen = flags.setdefault(ctx, [0.4, 0.4])
        v = 0 if decoding else values[i]
        blank = code(v == common, seen[1] / (seen[0] + seen[1]))
        seen[blank] += 1
        if blank:
            out.append(common)
            continue
        total = weight = 0.0
        for a, w in zip(near, (1.0, 1.0, 0.6, 0.6)):
            if a is not None and a != common:
                total += w * a
                weight += w
        guess = total / weight if weight else mean
        edge = 1 if ctx[3] or ctx[1] else 0          # tiles at the border of the blank area vary more
        k = 170 / (scale[edge] * 0.6 + 0.5)
        lo, hi = 0, 1 << bits
        low, high = 0.0, 1.0
        while hi - lo > 1:                           # bisection under a logistic bell curve
            m = (lo + hi) >> 1
            x = (m - guess) * k + 2047.5
            j = int(x)
            if 0 < x < 4094:                         # interpolate: intervals may be narrower than a table step
                p = SQUASH[j] + (SQUASH[j + 1] - SQUASH[j]) * (x - j)
            else:
                p = SQUASH[0] / (1 - x) if x <= 0 else 1 - SQUASH[0] / (x - 4092)
            d = high - low
            if code(v >= m, (high - p) / d if d > 1e-9 else 0.5):
                lo, low = m, p
            else:
                hi, high = m, p
        out.append(lo)
        e = lo - guess
        scale[edge] += ((e if e > 0 else -e) - scale[edge]) * 0.05
        mean += (lo - mean) * (0.05 if mean else 1)
    return out


def pack(sizes, offsets, columns):
    """Compress both tables into one byte string."""
    coder = Coder()
    n = len(sizes)
    code_sizes(coder, sizes, n, columns)
    expect = None
    for i in range(n):                               # offset = previous offset + previous size, or explicit
        if expect is None or not coder.code(offsets[i] == expect, 0.998):
            for j in range(31, -1, -1):
                coder.code(offsets[i] >> j & 1, 0.5)
        expect = offsets[i] + sizes[i] & 0xFFFFFFFF
    return coder.finish()


def unpack(src, n, columns):
    coder = Coder(src)
    sizes = code_sizes(coder, None, n, columns)
    offsets = []
    expect = None
    for i in range(n):
        if expect is None or not coder.code(0, 0.998):
            expect = 0
            for j in range(32):
                expect += expect + coder.code(0, 0.5)
        offsets.append(expect)
        expect = expect + sizes[i] & 0xFFFFFFFF
    return sizes, offsets
