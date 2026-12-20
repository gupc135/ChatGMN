"""Rebuild ChatGMN.exe and AntigravityBridge.exe on x64 Windows with .NET Framework and WebView2 SDK."""
from pathlib import Path
import io
import os
import subprocess
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SDK = HERE / "webview2"
VERSION = "1.0.4370.26"
URL = ("https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/"
       f"{VERSION}/microsoft.web.webview2.{VERSION}.nupkg")
CORE = "Microsoft.Web.WebView2.Core.dll"
FORMS = "Microsoft.Web.WebView2.WinForms.dll"


def build():
    SDK.mkdir(exist_ok=True)
    names = ["lib/net462/"+CORE, "lib/net462/"+FORMS,
             "runtimes/win-x64/native/WebView2Loader.dll", "LICENSE.txt", "NOTICE.txt"]
    if not all((SDK/Path(p).name).is_file() for p in names) or not (SDK/VERSION).exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            with zipfile.ZipFile(io.BytesIO(response.read())) as package:
                for name in names:
                    (SDK/Path(name).name).write_bytes(package.read(name))
        (SDK/VERSION).touch()
    net = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
    csc = net/"csc.exe"
    subprocess.run([str(csc), "/nologo", "/codepage:65001", "/platform:x64", "/target:winexe",
                    "/optimize+", "/out:"+str(ROOT/"ChatGMN.exe"),
                    "/win32icon:"+str(ROOT/"chatroom/web/heyi.ico"),
                    "/reference:System.Drawing.dll", "/reference:System.Windows.Forms.dll",
                    "/reference:"+str(SDK/CORE), "/reference:"+str(SDK/FORMS),
                    str(HERE/"ChatGMN.cs")], check=True)
    wpf = [str(net/"WPF"/(name+".dll")) for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase")]
    subprocess.run([str(csc), "/nologo", "/codepage:65001", "/platform:x64", "/target:exe",
                    "/optimize+", "/out:"+str(HERE/"AntigravityBridge.exe"),
                    "/reference:System.Web.Extensions.dll",
                    *("/reference:"+lib for lib in wpf),
                    str(HERE/"AntigravityBridge.cs")], check=True)


if __name__ == "__main__":
    build()
