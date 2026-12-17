"""Technique 3a: photon-counting images (16-bit little-endian values).

Source model:  value = count * gain * (1 + noise),  count ~ Poisson(rate).
Rate and gain change slowly along a row and look alike in the rows above, so both are
predicted from the recent past and from the same columns of earlier rows.
Coding a value takes two steps:
  1. the count, as a chain of yes/no questions "is it 0?", "is it 1?", ... whose Poisson
     probabilities come from three rate estimates, combined by logistic mixing;
  2. the exact value inside the cell of that count, by bisection with the learned noise shape.
"""
import math

from .coder import Coder
from .tables import SQUASH, STRETCH

BINS, WIDTH = 80, 0.125          # noise histogram: 80 bins, each 1/8 standard deviation
MAX_VALUE = 1023
RLS = 7                          # inputs of the least-squares gain predictor
RLS_RANGE = range(RLS)


def _exp_table():
    return [round(math.exp(-i / 256), 12) for i in range(256 * 64)]


def detect(data, start):
    """Return (offset, gain*256, row width) if the data looks like photon counts, else None."""
    for off in (start, start + 1):
        n = (len(data) - off) // 2
        if n < 2000 or max(data[off + 1::2]) > MAX_VALUE >> 8:
            continue
        v = [data[i] | data[i + 1] << 8 for i in range(off, off + 2 * n, 2)]
        hist = [0] * (MAX_VALUE + 1)
        for a in v:
            hist[a] += 1
        hist[0] = 0
        used = [(a, h) for a, h in enumerate(hist) if h]
        total = sum(hist)
        if total * 4 < n or len(used) < 8:
            continue

        def comb(gain):               # 1.0 if every value is an exact multiple of gain
            w = 2 * math.pi / gain
            return math.hypot(sum(h * math.cos(a * w) for a, h in used),
                              sum(h * math.sin(a * w) for a, h in used)) / total

        score, gain = max((comb(12 * 1.02 ** i), 12 * 1.02 ** i) for i in range(140))
        if score < 0.6:
            continue
        for step in (1.005, 1.001):
            score, gain = max((comb(gain * step ** i), gain * step ** i) for i in range(-5, 6))
        gain256 = int(gain * 256 + 0.5)
        return off, gain256, _row_width(v, gain256 / 256)
    return None


def _row_width(v, gain):
    """Row width from the autocorrelation of block sums, refined on the exact-neighbour effect."""
    n = len(v)
    k = [int(a / gain + 0.5) for a in v]
    size = max(16, n // 1024)
    s = [sum(k[i:i + size]) for i in range(0, n - size, size)]
    mean = sum(s) / len(s)
    s = [a - mean for a in s]
    m = len(s)
    var = sum(a * a for a in s) / m
    if var <= 0:
        return 0
    cor = [sum(map(float.__mul__, s[l:], s)) / (m - l) / var for l in range(1, m * 2 // 3)]
    first = next((i for i, c in enumerate(cor) if c < 0.1), None)
    if first is None:
        return 0
    peak = max(cor[first:])
    if peak < 0.3:
        return 0
    # the smallest lag that is nearly as good as the best one (not a multiple of the width)
    lag = next(i for i in range(first, len(cor)) if cor[i] > 0.85 * peak)
    while lag + 1 < len(cor) and cor[lag + 1] > cor[lag]:
        lag += 1
    centre = (lag + 1) * size
    e = [(a - c * gain) / c if c and abs(a - c * gain) < 4 * c else 0.0 for a, c in zip(v, k)]
    reach = 2 * size
    lags = [l for l in range(centre - reach, centre + reach + 1) if 0 < l < n]
    r = [sum(map(float.__mul__, e[l:], e)) for l in lags]
    # direct neighbours in the previous row disturb the correlation at exactly the width
    dip = [abs(r[i] - (sum(r[max(0, i - 6):i + 7]) - r[i]) / (len(r[max(0, i - 6):i + 7]) - 1)) for i in range(len(r))]
    return lags[max(range(len(dip)), key=dip.__getitem__)]


def run(values, n, gain256, width, src=None):
    """Encode the list `values` (src is None) or decode n values from `src`."""
    coder = Coder(src)
    code = coder.code
    decoding = coder.decoding
    G = gain256 / 256
    expneg = _exp_table()
    sq, st = SQUASH, STRETCH
    v = [] if decoding else values
    kmax = int(MAX_VALUE / G + 0.5)
    cell = [math.ceil((k - 0.5) * G) if k else 0 for k in range(kmax + 2)]   # first value of each count

    sumk, sume, cnte = [0], [0.0], [0]     # prefix sums of counts, gain errors, usable gain errors
    err = []                               # gain error of every pixel: value / count - G
    near = far = 1.5                       # recent mean count, fast and slow
    drift = 0.0                            # recent mean gain error
    mix = [[0.5, 0.2, 0.3, 0.0] for _ in range(16)]

    def phi(z):
        return 0.5 * (1 + math.erf(z / 1.4142135623730951))
    noise = [200 * round(0.97 * (phi((b + 1 - BINS / 2) * WIDTH) - phi((b - BINS / 2) * WIDTH))
                         + 0.03 * (phi((b + 1 - BINS / 2) * WIDTH / 4) - phi((b - BINS / 2) * WIDTH / 4)), 12)
             for b in range(BINS)]
    cum, renew = None, 0
    var = [1.3] * (kmax + 2)               # noise variance per count
    weight = [1.0] + [0.0] * (RLS - 1)     # recursive least squares: weights and inverse covariance
    cov = [[0.002 if a == b else 0.0 for b in RLS_RANGE] for a in RLS_RANGE]
    zero = 0.99                            # P(value is exactly 0 | count 0)

    for i in range(n):
        # --- statistics of the same columns in the rows above
        s = w = we = 0
        se = 0.0
        c = i - width if width else -1
        while c >= 0:
            a = c - 20 if c > 20 else 0
            b = c + 21 if c + 21 < i else i
            s += sumk[b] - sumk[a]
            w += b - a
            se += sume[b] - sume[a]
            we += cnte[b] - cnte[a]
            c -= width
        # --- step 1: the count
        rates = [(s + near * 80) / (w + 80), far, (s + near * 8) / (w + 8) if w else near]
        ra, rb, rc = [r if r > 0.05 else 0.05 for r in rates]
        y = ra * 256; j = int(y); y = (y - j) / 256; pa = expneg[j] * (1 - y + y * y * 0.5) if j < 16384 else 1e-12
        y = rb * 256; j = int(y); y = (y - j) / 256; pb = expneg[j] * (1 - y + y * y * 0.5) if j < 16384 else 1e-12
        y = rc * 256; j = int(y); y = (y - j) / 256; pc = expneg[j] * (1 - y + y * y * 0.5) if j < 16384 else 1e-12
        ta = tb = tc = 1.0                 # P(count >= q) for each estimate
        if decoding:
            k = value = -1
        else:
            value = v[i]
            k = int(value / G + 0.5)
            while value < cell[k]:
                k -= 1
            while value >= cell[k + 1]:
                k += 1
        q = 0
        while q < kmax:
            h = pa / ta if ta > 1e-9 else 0.9
            xa = st[int(h * 4095) if h < 1 else 4095]
            h = pb / tb if tb > 1e-9 else 0.9
            xb = st[int(h * 4095) if h < 1 else 4095]
            h = pc / tc if tc > 1e-9 else 0.9
            xc = st[int(h * 4095) if h < 1 else 4095]
            m = mix[q if q < 16 else 15]
            ma, mb, mc, md = m
            z = ma * xa + mb * xb + mc * xc + md * 0.3
            z = 11.9 if z > 11.9 else -11.9 if z < -11.9 else z
            p = sq[int(z * 170 + 2048)]
            bit = code(k == q, p)
            e = (bit - p) * 0.001
            m[:] = (ma + e * xa, mb + e * xb, mc + e * xc, md + e * 0.3)
            if bit:
                break
            ta -= pa; tb -= pb; tc -= pc
            q += 1
            pa *= ra / q; pb *= rb / q; pc *= rc / q
        k = q
        # --- step 2: the value inside the cell of this count
        lo, hi = cell[k], cell[k + 1] - 1
        usable = False
        e = drift
        if k == 0:
            bit = code(value == 0, zero)
            zero += (bit - zero) * 0.01
            if bit:
                value = 0
            else:
                while lo < hi:
                    mid = (lo + hi) // 2
                    if code(value <= mid, 0.5):
                        hi = mid
                    else:
                        lo = mid + 1
                value = lo
        else:
            if i >= renew:
                total = sum(noise)
                cum = [0.0]
                for h in noise:
                    cum.append(cum[-1] + h / total)
                renew = i + 200
            base = (se + drift * 30) / (we + 30)
            f = [base, drift, se / (we + 3), 0.0, 0.0, 0.0, 0.0]
            if i:
                f[3] = err[i - 1] - base
            if width and i > width:
                f[4] = err[i - width] - base
                f[5] = err[i - width - 1] - base
                f[6] = err[i - width + 1] - base if width > 1 else 0.0
            centre = k * (G + sum([a * b for a, b in zip(weight, f)]))
            scale = 1 / (math.sqrt(var[k]) * k * WIDTH)
            zero_at = BINS / 2 - centre * scale

            def below(t):                  # P(noise puts the value below t), never exactly 0 or 1
                z = t * scale + zero_at
                if z <= 0:
                    return 1e-5 / (1 - z)
                if z >= BINS:
                    return 1 - 1e-5 / (1 + z - BINS)
                b = int(z)
                return 1e-5 + 0.99998 * (cum[b] + (cum[b + 1] - cum[b]) * (z - b))
            fl, fh = below(lo - 0.5), below(hi + 0.5)
            while lo < hi:
                mid = (lo + hi) // 2
                fm = below(mid + 0.5)
                d = fh - fl
                if code(value <= mid, (fm - fl) / d if d > 1e-12 else 0.5):
                    hi, fh = mid, fm
                else:
                    lo, fl = mid + 1, fm
            value = lo
            # learn the noise shape, its variance, the drift and the least-squares weights
            zl = (value - 0.5) * scale + zero_at
            zh = zl + scale
            for b in range(int(zl) if zl > 0 else 0, min(BINS - 1, int(zh)) + 1 if zh > 0 else 0):
                noise[b] += ((zh if zh < b + 1 else b + 1) - (zl if zl > b else b)) / scale
            u = (value - centre) / k
            e = value / k - G
            usable = -5 < e < 5
            if -4 < u < 4:
                g = [sum([a * b for a, b in zip(r, f)]) for r in cov]
                d = 1 + sum([a * b for a, b in zip(f, g)])
                for a in RLS_RANGE:
                    h = g[a] / d
                    weight[a] += h * u
                    cov[a] = [x - h * y for x, y in zip(cov[a], g)]
                var[k] += (u * u - var[k]) * 0.01
                if var[k] < 0.01:
                    var[k] = 0.01
                drift += (e - drift) / 20
        if decoding:
            v.append(value)
        err.append(e if usable else drift)
        sume.append(sume[-1] + (e if usable else 0.0))
        cnte.append(cnte[-1] + usable)
        sumk.append(sumk[-1] + k)
        near += (k - near) / 40
        far += (k - far) / 110
    return v if decoding else coder.finish()
