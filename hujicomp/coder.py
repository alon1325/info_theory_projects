"""Binary arithmetic coder. One object serves both directions: code(bit, p) returns the bit."""


class Coder:
    """The interval [lo, hi] is split in proportion to P(1) = p; the bit selects a part.

    Equal leading bytes of lo and hi are final, so they are shifted out. The total
    length is within a few bytes of sum(-log2 P(bit)) / 8.
    """

    def __init__(self, src=None):
        self.decoding = src is not None
        self.src, self.pos, self.out = src, 4, bytearray()
        self.lo, self.hi = 0, 0xFFFFFFFF
        self.value = int.from_bytes(src[:4].ljust(4, b"\0"), "big") if self.decoding else 0

    def code(self, bit, p):
        lo, hi = self.lo, self.hi
        if p < 3e-5:
            p = 3e-5
        elif p > 0.99997:
            p = 0.99997
        mid = lo + int((hi - lo) * p)
        if self.decoding:
            bit = 1 if self.value <= mid else 0
        if bit:
            hi = mid
        else:
            lo = mid + 1
        while not (lo ^ hi) & 0xFF000000:
            if self.decoding:
                nxt = self.src[self.pos] if self.pos < len(self.src) else 0
                self.value = (self.value << 8) & 0xFFFFFFFF | nxt
                self.pos += 1
            else:
                self.out.append(hi >> 24)
            lo = (lo << 8) & 0xFFFFFFFF
            hi = (hi << 8) & 0xFFFFFFFF | 255
        self.lo, self.hi = lo, hi
        return bit

    def finish(self):
        return bytes(self.out) + closing_bytes(self.lo, self.hi)


def closing_bytes(lo, hi):
    """Shortest byte string that identifies a point inside [lo, hi]; the decoder pads with zeros."""
    for k in range(5):
        shift = 32 - 8 * k
        v = (lo + (1 << shift) - 1) >> shift
        if v << shift <= hi:
            return v.to_bytes(k, "big") if k else b""
