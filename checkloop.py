"""Quiet check mode: start with Windows / every 12 hours, look for a new form
announcement for a few minutes, and only open the program when there is work to do.

    program.exe --check
        → is there a new announcement (and the round has ended)?  no → schedule the
          next check in 12 hours and exit.  yes → open the program and run Autopilot.
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

CHECK_MINUTES = 5
EVERY_HOURS = 12


# ---------------------------------------------------------------- single instance
_lock = None


def hold_instance(port):
    """True if this is the only running copy (keeps a local port open while we live)."""
    global _lock
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        s.listen(1)
    except OSError:
        s.close()
        return False
    _lock = s
    return True


# ---------------------------------------------------------------- command line
def launch_cmd(script):
    """(exe, args) that start this program again."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    return str(exe), f'"{Path(script).resolve()}"'


def _ps(command):
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                            "-Command", command], capture_output=True, timeout=60,
                           creationflags=0x08000000)  # CREATE_NO_WINDOW
        return r.returncode == 0
    except Exception:
        return False


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


def schedule_next(task_name, script, hours=EVERY_HOURS):
    """One Windows scheduled task that starts '--check' `hours` from now. If the computer
    is off or asleep then, it runs as soon as it can."""
    exe, args = launch_cmd(script)
    arg = (args + " --check").strip()
    return _ps(
        f"$a = New-ScheduledTaskAction -Execute {_q(exe)} -Argument {_q(arg)}; "
        f"$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddHours({hours}); "
        "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries "
        "-DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero); "
        f"Register-ScheduledTask -TaskName {_q(task_name)} -Action $a -Trigger $t -Settings $s -Force | Out-Null")


def unschedule(task_name):
    return _ps(f"Unregister-ScheduledTask -TaskName {_q(task_name)} -Confirm:$false -ErrorAction SilentlyContinue")


# ---------------------------------------------------------------- the check
def wait_for_alert(settings, finder, minutes=CHECK_MINUTES, log=None):
    """Look for the newest form announcement for up to `minutes` (retrying while the
    network comes up after boot). Returns (state, link):
      ('new', link)    a form link that wasn't handled yet
      ('none', None)   nothing new
      ('no_feed', None) not signed in to Discord (caller decides)"""
    import formfeed
    say = log or (lambda m: None)
    if not settings.get("feed_token") and not (settings.get("discord_bot_token") and settings.get("discord_channel")):
        return "no_feed", None
    deadline = time.time() + minutes * 60
    while True:
        try:
            link, _ = formfeed.latest(settings, finder)
            break
        except formfeed.NeedLogin:
            return "no_feed", None
        except Exception as e:  # offline right after boot, etc.
            say(f"check failed: {e}")
            if time.time() > deadline:
                return "none", None
            time.sleep(30)
    if link and link not in settings.get("feed_handled", []):
        return "new", link
    return "none", None


def log_to(path):
    def say(msg):
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M ") + msg + "\n")
        except Exception:
            pass
    return say
