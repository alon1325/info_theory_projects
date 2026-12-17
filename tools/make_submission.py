"""Build submission/project.zip and the same files unpacked in submission/project.

The ZIP is checked in a clean folder with fresh Python processes. members.txt is added if it exists;
it is kept out of git because it holds personal details.

zipfile is used only to package the submission; it is not part of the submitted code.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = ("import sys; sys.path.insert(0, sys.argv[1]); m = __import__(sys.argv[2]);"
       "open(sys.argv[4], 'wb').write(getattr(m, sys.argv[2])(open(sys.argv[3], 'rb').read()))")


def measure(folder, tmp):
    """Encode and decode every sample with the code in `folder`; returns the four lengths."""
    lengths = []
    for k in range(1, 5):
        x, y, z = os.path.join(ROOT, f"Samp{k}.bin"), os.path.join(tmp, "y"), os.path.join(tmp, "z")
        for name, a, b in (("encode", x, y), ("decode", y, z)):
            subprocess.run([sys.executable, "-B", "-c", RUN, folder, name, a, b], check=True, cwd=tmp)
        if open(x, "rb").read() != open(z, "rb").read():
            raise SystemExit(f"Samp{k} is not lossless, nothing was built")
        lengths.append(os.path.getsize(y))
    return ",".join(map(str, lengths))


with tempfile.TemporaryDirectory() as tmp:
    lengths = measure(ROOT, tmp)
    with open(os.path.join(ROOT, "lengths.txt"), "w", newline="") as f:
        f.write(lengths)
    folder = os.path.join(ROOT, "submission")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, "project.zip")
    extra = [f for f in ("members.txt",) if os.path.exists(os.path.join(ROOT, f))]
    package = sorted(f for f in os.listdir(os.path.join(ROOT, "hujicomp")) if f.endswith(".py"))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["encode.py", "decode.py", "lengths.txt"] + extra + ["hujicomp/" + f for f in package]:
            z.write(os.path.join(ROOT, name), name)
    clean = os.path.join(tmp, "unpacked")
    with zipfile.ZipFile(target) as z:
        z.extractall(clean)
        print("\n".join(z.namelist()))
    assert measure(clean, tmp) == lengths == open(os.path.join(clean, "lengths.txt")).read()
    shown = os.path.join(folder, "project")
    if os.path.isdir(shown):
        shutil.rmtree(shown)
    with zipfile.ZipFile(target) as z:
        z.extractall(shown)
print("submission/project.zip verified in a clean folder; lengths:", lengths)
