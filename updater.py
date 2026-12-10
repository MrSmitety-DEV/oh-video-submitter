"""Check GitHub Releases for a newer version and (for the .exe build) update in place."""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

APP_VERSION = "1.0.4"
REPO = "MrSmitety-DEV/oh-video-submitter"
ASSET_NAME = "OH-Video-Submitter.exe"
EXE_NAME = "OH-Video-Submitter.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def is_frozen():
    return getattr(sys, "frozen", False)


def check_latest(timeout=8):
    """Return dict(version, notes, url, page) if a newer release exists, else None."""
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "oh-video-submitter"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    tag = data.get("tag_name", "")
    if _ver(tag) <= _ver(APP_VERSION):
        return None
    url = next((a["browser_download_url"] for a in data.get("assets", [])
                if a.get("name") == ASSET_NAME), None)
    return {"version": tag.lstrip("v"), "notes": data.get("body") or "",
            "url": url, "page": data.get("html_url") or RELEASES_PAGE}


def download_and_stage(url, progress=None):
    """Download the new .exe next to temp. Returns its path."""
    tmp = Path(tempfile.mkdtemp(prefix="vsub_update_"))
    exe = tmp / EXE_NAME
    req = urllib.request.Request(url, headers={"User-Agent": "oh-video-submitter"})
    with urllib.request.urlopen(req, timeout=60) as r, open(exe, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)
    if exe.stat().st_size < 1_000_000:
        raise RuntimeError("ไฟล์อัปเดตไม่สมบูรณ์")
    return exe


def apply_and_restart(new_exe):
    """Wait for this program to close, replace the running .exe with the new one,
    then start it again. Settings live in AppData, so nothing else changes."""
    current = Path(sys.executable).resolve()
    tmp = Path(tempfile.gettempdir())
    bat = tmp / "vsub_apply_update.bat"
    # A one-file .exe runs as two processes: a small launcher and Python itself.
    # Wait for both, so the launcher has finished deleting its temp folder (_MEI…)
    # before the file is replaced and the new copy starts.
    pids = [os.getpid()] + ([os.getppid()] if is_frozen() else [])
    wait = "".join(
        f":wait{i}\r\n"
        f'tasklist /FI "PID eq {pid}" /NH | find " {pid} " >nul && '
        f"(timeout /t 1 /nobreak >nul & goto wait{i})\r\n" for i, pid in enumerate(pids))
    bat.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f'cd /d "{tmp}"\r\n'
        + wait +
        "timeout /t 1 /nobreak >nul\r\n"
        ":copy\r\n"
        f'copy /Y "{new_exe}" "{current}" >nul || (timeout /t 1 /nobreak >nul & goto copy)\r\n'
        # explorer starts it like a double-click: fresh environment, nothing inherited
        f'explorer.exe "{current}"\r\n'
        'del "%~f0"\r\n',
        encoding="utf-8")
    # A one-file .exe passes its private settings (_PYI_*, Tcl/Tk paths inside its temp
    # folder) to anything it starts. The new .exe must not inherit them, or it looks for
    # files in the old copy's temp folder, which is gone ("Failed to load Python DLL").
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("_PYI_", "_MEIPASS")) and k not in ("TCL_LIBRARY", "TK_LIBRARY")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    # cwd outside the temp folder, so the helper never keeps the old _MEI folder busy
    subprocess.Popen(["cmd", "/c", str(bat)], env=env, cwd=str(tmp),
                     creationflags=0x08000000)  # CREATE_NO_WINDOW


def clean_old_temp(marker):
    """Remove temp folders (_MEI…) that an older copy of this program left behind
    (e.g. after 'Failed to remove temporary directory'). Only folders that hold
    `marker` and are not in use: a folder still in use can't be renamed on Windows."""
    if not is_frozen() or os.name != "nt":
        return 0
    import shutil
    mine = Path(getattr(sys, "_MEIPASS", "")).resolve()
    n = 0
    for d in Path(tempfile.gettempdir()).glob("_MEI*"):
        try:
            if not d.is_dir() or d.resolve() == mine or not (d / marker).exists():
                continue
            gone = d.with_name(d.name + "_old")
            d.rename(gone)  # fails if any file inside is still open
            shutil.rmtree(gone, ignore_errors=True)
            n += 1
        except OSError:
            pass
    return n
