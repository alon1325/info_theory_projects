"""File container: 1 mode byte, the length, then the payload of the chosen codec.

The mode byte also says whether a standard MATLAB header was replaced by its time stamp and
whether the remaining length is 2^16 (the usual case for our files, then it is not stored).
"""
from . import cm, image, jpeg_file, light, pulse
from .priors import MAT_SIZE, mat_header, parse_mat_header
from .varint import get_varint, put_varint

RAW, LIGHT, BINARY, TEXT, PULSE, IMAGE, JPEG = range(7)
HAS_MAT, IS_64K = 0x80, 0x40      # flags in the mode byte
LIGHT_FROM = 200_000            # inputs at least this long use the lighter model


def looks_like_text(data):
    """Text has almost no control bytes and many spaces or lower-case letters."""
    sample = data[256:] if len(data) > 1024 else data
    control = sum(sample.count(c) for c in range(32) if c not in (9, 10, 13))
    common = sum(sample.count(c) for c in b" etaoinsr")
    return control * 50 < len(sample) and common * 5 > len(sample)


def mat_header_size(data):
    """MATLAB 5 files start with 192 bytes of headers before the array of our samples."""
    return 192 if data.startswith(b"MATLAB 5.0 MAT-file") else 0


def encode_pulse(data, found):
    """Head (and an odd last byte) by context mixing, 16-bit values by the photon model."""
    off, gain, width = found
    n = (len(data) - off) // 2
    values = [data[i] | data[i + 1] << 8 for i in range(off, off + 2 * n, 2)]
    rest = data[:off] + data[off + 2 * n:]
    head = cm.run(rest, len(rest), False, False)
    return (put_varint(off) + put_varint(gain) + put_varint(width) + put_varint(len(head)) + head
            + pulse.run(values, n, gain, width))


def decode_pulse(enc, pos, size):
    off, pos = get_varint(enc, pos)
    gain, pos = get_varint(enc, pos)
    width, pos = get_varint(enc, pos)
    hlen, pos = get_varint(enc, pos)
    n = (size - off) // 2
    rest = cm.run(enc[pos:pos + hlen], size - 2 * n, True, False)
    values = pulse.run(None, n, gain, width, enc[pos + hlen:])
    return rest[:off] + b"".join(v.to_bytes(2, "little") for v in values) + rest[off:]


def detect_image(data):
    """Return (first pixel, row width, typical brightness) or None. Skips MATLAB and TIFF headers."""
    off = mat_header_size(data)
    if data[off:off + 4] == b"II*\0":
        off += 8
    pixels = data[off:]
    width = image.find_width(pixels)
    if not width:
        return None
    bright = len(pixels) - pixels.count(0)
    return off, width, min(254, max(2, sum(pixels) // max(1, bright)))


def encode_image(data, found):
    off, width, centre = found
    head = cm.run(data[:off], off, False, False)
    return (put_varint(off) + put_varint(width) + bytes([centre]) + put_varint(len(head)) + head
            + image.run(data[off:], len(data) - off, width, centre))


def decode_image(enc, pos, size):
    off, pos = get_varint(enc, pos)
    width, pos = get_varint(enc, pos)
    centre = enc[pos]
    hlen, pos = get_varint(enc, pos + 1)
    return (cm.run(enc[pos:pos + hlen], off, True, False)
            + image.run(None, size - off, width, centre, enc[pos + hlen:]))


def choose(data):
    """Pick the source model from the structure of the data; returns (mode, payload)."""
    n = len(data)
    if n >= LIGHT_FROM:
        return LIGHT, light.run(data, n, False)
    scans = jpeg_file.find_scans(data)
    if scans:
        return JPEG, jpeg_file.encode(data, scans, mat_header_size(data))
    if looks_like_text(data):
        return TEXT, cm.run(data, n, False, True)
    found = pulse.detect(data, mat_header_size(data))
    if found:
        return PULSE, encode_pulse(data, found)
    found = detect_image(data)
    if found:
        return IMAGE, encode_image(data, found)
    return BINARY, cm.run(data, n, False, False)


def compress(data):
    if not data:
        return b""
    flags, prefix, body = 0, b"", data
    seconds = parse_mat_header(data)
    if seconds is not None and len(data) > MAT_SIZE:
        flags, prefix, body = HAS_MAT, seconds.to_bytes(4, "big"), data[MAT_SIZE:]
    n = len(body)
    if n == 1 << 16:
        flags |= IS_64K
    else:
        prefix += put_varint(n)
    mode, payload = choose(body)
    out = bytes([mode | flags]) + prefix + payload
    return out if len(out) <= len(data) else bytes([RAW]) + data


def decompress(enc):
    if not enc:
        return b""
    mode, pos = enc[0] & 0x3F, 1
    if mode == RAW:
        return enc[1:]
    if enc[0] & HAS_MAT:
        seconds, pos = int.from_bytes(enc[1:5], "big"), 5
    n = 1 << 16
    if not enc[0] & IS_64K:
        n, pos = get_varint(enc, pos)
    if mode == LIGHT:
        body = light.run(enc[pos:], n, True)
    elif mode == PULSE:
        body = decode_pulse(enc, pos, n)
    elif mode == JPEG:
        body = jpeg_file.decode(enc, pos, n, mat_header_size)
    elif mode == IMAGE:
        body = decode_image(enc, pos, n)
    else:
        body = cm.run(enc[pos:], n, True, mode == TEXT)
    return mat_header(seconds, n) + body if enc[0] & HAS_MAT else body
