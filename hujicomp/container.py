"""File container: 1 mode byte, a length varint, then the payload of the chosen codec."""
from . import cm, image, jpeg_file, light, pulse
from .varint import get_varint, put_varint

RAW, LIGHT, BINARY, TEXT, PULSE, IMAGE, JPEG = range(7)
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
    n = len(data)
    if not n:
        return b""
    mode, payload = choose(data)
    body = bytes([mode]) + put_varint(n) + payload
    return body if len(body) <= n else bytes([RAW]) + data


def decompress(enc):
    if not enc:
        return b""
    mode = enc[0]
    if mode == RAW:
        return enc[1:]
    n, pos = get_varint(enc, 1)
    if mode == LIGHT:
        return light.run(enc[pos:], n, True)
    if mode == PULSE:
        return decode_pulse(enc, pos, n)
    if mode == JPEG:
        return jpeg_file.decode(enc, pos, n, mat_header_size)
    if mode == IMAGE:
        return decode_image(enc, pos, n)
    return cm.run(enc[pos:], n, True, mode == TEXT)
