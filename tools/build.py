"""Builds Glimt.exe and engine/desk_led.exe with the C# compiler that is part of Windows.

  python tools/build.py          # build (closes a running Glimt first)
  python tools/build.py --icon   # also draw app/glimt.ico again

The three WebView2 files come from Microsoft's NuGet package the first time, checked against its hash.
"""
import base64
import hashlib
import io
import os
import subprocess
import sys
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
EXE = os.path.join(ROOT, "Glimt.exe")
FW = os.path.join(os.environ["WINDIR"], r"Microsoft.NET\Framework64\v4.0.30319")
WEBVIEW = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2365.46/microsoft.web.webview2.1.0.2365.46.nupkg"
WEBVIEW_SHA512 = "JTguDuhy2e2m/J+U0taLWyoqtCmkuXZr8GFhlzsVKO45BSqCilojiydeIVDQBWfXD3A+iGwrxb/MqhABfhQyuw=="
WANTED = {"lib/net45/Microsoft.Web.WebView2.Core.dll": "Microsoft.Web.WebView2.Core.dll",
          "lib/net45/Microsoft.Web.WebView2.WinForms.dll": "Microsoft.Web.WebView2.WinForms.dll",
          "runtimes/win-x64/native/WebView2Loader.dll": "WebView2Loader.dll", "LICENSE.txt": "WebView2-LICENSE.txt"}


def version():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def webview():
    if all(os.path.exists(os.path.join(APP, n)) for n in WANTED.values() if n.endswith(".dll")):
        return
    print("getting WebView2 from nuget.org")
    with urllib.request.urlopen(WEBVIEW, timeout=120) as r:
        data = r.read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != WEBVIEW_SHA512:
        sys.exit("the WebView2 package is not the expected one")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for src, dst in WANTED.items():
            with open(os.path.join(APP, dst), "wb") as f:
                f.write(z.read(src))


def compile_app():
    info = os.path.join(APP, "version.g.cs")
    with open(info, "w", encoding="utf-8") as f:
        f.write(f'[assembly: System.Reflection.AssemblyVersion("{version()}.0")]\n')
    try:
        subprocess.check_call([
            os.path.join(FW, "csc.exe"), "/nologo", "/target:winexe", "/optimize", "/platform:x64", "/utf8output",
            f"/out:{EXE}", f"/win32manifest:{APP}\\Glimt.manifest", f"/win32icon:{APP}\\glimt.ico", f"/res:{APP}\\glimt.ico,glimt.ico",
            f"/r:{APP}\\Microsoft.Web.WebView2.Core.dll", f"/r:{APP}\\Microsoft.Web.WebView2.WinForms.dll",
            "/r:System.Web.Extensions.dll", "/r:Microsoft.CSharp.dll", f"{APP}\\Glimt.cs", info])
    finally:
        os.remove(info)
    # lets the program load its own files from app/ when they came out of a downloaded zip
    with open(EXE + ".config", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n<configuration>\n  <runtime><loadFromRemoteSources enabled="true"/></runtime>\n</configuration>\n')


def main():
    webview()
    if os.path.exists(EXE):
        subprocess.call([EXE, "--quit"])
        time.sleep(2)
    compile_app()
    if "--icon" in sys.argv:
        subprocess.check_call([EXE, "--icon", os.path.join(APP, "glimt.ico")])
        compile_app()
    if not os.path.exists(os.path.join(ROOT, "engine", "desk_led.exe")):
        subprocess.check_call([sys.executable, os.path.join(ROOT, "engine", "desk_led.py"), "build"])
    print("built Glimt", version())


if __name__ == "__main__":
    main()
