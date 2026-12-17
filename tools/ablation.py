"""What does each idea contribute? Switch one off at a time and measure the size (run from any folder)."""
import os
import sys
import types
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULES = ("varint", "coder", "priors", "tables", "cm", "light", "pulse", "image", "jpeg_bits", "jpeg", "tiff",
           "jpeg_file", "container")

# (sample, idea switched off, [(module, code, replacement)])
CASES = [
    (1, None, []),
    (1, "text warm-up", [("cm", 'warm = WARMUP if text else b""', 'warm = b""')]),
    (1, "grouped decision tree (plain 8 bits instead)", [("cm", "text_tree(WARMUP) if text else flat_tree()", "flat_tree()")]),
    (1, "match model", [("cm", "mp = last.get(x, 0)", "mp = 0")]),
    (1, "word contexts", [("cm", "h5 = (word * 31 + older * 13 + c1 + 1)", "h5 = 1"), ("cm", "h6 = (word * 31 + c1 + 2)", "h6 = 1")]),
    (1, "SSE", [("cm", "pf = (p + sse[j] * (1.0 - f) + sse[j + 1] * f) * 0.5", "pf = p")]),
    (1, "learning the mixing weights", [("cm", "e = (bit - p) * rate", "e = 0.0")]),
    (2, None, []),
    (2, "photon model (general model instead)", [("container", "attempts += [(PULSE, try_pulse), (IMAGE, try_image)]", "pass")]),
    (2, "rows above (rate and gain from the recent past only)", [("container", "off, gain, width = found\n    n =", "off, gain, width = found[0], found[1], 0\n    n =")]),
    (2, "gain tracking", [("pulse", "centre = k * (G + sum([a * b for a, b in zip(weight, f)]))", "centre = k * G")]),
    (2, "least-squares neighbour weights", [("pulse", "weight[a] += h * u", "pass")]),
    (3, None, []),
    (3, "JPEG recompression (general model instead)", [("container", "return jpeg_file.encode(data, scans, mat_header_size(data)) if scans else None", "return None")]),
    (3, "TIFF table model", [("jpeg_file", "    if table:\n        a, b, count, columns = table\n        spans", "    if False:\n        a, b, count, columns = table\n        spans")]),
    (3, "border prediction (sign, size, DC)", [("jpeg", "                pc = cls(pred)\n", "                pred = pl = pa = 0.0\n                pc = cls(pred)\n"),
                                              ("jpeg", "pl, pa = sl[0] / ROOT_HALF / q[0], sa[0] / ROOT_HALF / q[0]", "pl, pa = float(L[0]), float(A[0])")]),
    (3, "neighbour block magnitudes", [("jpeg", "nc = cls(near_mag)", "nc = 0")]),
    (4, None, []),
    (4, "image model (general model instead)", [("container", "attempts += [(PULSE, try_pulse), (IMAGE, try_image)]", "pass")]),
    (4, "learning the prediction weights", [("image", "if i % 6 == 0:", "if False:")]),
    (4, "zero replaced by estimate", [("image", "est[i] = mu * 0.5", "est[i] = 0.0")]),
    (4, "count-based contexts", [("image", "e = (bit - p) * 0.004\n", "e = (bit - p) * 0.004\n            x0 = x1 = x2 = 0.0\n"),
                                 ("image", "x0 = X0[s0]; x1 = X1[s1]; x2 = X2[s2]", "x0 = x1 = x2 = 0.0")]),
    (4, "bell curve around the prediction", [("image", "xp = st[", "xp = 0.0 * st[")]),
]


def size(case):
    sample, _, patches = case
    package = types.ModuleType("variant")
    package.__path__ = []
    sys.modules["variant"] = package
    for name in MODULES:
        source = open(os.path.join(ROOT, "hujicomp", name + ".py"), encoding="utf8").read()
        for module, old, new in patches:
            if module == name:
                assert old in source, f"{name}: {old!r} not found, update tools/ablation.py"
                source = source.replace(old, new)
        module = types.ModuleType("variant." + name)
        module.__package__ = "variant"
        sys.modules["variant." + name] = module
        setattr(package, name, module)
        exec(compile(source, name, "exec"), module.__dict__)
    data = open(os.path.join(ROOT, f"Samp{sample}.bin"), "rb").read()
    container = sys.modules["variant.container"]
    enc = container.compress(data)
    assert container.decompress(enc) == data and not container.failures, (case[1], container.failures)
    return len(enc)


if __name__ == "__main__":
    print("| Sample | Switched off | Bytes | Cost |\n|---|---|---|---|")
    with ProcessPoolExecutor(6) as pool:
        for (sample, idea, _), n in zip(CASES, pool.map(size, CASES)):
            if idea is None:
                full = n
            print(f"| {sample} | {idea or '**nothing (full model)**'} | {n} | {'' if idea is None else f'+{n - full}' if n >= full else n - full} |", flush=True)
