"""Lossless tests. Usage: python tests/test_roundtrip.py [--full]   (--full adds 2^20-byte inputs)"""
import os
import random
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from decode import decode
from encode import encode

BANNED = r"^\s*(?:import|from)\s+(zlib|gzip|bz2|lzma|zipfile|tarfile|zstandard|brotli|numpy|compression)\b"


def cases(full):
    rnd = random.Random(1)
    S = [open(os.path.join(ROOT, f"Samp{k}.bin"), "rb").read() for k in range(1, 5)]
    yield "empty", b""
    for b in (0, 65, 255):
        yield f"one byte {b}", bytes([b])
    for n in (2, 3, 4, 5, 7, 8, 9, 100, 191, 192, 193, 200, 4096):
        yield f"zeros {n}", bytes(n)
        yield f"random {n}", rnd.randbytes(n)
    yield "ff", b"\xff" * 3000
    yield "ramp", bytes(range(256)) * 12
    yield "utf8", "שלום עולם, entropy! ".encode() * 60
    for k, s in enumerate(S, 1):
        yield f"Samp{k}", s
        for n in (1, 127, 128, 192, 193, 200, 201, 1000, 5001):
            yield f"Samp{k} first {n}", s[:n]
        yield f"Samp{k} no header", s[192:9000]
        yield f"Samp{k} odd shift", s[1001:7002]
        for t in range(6):                       # damaged files must survive too
            b = bytearray(s[: rnd.choice((600, 9000, 14000, 20000))])
            for _ in range(rnd.choice((1, 5, 60))):
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            yield f"Samp{k} damaged {t}", bytes(b)
        b = bytearray(s)                          # damage deep inside the payload
        for _ in range(4):
            b[rnd.randrange(12000, len(b))] = rnd.randrange(256)
        yield f"Samp{k} deep damage", bytes(b)
    # photon-count codec: synthetic sources, odd sizes, out-of-range values
    le = lambda vals: b"".join(min(65535, max(0, int(a))).to_bytes(2, "little") for a in vals)
    for gain in (12.5, 48, 200):
        k = [rnd.choice((0, 0, 1, 1, 2, 3)) for _ in range(6000)]
        yield f"counts gain {gain}", le(a * gain + rnd.gauss(0, a) for a in k)
        yield f"counts gain {gain} odd", b"x" + le(a * gain for a in k) + b"y"
    yield "counts periodic", le((i % 100 // 25) * 50 for i in range(6000))
    yield "counts constant rows", le((i % 8) * 100 for i in range(6000))
    yield "counts small noise at 0", le(rnd.choice((0, 1, 2, 48, 96, 144, 1023)) for _ in range(6000))
    yield "Samp2 one big value", S[1][:30001] + b"\x00\x50" + S[1][30003:50000]
    # MATLAB header template: near misses, other dates and lengths
    from hujicomp.priors import mat_header, parse_mat_header
    assert all(parse_mat_header(s) is not None for s in S)
    for sec in (0, 59, 86400 * 59, 2 ** 31, 2 ** 32 - 1):
        yield f"MAT header {sec}", mat_header(sec, 300) + rnd.randbytes(300)
    for a, b in ((b"Dec 11", b"Dec 41"), (b"Sun", b"Mon"), (b"2022", b"1990"), (b"2022", b"9999"), (b"18:", b"1x:"),
                 (b"Dec 11", "Déc 1".encode()), (b"Dec 11", b"Dec 01")):
        yield f"MAT header {a} -> {b}", S[0][:700].replace(a, b, 1)
    yield "MAT header only", S[0][:192]
    yield "MAT header 65536 random", mat_header(5, 65536) + rnd.randbytes(65536)
    yield "65536 random", rnd.randbytes(65536)
    # image codec: other widths, extreme values, cut rows
    import math
    for w in (17, 100, 777):
        img = [128 + 90 * math.sin(i % w * 6.3 / w) + 25 * math.sin(i // w / 5) for i in range(20011)]
        yield f"image width {w}", bytes(min(255, max(0, int(a + rnd.gauss(0, 4)))) for a in img)
        yield f"image width {w} clipped", bytes(min(255, max(0, int(a * 3 - 250))) for a in img)
    for size in (40, 128, 300):                    # periodic records that are not an image
        record = rnd.randbytes(size)
        yield f"records of {size}", b"".join(record[:-2] + i.to_bytes(2, "little") for i in range(12000 // size + 70))
    ramp = [min(255, max(0, int(120 + 80 * math.sin(i % 400 / 60) + 30 * math.sin(i // 400 / 9) + rnd.gauss(0, 6))))
            for i in range(40000)]
    yield "undeclared image", bytes(ramp)
    yield "declared image", b"II*\0" + (8 + 40000).to_bytes(4, "little") + bytes(ramp)
    yield "Samp4 cut mid-row", S[3][:33333]
    yield "Samp4 without TIFF header", S[3][200:40000]
    # JPEG codec: cuts at many places, flipped bits in headers, tables and scans, several images
    J = S[2]
    for n in (10060, 10241, 10300, 11000, 20001, 33333, 61173, 61174, 61175, 61365, 61400):
        yield f"JPEG cut at {n}", J[:n]
    for lo, hi in ((192, 440), (440, 9688), (9742, 9900), (10050, 10241), (10241, 12000), (61170, 61365)):
        for t in range(5):
            b = bytearray(J[:14000] if hi < 14000 else J)
            b[rnd.randrange(lo, hi)] ^= 1 << rnd.randrange(8)
            yield f"JPEG bit flip in {lo}..{hi} #{t}", bytes(b)
    yield "bare JPEG tile", J[10050:30000]
    yield "two tiles swapped", J[61176:65728] + J[10050:20000] + J[61176:63000]
    u4 = lambda v: v.to_bytes(4, "little")
    tile = J[10050:13000] + b"\xff\xd9"
    for first in (True, False):                   # TIFF directory before / after the image data
        sizes = [len(tile)] * 4 + [0] * 16
        base = 8 if not first else 8 + 2 + 48 + 4 + 160
        ifd = 8 if first else 8 + 4 * len(tile)
        tab = ifd + 2 + 48 + 4
        offs = [base + i * len(tile) for i in range(4)] + [0] * 16
        ent = lambda t, c, v: t.to_bytes(2, "little") + b"\4\0" + u4(c) + u4(v)
        d = b"\4\0" + ent(256, 1, 2560) + ent(322, 1, 512) + ent(324, 20, tab) + ent(325, 20, tab + 80) + u4(0)
        d += b"".join(map(u4, offs + sizes))
        yield f"TIFF directory first={first}", b"II*\0" + u4(ifd) + (d + tile * 4 if first else tile * 4 + d)
    yield "fake markers", b"\xff\xd8\xff\xc0" * 500 + J[10050:10250] * 3
    yield "mixed", S[0][:4000] + S[2][192:30000] + S[3][:9000] + S[1][:9001]
    if full:
        M = 1 << 20
        yield "1MiB random", rnd.randbytes(M)
        yield "1MiB zeros", bytes(M)
        for k, s in enumerate(S, 1):
            yield f"1MiB of Samp{k}", (s * 17)[:M]


def fallback_tests():
    """Break every special model on purpose: the result must stay lossless and use another model."""
    from hujicomp import container as c
    S = {c.JPEG: 3, c.PULSE: 2, c.IMAGE: 4}
    targets = {c.JPEG: (c.jpeg_file, "encode"), c.PULSE: (c.pulse, "run"), c.IMAGE: (c.image, "run")}

    def boom(*a, **k):
        raise ZeroDivisionError("injected")

    bad = 0
    for mode, (module, name) in targets.items():
        x = open(os.path.join(ROOT, f"Samp{S[mode]}.bin"), "rb").read()
        real = getattr(module, name)
        for kind, fake in (("error", boom), ("huge output", lambda *a, **k: bytes(70000))):
            c.failures.clear()
            setattr(module, name, fake)
            try:
                y = encode(x)
            finally:
                setattr(module, name, real)
            used = y[0] & 0x3F
            ok = used not in (mode, c.RAW) and decode(y) == x and bool(c.failures) == (kind == "error")
            print("ok  " if ok else "FAIL", f"fallback: mode {mode} {kind} -> mode {used}, {len(y)} bytes", flush=True)
            bad += not ok
    real, c.cm.run = c.cm.run, boom                  # even the general model fails -> raw copy
    try:
        y = encode(b"some text " * 50)
    finally:
        c.cm.run = real
    bad += not (y[0] == c.RAW and decode(y) == b"some text " * 50)
    c.failures.clear()
    return bad


def main():
    for d, _, fs in os.walk(os.path.join(ROOT, "hujicomp")):
        for f in fs:
            if f.endswith(".py"):
                assert not re.search(BANNED, open(os.path.join(d, f), encoding="utf8").read(), re.M), f"banned import in {f}"
    from hujicomp import container
    full, bad, n = "--full" in sys.argv, fallback_tests(), 0
    for name, x in cases(full):
        t = time.perf_counter()
        y = encode(x)
        t1 = time.perf_counter()
        ok = decode(y) == x and len(y) <= len(x) + 1
        t2 = time.perf_counter()
        n += 1
        bad += not ok
        if not ok or len(x) >= 1 << 20:
            print("ok  " if ok else "FAIL", name, len(x), "->", len(y), f"enc {t1-t:.1f}s dec {t2-t1:.1f}s", flush=True)
    print(f"{n} round-trip cases, {bad} problems, hidden model errors: {container.failures or 'none'}")
    bad += len(container.failures)                   # a special model must not fail silently on these inputs
    sys.exit(bool(bad))


main()
