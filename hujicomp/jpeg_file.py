"""Files that contain JPEG scans (a plain JPEG, or a TIFF with JPEG tiles).

The file is split into three parts, each coded by its own model:
  - scan data            -> DCT coefficient model (jpeg.py)
  - TIFF tile tables     -> tile size model (tiff.py)
  - all remaining bytes  -> general context mixing (cm.py)
"""
from . import cm, jpeg, jpeg_bits, tiff
from .varint import get_varint, put_varint

SOI = b"\xff\xd8\xff"


def find_scans(data):
    """JPEG scans that rebuild bit for bit: list of (image start, scan start, scan end, frame, blocks, leftover)."""
    scans = []
    pos = data.find(SOI)
    while pos >= 0:
        frame = jpeg_bits.parse_headers(data, pos)
        step = pos + 3
        if frame:
            found = jpeg_bits.read_scan(data, frame.scan, frame)
            if found and len(found[0]) >= 16:
                blocks, end, tail = found
                if jpeg_bits.write_scan(blocks, frame, tail) == data[frame.scan:end]:
                    scans.append((pos, frame.scan, end, frame, blocks, tail))
                    step = end
        pos = data.find(SOI, step)
    return scans


def _without(data, cuts):
    """`data` with the sorted, disjoint ranges `cuts` removed."""
    parts, pos = [], 0
    for lo, hi in cuts:
        parts.append(data[pos:lo])
        pos = hi
    return b"".join(parts) + data[pos:]


def encode(data, scans, start):
    """`start` is where the file proper begins (after a MATLAB header)."""
    n = len(data)
    cuts = [(a, b) for _, a, b, *_ in scans]
    rest, packed = _without(data, cuts), b""
    table = tiff.find_tables(data, start, n)
    if table:
        a, b, count, columns = table
        spans = [(a, a + 4 * count), (b, b + 4 * count)]
        if all(hi <= s[0] or soi >= s[1] for s in spans for soi, _, hi, *_ in scans):
            shorter = _without(data, sorted(cuts + spans))
            # the decoder looks for the tables in `shorter`; it must get the same answer there
            if tiff.find_tables(shorter, start, n) == table:
                words = [[int.from_bytes(data[p:p + 4], "little") for p in range(lo, hi, 4)] for lo, hi in spans]
                rest, packed = shorter, tiff.pack(words[0], words[1], columns)

    out = bytearray(put_varint(len(scans)))
    model = jpeg.Model()
    known, pos = b"", 0                              # bytes outside scans seen so far (they hold the tables)
    for soi, lo, hi, frame, blocks, tail in scans:
        mcus = len(blocks) // len(frame.layout)
        out += put_varint(soi - pos) + put_varint(0 if mcus == frame.columns * frame.rows else mcus)
        out += put_varint(len(tail)) + (int(tail, 2) if tail else 0).to_bytes((len(tail) + 7) // 8, "big")
        known += data[pos:lo]
        model.run(blocks, len(blocks), frame, jpeg.quant_tables(known, frame.quant_ids))
        pos = hi
    head = cm.run(rest, len(rest), False, False)
    out += put_varint(len(packed)) + packed + put_varint(len(rest)) + put_varint(len(head)) + head
    return bytes(out) + model.finish()


def decode(enc, pos, size, header_size):
    count, pos = get_varint(enc, pos)
    info = []
    for _ in range(count):
        gap, pos = get_varint(enc, pos)
        mcus, pos = get_varint(enc, pos)
        bits, pos = get_varint(enc, pos)
        end = pos + (bits + 7) // 8
        info.append((gap, mcus, bin(1 << bits | int.from_bytes(enc[pos:end], "big"))[3:]))
        pos = end
    plen, pos = get_varint(enc, pos)
    packed = enc[pos:pos + plen]
    rlen, pos = get_varint(enc, pos + plen)
    hlen, pos = get_varint(enc, pos)
    rest = cm.run(enc[pos:pos + hlen], rlen, True, False)
    model = jpeg.Model(enc[pos + hlen:])

    inserts = []                                     # (position in the original file, bytes)
    if packed:
        a, b, tiles, columns = tiff.find_tables(rest, header_size(rest), size)
        sizes, offsets = tiff.unpack(packed, tiles, columns)
        inserts = sorted([(a, b"".join(v.to_bytes(4, "little") for v in sizes)),
                          (b, b"".join(v.to_bytes(4, "little") for v in offsets))])
    out, used = bytearray(), 0

    def copy_until(target):
        """Extend `out` to length `target` from the remaining bytes, putting the tables in their places."""
        nonlocal used
        while len(out) < target:
            if inserts and inserts[0][0] == len(out):
                out.extend(inserts.pop(0)[1])
                continue
            stop = min(target, inserts[0][0]) if inserts else target
            take = stop - len(out)
            out.extend(rest[used:used + take])
            used += take

    known, scan_end = b"", 0
    for gap, mcus, tail in info:
        soi = scan_end + gap
        copy_until(soi)
        frame = jpeg_bits.parse_headers(rest, used)
        copy_until(soi + frame.scan - used)
        known += bytes(out[scan_end:])
        blocks = (mcus or frame.columns * frame.rows) * len(frame.layout)
        out += jpeg_bits.write_scan(model.run(None, blocks, frame, jpeg.quant_tables(known, frame.quant_ids)), frame, tail)
        scan_end = len(out)
    copy_until(size)
    return bytes(out)
