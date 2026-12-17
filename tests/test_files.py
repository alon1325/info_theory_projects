"""Lossless check on real files, using the submitted ZIP itself and a fresh process for every decode.

Usage: python tests/test_files.py PATH [PATH ...]     (files or folders; one or two files per type and folder)
"""
import os
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODES = ("raw copy", "light general", "general", "text", "photon", "image", "jpeg")
CHILD = ("import sys; sys.path.insert(0, sys.argv[1]); m = __import__(sys.argv[2])\n"
         "open(sys.argv[4], 'wb').write(getattr(m, sys.argv[2])(open(sys.argv[3], 'rb').read()))\n"
         "c = sys.modules['hujicomp.container']; print(c.failures or '')")


def collect(paths, per_type=2):
    for path in paths:
        if os.path.isfile(path):
            yield path
            continue
        seen = {}
        for folder, _, names in os.walk(path):
            for name in sorted(names):
                kind = os.path.splitext(name)[1].lower()
                if seen.get(kind, 0) < per_type:
                    seen[kind] = seen.get(kind, 0) + 1
                    yield os.path.join(folder, name)


def check(job):
    number, path, limit, code, tmp = job
    x, y, z = [os.path.join(tmp, f"{number}.{e}") for e in "xyz"]
    with open(path, "rb") as f:
        data = f.read(limit)
    with open(x, "wb") as f:
        f.write(data)
    note = ""
    for name, a, b in (("encode", x, y), ("decode", y, z)):
        r = subprocess.run([sys.executable, "-B", "-c", CHILD, code, name, a, b], capture_output=True, text=True, cwd=tmp)
        if r.returncode:
            return path, len(data), 0, "-", "CRASH in " + name + ": " + r.stderr.strip().splitlines()[-1]
        note += r.stdout.strip()
    enc = open(y, "rb").read()
    ok = open(z, "rb").read() == data and len(enc) <= len(data) + 1
    mode = MODES[enc[0] & 0x3F] if enc else "empty"
    return path, len(data), len(enc), mode, ("ok" if ok else "NOT LOSSLESS") + (" hidden error " + note if note else "")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        code = os.path.join(tmp, "code")
        with zipfile.ZipFile(os.path.join(ROOT, "submission", "project.zip")) as z:
            z.extractall(code)
        jobs = []
        for i, path in enumerate(collect(sys.argv[1:])):
            size = os.path.getsize(path)
            limit = 65728 if i % 3 and size > 200000 else 1 << 20
            jobs.append((i, path, limit, code, tmp))
        bad, modes = 0, {}
        with ThreadPoolExecutor(6) as pool:
            for path, n, m, mode, verdict in pool.map(check, jobs):
                modes[mode] = modes.get(mode, 0) + 1
                bad += verdict != "ok"
                print(f"{verdict:4} {mode:14} {n:8d} -> {m:8d}  {os.path.basename(path)}", flush=True)
    print(f"{len(jobs)} real files, {bad} problems; models used: {modes}")
    sys.exit(bool(bad))


main()
