"""Benchmark the samples; decode runs in a fresh process. Usage: python tools/bench.py ["iteration label"]"""
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "RESULTS.md")
CHILD = ("import sys,time;sys.path.insert(0,sys.argv[1]);t=time.perf_counter()\n"
         "m=__import__(sys.argv[2]);f=getattr(m,sys.argv[2]);r=f(open(sys.argv[3],'rb').read())\n"
         "print(time.perf_counter()-t);open(sys.argv[4],'wb').write(r)")


def child(fn, a, b):
    return float(subprocess.run([sys.executable, "-c", CHILD, ROOT, fn, a, b], check=True, capture_output=True, text=True).stdout)


REFERENCE = 0.39        # seconds for reference() on the development laptop (Ryzen 9 6900HS) at full speed


def reference():
    """Time a fixed pure-Python loop, to compare runs when the laptop is throttled or busy."""
    t, s = time.perf_counter(), 0.0
    for i in range(10 ** 7):
        s += i * 0.5
    return time.perf_counter() - t


def main():
    L, T, N = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        y, z = os.path.join(tmp, "y"), os.path.join(tmp, "z")
        for k in range(1, 5):
            x = os.path.join(ROOT, f"Samp{k}.bin")
            before = reference()
            te, td = child("encode", x, y), child("decode", y, z)
            slow = (before + reference()) / 2 / REFERENCE
            assert open(z, "rb").read() == open(x, "rb").read(), f"Samp{k} is not lossless"
            L.append(os.path.getsize(y))
            T.append(te + td)
            N.append((te + td) / slow)
            print(f"Samp{k}: {L[-1]:6d} bytes  {L[-1]/657.28:5.1f}%  encode {te:.2f}s  decode {td:.2f}s"
                  f"  (machine {slow:.1f}x slower than reference: {N[-1]:.2f}s normalised)")
    print(f"Total: {sum(L)} bytes, {sum(L)/2629.12:.1f}% of original, slowest enc+dec {max(T):.2f}s, normalised {max(N):.2f}s")
    if len(sys.argv) < 2:
        return
    if not os.path.exists(RES):
        open(RES, "w", encoding="utf8").write(
            "# Results per iteration\n\nSizes in bytes; originals are 65728 each. Every row passed a fresh-process round trip.\n\n"
            "| # | Change | Samp1 | Samp2 | Samp3 | Samp4 | Total | Gain | Max enc+dec |\n|---|---|---|---|---|---|---|---|---|\n")
    rows = re.findall(r"^\| \d+ \|.*\| (\d+) \| [^|]*\| [^|]*\|$", open(RES, encoding="utf8").read(), re.M)
    gain = f"{100*(1-sum(L)/int(rows[-1])):.1f}%" if rows else "-"
    with open(RES, "a", encoding="utf8") as f:
        f.write(f"| {len(rows)} | {sys.argv[1]} | " + " | ".join(map(str, L)) + f" | {sum(L)} | {gain} | {max(N):.1f}s |\n")
    print("Gain over previous iteration:", gain)


main()
