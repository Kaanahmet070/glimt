"""Makes the download: dist/Glimt-<version>-windows-x64.zip, with its own Python inside.

  python tools/build.py && python tools/package.py
"""
import hashlib
import io
import os
import shutil
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import ROOT, version  # noqa: E402

PYTHON = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
PYTHON_SHA256 = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
FILES = ["Glimt.exe", "Glimt.exe.config", "glimt.py", "VERSION", "config.example.json", "LICENSE", "THIRD-PARTY.md", "README.md",
         "README.tr.md", "app/Microsoft.Web.WebView2.Core.dll", "app/Microsoft.Web.WebView2.WinForms.dll", "app/WebView2Loader.dll",
         "app/WebView2-LICENSE.txt", "engine/desk_led.exe", "docs/ADD-A-LIGHT.md"]
FOLDERS = {"engine": ".py", "ui": "", "examples": ".py"}


def main():
    name = f"Glimt-{version()}-windows-x64"
    out = os.path.join(ROOT, "dist", "Glimt")
    shutil.rmtree(os.path.join(ROOT, "dist"), ignore_errors=True)
    todo = list(FILES)
    for folder, ext in FOLDERS.items():
        for at, _, names in os.walk(os.path.join(ROOT, folder)):
            if "__pycache__" not in at:
                todo += [os.path.relpath(os.path.join(at, n), ROOT) for n in names if n.endswith(ext)]
    for f in todo:
        os.makedirs(os.path.dirname(os.path.join(out, f)), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, f), os.path.join(out, f))
    print("getting Python from python.org")
    with urllib.request.urlopen(PYTHON, timeout=120) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != PYTHON_SHA256:
        sys.exit("the Python download is not the expected one")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(os.path.join(out, "python"))
    path = shutil.make_archive(os.path.join(ROOT, "dist", name), "zip", os.path.join(ROOT, "dist"), "Glimt")
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(path + ".sha256", "w", encoding="ascii") as f:
        f.write(f"{digest}  {name}.zip\n")
    print(path, f"{os.path.getsize(path) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
