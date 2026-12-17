"""Shared lookup tables: logistic functions, bit-count states and the binary decision tree.

Logarithms and exponentials are evaluated only here and then rounded, so encoder and
decoder obtain identical numbers even with different math libraries.
"""
import math


def stretch(p):
    """ln(p / (1-p)), the domain in which predictions are mixed."""
    return round(math.log(p / (1.0 - p)), 4)


# SQUASH[int(x*170 + 2048)] = 1 / (1 + e^-x) for -12 < x < 12 (inverse of stretch)
SQUASH = [min(max(round(1 / (1 + math.exp((2047.5 - i) / 170)), 9), 3e-5), 1 - 3e-5) for i in range(4096)]
# STRETCH[int(p*4095)] = stretch(p)
STRETCH = [stretch((i + 0.5) / 4096) for i in range(4096)]


def _build_states():
    """Each context slot is one byte: the index of a pair (zeros seen, ones seen).

    Large counts are bounded, and seeing a bit shrinks a large opposite count, so
    recent data weighs more. Keeps 252 pairs, hence a state fits in a byte.
    """
    bound = {0: 44, 1: 40, 2: 24, 3: 14, 4: 9, 5: 7}
    pairs = [(0, 0)] + [(a, b) for a in range(45) for b in range(45)
                        if a + b and max(a, b) <= bound.get(min(a, b), -1)]
    index = {s: i for i, s in enumerate(pairs)}

    def see_one(zeros, ones):
        if zeros > 2:
            zeros = 2 if zeros < 4 else 3 if zeros < 6 else 4 if zeros < 10 else 5
        ones += 1
        while (zeros, ones) not in index:
            ones -= 1
        return zeros, ones

    nex1 = [index[see_one(a, b)] for a, b in pairs]
    nex0 = [index[see_one(b, a)[::-1]] for a, b in pairs]
    return pairs, nex0, nex1


PAIRS, NEX0, NEX1 = _build_states()
NSTATES = len(PAIRS)


def state_prior(k):
    """KT-style estimate of P(1) for every state: (ones + k) / (zeros + ones + 2k)."""
    return [(b + k) / (a + b + 2 * k) for a, b in PAIRS]


def refresh(values, hits, prior, strength):
    """Re-estimate what each state really means from how often a 1 followed it so far."""
    for s in range(NSTATES):
        z, o = hits[s], hits[s + NSTATES]
        if z or o:
            values[s] = stretch((o + prior[s] * strength) / (z + o + strength))


def make_tree(order, weight):
    """Binary decision tree over byte values: split the ordered alphabet at half the weight.

    Returns CHILD (CHILD[2*node+bit] = next node, or 256+byte at a leaf) and PATH[byte] = its bits.
    Frequent bytes get short paths; neighbours in `order` share most of their decisions.
    """
    cum = [0]
    for c in order:
        cum.append(cum[-1] + weight[c])
    child, path = [0] * 512, [()] * 256
    queue = [(0, 256, 0, ())]
    free = 1
    for a, b, node, bits in queue:          # the queue grows while we walk it
        mid = min(range(a + 1, b), key=lambda m: abs(2 * cum[m] - cum[a] - cum[b]))
        for bit, (lo, hi) in enumerate(((a, mid), (mid, b))):
            if hi - lo == 1:
                child[2 * node + bit] = 256 + order[lo]
                path[order[lo]] = bits + (bit,)
            else:
                child[2 * node + bit] = free
                queue.append((lo, hi, free, bits + (bit,)))
                free += 1
    return child, path


_GROUPS = (b"\n |[]{}=*:;#'\"<>/&.,!?()-_+%$@~^`\\0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
           b"aeiouyhwrlnmsztdckgqxvfbpj")


def text_tree(reference):
    """Tree for text: punctuation, digits, capitals, vowels and consonants are grouped."""
    order = list(_GROUPS) + [c for c in range(256) if c not in _GROUPS]
    return make_tree(order, [round((reference.count(c) + 0.3) ** 0.6, 6) for c in range(256)])


def flat_tree():
    """Tree equal to coding the 8 bits of a byte from the most significant down."""
    return make_tree(list(range(256)), [1] * 256)
