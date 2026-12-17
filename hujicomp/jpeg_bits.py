"""Baseline JPEG entropy layer: Huffman bits -> quantised DCT coefficients and back, exactly."""

ZIGZAG = (0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21,
          28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60,
          61, 54, 47, 55, 62, 63)


class Frame:
    """What the headers say: component layout, Huffman tables and where the scan data starts."""

    def __init__(self):
        self.layout = []             # block order inside one MCU: (component, column, row)
        self.sampling = []           # per component (horizontal, vertical) blocks per MCU
        self.quant_ids = []          # per component
        self.tables = []             # per component (dc lengths/symbols, ac lengths/symbols)
        self.columns = self.rows = 0  # MCUs per row / column
        self.scan = 0


def parse_headers(data, pos, tables=None):
    """Parse a JPEG at data[pos:] up to its scan. Returns a Frame, or None if unsupported."""
    huff = {}
    frame = Frame()
    size = components = None
    n = len(data)
    if data[pos:pos + 2] != b"\xff\xd8":
        return None
    pos += 2
    while pos + 4 <= n and data[pos] == 0xFF:
        marker, length = data[pos + 1], data[pos + 2] << 8 | data[pos + 3]
        body = data[pos + 4:pos + 2 + length]
        pos += 2 + length
        if length < 2 or pos > n:
            return None
        if marker == 0xC4:
            while len(body) >= 17:
                counts, total = body[1:17], sum(body[1:17])
                symbols = body[17:17 + total]
                if len(symbols) < total or len(set(symbols)) < total:
                    return None
                huff[body[0]] = (counts, symbols)
                body = body[17 + total:]
        elif marker == 0xC0:
            if len(body) < 6 or body[0] != 8 or len(body) != 6 + 3 * body[5]:
                return None
            size = (body[1] << 8 | body[2], body[3] << 8 | body[4])
            components = {body[i]: (body[i + 1], body[i + 2]) for i in range(6, len(body), 3)}
        elif marker == 0xDA:
            if not components or not body or len(body) != 4 + 2 * body[0] or body[0] != len(components):
                return None
            for i in range(body[0]):
                ident, sel = body[1 + 2 * i], body[2 + 2 * i]
                if ident not in components or sel >> 4 not in huff or 16 | sel & 15 not in huff:
                    return None
                h, v = components[ident][0] >> 4, components[ident][0] & 15
                if not (1 <= h <= 2 and 1 <= v <= 2):
                    return None
                if body[0] == 1:
                    h = v = 1
                frame.sampling.append((h, v))
                frame.quant_ids.append(components[ident][1])
                frame.tables.append((huff[sel >> 4], huff[16 | sel & 15]))
                frame.layout += [(i, x, y) for y in range(v) for x in range(h)]
            mh, mv = max(h for h, _ in frame.sampling), max(v for _, v in frame.sampling)
            frame.columns = (size[1] + 8 * mh - 1) // (8 * mh)
            frame.rows = (size[0] + 8 * mv - 1) // (8 * mv)
            frame.scan = pos
            return frame if frame.columns and frame.rows and len(set(components)) == body[0] else None
        elif marker == 0xDD or 0xC0 < marker < 0xD0 or marker in (0xD8, 0xD9):
            return None              # restart intervals, progressive and other modes are not supported
    return None


def _decoder(table):
    """16-bit lookup: code prefix -> symbol << 5 | code length (0 if invalid)."""
    counts, symbols = table
    look, code, k = [], 0, 0
    for length in range(1, 17):
        for _ in range(counts[length - 1]):
            look += [symbols[k] << 5 | length] * (1 << 16 - length)
            k += 1
    return (look + [0] * 65536)[:65536]


def _encoder(table):
    """symbol -> (code, length)"""
    counts, symbols = table
    enc, code, k = {}, 0, 0
    for length in range(1, 17):
        for _ in range(counts[length - 1]):
            enc[symbols[k]] = (code, length)
            code += 1
            k += 1
        code <<= 1
    return enc


def read_scan(data, pos, frame):
    """Decode whole MCUs. Returns (blocks, end position, leftover bits as a '0'/'1' string).

    blocks[j] is a 64-entry list in zigzag order whose entry 0 is the DC *difference*.
    The leftover holds the final padding, or the start of an MCU cut off by the end of the file.
    """
    end = pos
    n = len(data)
    while True:                                    # the scan ends at the first real marker
        end = data.find(b"\xff", end)
        if end < 0 or end + 1 >= n:
            end = n
            break
        if data[end + 1] != 0:
            break
        end += 2
    if data[end - 1:end] == b"\xff":               # a cut inside a stuffed pair
        end -= 1
    raw = data[pos:end].replace(b"\xff\x00", b"\xff")
    total = len(raw) * 8
    raw += b"\0" * 8
    look = [(_decoder(a), _decoder(b)) for a, b in frame.tables]
    plan = [look[c] for c, _, _ in frame.layout]
    blocks = []
    p = done = 0
    word = int.from_bytes
    for _ in range(frame.columns * frame.rows):
        mcu = []
        for dc, ac in plan:
            if p >= total:
                break
            b = [0] * 64
            w = word(raw[p >> 3:(p >> 3) + 6], "big") << (p & 7) & 0xFFFFFFFFFFFF
            e = dc[w >> 32]
            size = e >> 5
            if not e or size > 11:
                return None
            length = e & 31
            if size:
                x = w >> 48 - length - size & (1 << size) - 1
                b[0] = x if x >> size - 1 else x - (1 << size) + 1
            p += length + size
            k = 1
            zrl = False
            while k < 64:
                w = word(raw[p >> 3:(p >> 3) + 6], "big") << (p & 7) & 0xFFFFFFFFFFFF
                e = ac[w >> 32]
                if not e:
                    if p + 16 > total:
                        p = total + 1
                        break
                    return None
                length, s = e & 31, e >> 5
                size = s & 15
                if size:
                    k += s >> 4
                    if k > 63 or size > 10:
                        if p + 26 > total:
                            p = total + 1
                            break
                        return None
                    x = w >> 48 - length - size & (1 << size) - 1
                    b[k] = x if x >> size - 1 else x - (1 << size) + 1
                    k += 1
                    zrl = False
                elif s == 0xF0:
                    k += 16
                    zrl = True
                elif s == 0:
                    if zrl:
                        return None                # not the canonical way to write this block
                    p += length
                    break
                else:
                    return None
                p += length + size
            else:
                if k > 64 or zrl:
                    return None
            mcu.append(b)
        if p > total or len(mcu) < len(plan):
            break
        blocks += mcu
        done = p
    tail = bin(1 << total - done | int.from_bytes(raw[done >> 3:total >> 3], "big") & (1 << total - done) - 1)[3:]
    return blocks, end, tail


def write_scan(blocks, frame, tail):
    """Inverse of read_scan: rebuild the stuffed scan bytes."""
    enc = [(_encoder(a), _encoder(b)) for a, b in frame.tables]
    plan = [enc[c] for c, _, _ in frame.layout]
    out = []
    m = len(plan)
    acc = nbits = 0
    for j, b in enumerate(blocks):
        dc, ac = plan[j % m]
        v = b[0]
        size = (v if v >= 0 else -v).bit_length()
        code, length = dc[size]
        acc = (acc << length | code) << size | (v if v >= 0 else v + (1 << size) - 1)
        nbits += length + size
        run = 0
        for v in b[1:]:
            if not v:
                run += 1
                continue
            while run > 15:
                code, length = ac[0xF0]
                acc = acc << length | code
                nbits += length
                run -= 16
            size = (v if v >= 0 else -v).bit_length()
            code, length = ac[run << 4 | size]
            acc = (acc << length | code) << size | (v if v >= 0 else v + (1 << size) - 1)
            nbits += length + size
            run = 0
        if run:
            code, length = ac[0]
            acc = acc << length | code
            nbits += length
        if nbits >= 512:
            keep = nbits & 7
            out.append((acc >> keep).to_bytes(nbits >> 3, "big"))
            acc &= (1 << keep) - 1
            nbits = keep
    for ch in tail:
        acc = acc << 1 | (ch == "1")
        nbits += 1
    if nbits & 7:
        raise ValueError("scan does not end on a byte boundary")
    out.append(acc.to_bytes(nbits >> 3, "big"))
    return b"".join(out).replace(b"\xff", b"\xff\x00")
