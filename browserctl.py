"""Drive a real Brave / Chrome / Edge window through its built-in DevTools protocol.

Used for two things:
* reading your TikTok profile page (scroll, collect the clip links), and
* opening the Google Form and filling it in (gform.py), and sending it in Full Auto.

The browser runs with its own profile folder, so you sign in to Google / TikTok there
once and it stays signed in. A window opened for the form is left open for you; the
next job reuses it instead of starting a second copy.
"""
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import gform

BROWSERS = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge"}
WINDOW = (1400, 950)


def _candidates(name):
    env = os.environ.get
    bases = [env("LOCALAPPDATA"), env("PROGRAMFILES"), env("PROGRAMFILES(X86)")]
    rel = {"brave": Path("BraveSoftware/Brave-Browser/Application/brave.exe"),
           "chrome": Path("Google/Chrome/Application/chrome.exe"),
           "msedge": Path("Microsoft/Edge/Application/msedge.exe")}[name]
    out = [Path(b) / rel for b in bases if b]
    for exe in {"brave": ["brave-browser", "brave"], "chrome": ["google-chrome", "chromium"],
                "msedge": ["microsoft-edge"]}[name]:  # Linux / macOS (testing)
        w = shutil.which(exe)
        if w:
            out.append(Path(w))
    return out


def find_browser(name):
    for p in _candidates(name):
        if p.exists():
            return p
    return None


# ---------------------------------------------------------------- DevTools plumbing
class _Page:
    """Minimal DevTools-protocol client for one tab."""

    def __init__(self, ws_url):
        import websocket
        self.ws = websocket.create_connection(ws_url, timeout=60, suppress_origin=True)
        self._id = 0

    def call(self, method, **params):
        self._id += 1
        my = self._id
        self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message", str(msg["error"])))
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def goto(self, url, wait=2.0):
        self.call("Page.navigate", url=url)
        time.sleep(wait)
        for _ in range(40):  # until the document has loaded
            if self.js("document.readyState") in ("interactive", "complete"):
                break
            time.sleep(0.25)

    def href(self):
        return self.js("location.href") or ""

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


class _Instance:
    def __init__(self, exe, profile):
        profile.mkdir(parents=True, exist_ok=True)
        port_file = profile / "DevToolsActivePort"
        if port_file.exists():
            try:
                port_file.unlink()
            except OSError:
                pass
        args = [str(exe), f"--user-data-dir={profile}", "--remote-debugging-port=0",
                "--no-first-run", "--no-default-browser-check", *gform.FLAGS,
                f"--window-size={WINDOW[0]},{WINDOW[1]}", "about:blank"]
        args[1:1] = os.environ.get("VSUB_BROWSER_EXTRA_ARGS", "").split()  # testing hook
        flags = 0x08000000 if os.name == "nt" else 0  # no console window
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     cwd=str(profile), creationflags=flags)
        for _ in range(150):  # the browser writes its DevTools port here when ready
            if port_file.exists():
                txt = port_file.read_text().split()
                if txt:
                    self.port = int(txt[0])
                    break
            if self.proc.poll() is not None:
                raise RuntimeError("เบราว์เซอร์ปิดตัวทันที — ถ้ามีหน้าต่างที่ OH CCV Calculator หรือโปรแกรมนี้"
                                   "เปิดค้างไว้ ให้ปิดก่อนแล้วลองใหม่")
            time.sleep(0.2)
        else:
            raise RuntimeError("เปิดเบราว์เซอร์ไม่สำเร็จ")

    def alive(self):
        if self.proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=2).close()
            return True
        except Exception:
            return False

    def _tabs(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=10) as r:
            return [t for t in json.loads(r.read()) if t.get("type") == "page"]

    def tab(self, new=False):
        tabs = [] if new else [t for t in self._tabs() if t.get("url") in ("about:blank", "")]
        if not tabs:
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT")
            with urllib.request.urlopen(req, timeout=10) as r:
                tabs = [json.loads(r.read())]
        p = _Page(tabs[0]["webSocketDebuggerUrl"])
        p.target = tabs[0].get("id")
        p.call("Page.enable")
        try:
            p.call("Page.bringToFront")
        except Exception:
            pass
        return p

    def close_tab(self, p):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/close/{p.target}", timeout=5).close()
        except Exception:
            pass
        p.close()

    def quit(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=3) as r:
                ws = json.loads(r.read())["webSocketDebuggerUrl"]
            b = _Page(ws)
            try:
                b.call("Browser.close")
            except Exception:
                pass
            b.close()
        except Exception:
            pass
        try:
            self.proc.wait(10)
        except Exception:
            self.proc.kill()


# ---------------------------------------------------------------- public API
class Browser:
    def __init__(self, profile_root, prefer="brave"):
        self.root = Path(profile_root)
        self.prefer = prefer if prefer in BROWSERS else "brave"
        self.wait = 0  # seconds to wait for the other program's window (Autopilot sets this)
        self._inst = None
        self._lock = threading.Lock()

    def _pick(self):
        for name in [self.prefer] + [b for b in BROWSERS if b != self.prefer]:
            exe = find_browser(name)
            if exe:
                return name, exe
        raise RuntimeError("ไม่พบ Brave / Chrome / Edge ในเครื่อง")

    def instance(self):
        """The running window if there is one, else start a new one."""
        if self._inst is None or not self._inst.alive():
            name, exe = self._pick()
            with gform.my_turn(self.root / name, self.wait):
                self._inst = _Instance(exe, self.root / name)
            self._started_here = True
        return self._inst

    # ------------------------------------------------------------ sign-in
    def login(self, urls, on_status=None):
        """Open the sign-in pages and wait until you close the browser window."""
        inst = self.instance()
        for i, u in enumerate(urls):
            p = inst.tab(new=i > 0)
            p.call("Page.navigate", url=u)
            p.close()
        if on_status:
            on_status("ล็อกอินในหน้าต่างเบราว์เซอร์ที่เปิดขึ้นมา เสร็จแล้วปิดหน้าต่างนั้นได้เลย")
        inst.proc.wait()

    # ------------------------------------------------------------ TikTok
    _TT_READ = r"""(() => {
      const me = %s, out = {};
      document.querySelectorAll('a[href*="/video/"], a[href*="/photo/"]').forEach(a => {
        const m = a.href.match(/\/@([^/?#]+)\/(video|photo)\/(\d+)/);
        if (!m || m[1].toLowerCase() !== me) return;
        const img = a.querySelector('img');
        const cap = ((img && img.alt) || '').replace(/\s*created by .*$/i, '').trim();
        if (!out[m[3]] || (cap && !out[m[3]][1])) out[m[3]] = [m[2], cap.slice(0, 120)];
      });
      return out;
    })()"""

    def tiktok_posts(self, user, start_ts, on_status=None, max_rounds=80, base="https://www.tiktok.com"):
        """All posts on https://www.tiktok.com/@user back to start_ts (unix seconds).
        Returns {post_id: [kind ('video' | 'photo'), caption]}. A post id holds its upload time."""
        user = user.strip().lstrip("@").lower()
        if not user:
            raise RuntimeError("ยังไม่ได้ใส่ชื่อช่อง TikTok ในหน้าตั้งค่า")
        say = on_status or (lambda m: None)
        with self._lock:
            inst = self.instance()
            p = inst.tab(new=True)
            try:
                p.goto(f"{base}/@{user}", wait=4)
                read = self._TT_READ % json.dumps(user)
                found = {}
                # first posts: wait (a captcha or cookie box may need a click in the window)
                for i in range(120):
                    found = p.js(read) or {}
                    if found:
                        break
                    if i == 6:
                        say("รอหน้า TikTok… ถ้ามี Captcha หรือหน้าต่างคุกกี้ ให้กดผ่านในหน้าต่างเบราว์เซอร์")
                    time.sleep(1)
                if not found:
                    if "not found" in (p.js("document.body.innerText.slice(0,3000)") or "").lower():
                        raise RuntimeError(f"ไม่พบช่อง TikTok @{user}")
                    raise RuntimeError("อ่านคลิปจากหน้า TikTok ไม่ได้ (ยังไม่ได้ผ่าน Captcha หรือช่องไม่มีคลิป)")
                still = 0
                for r in range(max_rounds):
                    older = sum(1 for k in found if tiktok_time(k) < start_ts)
                    if older >= 4:  # past the period (a few pinned old posts sit at the top)
                        break
                    say(f"เลื่อนหน้า TikTok… เจอแล้ว {len(found)} โพสต์")
                    p.js("window.scrollBy(0, Math.max(1200, innerHeight * 1.5)); "
                         "document.querySelectorAll('[data-e2e=user-post-item-list]')"
                         ".forEach(e => e.lastElementChild && e.lastElementChild.scrollIntoView());")
                    time.sleep(1.6)
                    now = p.js(read) or {}
                    if len(now) <= len(found):
                        still += 1
                        if still >= 5:  # reached the end of the profile
                            break
                    else:
                        still = 0
                    found.update(now)
                return found
            finally:
                inst.close_tab(p)

    # ------------------------------------------------------------ Google Form
    def open_form(self, url, make_params, on_status=None, wait_login=300, auto=None):
        """Open the form in the browser and fill it in (see gform.run). With `auto` it also
        sends it when every check passes. The window stays open while there is something for
        you to look at; it closes when the form was sent or is not this round's form."""
        with self._lock:
            inst = self.instance()
            p = inst.tab()
            keep = True
            try:
                res = gform.run(p, url, make_params, on_status, wait_login, auto)
                keep = res["state"] in ("filled", "held", "unknown")
                return res
            finally:
                others = [t for t in inst._tabs() if t.get("id") != p.target
                          and t.get("url") not in ("about:blank", "")] if not keep else []
                if keep:
                    p.close()
                elif others:
                    inst.close_tab(p)
                else:
                    p.close()
                    inst.quit()


def tiktok_time(post_id):
    """Upload time (unix seconds) is stored in the top 32 bits of a TikTok post id."""
    try:
        return int(post_id) >> 32
    except ValueError:
        return 0
