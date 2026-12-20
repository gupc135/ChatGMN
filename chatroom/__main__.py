"""Start one loopback server. Opening the launcher again opens the same workspace."""
import argparse
import ctypes
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
import time
import traceback
import webbrowser

from .engine import Rooms
from .providers import registry
from .server import Server
from . import APP_NAME, window_icon

DATA = Path(__file__).resolve().parent / "data"


def show(server, edge_only=False):
    server.last = time.monotonic()
    root_path = DATA.parents[1]
    host = root_path / "ChatGMN.exe"
    if not edge_only and host.is_file():
        # The server keeps ownership of the room database across window reopens.
        # Do not put the transient URL on the command line or in a shortcut.
        proc = subprocess.Popen([str(host), "--window"], cwd=root_path, stdin=subprocess.PIPE)
        with proc.stdin:
            proc.stdin.write((server.url + "\n").encode("ascii"))
        return
    for root in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        edge = Path(os.environ.get(root, "")) / "Microsoft/Edge/Application/msedge.exe"
        if edge.is_file():
            existing = window_icon.windows()
            subprocess.Popen([str(edge), "--app="+server.url, "--window-size=1280,860", "--no-first-run"])
            Thread(target=window_icon.on_launch, args=(existing, edge), daemon=True).start()
            return
    webbrowser.open(server.url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serve", action="store_true", help="前台运行，不自动打开窗口")
    parser.add_argument("--edge", action="store_true", help="使用原 Edge 应用窗口")
    opts = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    signal = DATA / "open"
    with (DATA / "lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            signal.write_text("edge" if opts.edge else "open", encoding="ascii")
            return
        signal.write_text("", encoding="ascii")
        rooms = Rooms(DATA / "rooms.sqlite3", registry())
        try:
            with Server(rooms) as server:
                if opts.serve:
                    print(server.url, flush=True)
                else:
                    show(server, opts.edge)
                while True:
                    server.handle_request()
                    if signal.stat().st_size:
                        edge_only = signal.read_text(encoding="ascii") == "edge"
                        signal.write_text("", encoding="ascii")
                        show(server, edge_only)
                    if not opts.serve and not rooms.jobs and time.monotonic()-server.last > 180:
                        break
        finally:
            rooms.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        if sys.stderr:
            raise
        ctypes.windll.user32.MessageBoxW(None, traceback.format_exc()[-1000:], APP_NAME + " · 启动失败", 16)
