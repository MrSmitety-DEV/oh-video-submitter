"""Form links from the Thai creator Discord server, without setting up a bot yourself.

A small service on MrSmitety Hub holds the bot. You sign in with Discord once; it checks
that you are in the Thai creator server and gives the program a session that lasts
about six months. After that the program asks the service for the latest announcements.
"""
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

FEED_URL = "https://ejletwoddaqdnjjqjwun.supabase.co/functions/v1/oh-forms"
CALLBACK_PORT = 47330
UA = {"User-Agent": "oh-creator-tools", "Content-Type": "application/json"}


class NeedLogin(Exception):
    pass


def _call(base, path, data=None, token=None, timeout=15):
    headers = dict(UA)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base.rstrip("/") + path, headers=headers,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error") or str(e)
        except Exception:
            msg = str(e)
        if e.code == 401:
            raise NeedLogin(msg)
        raise RuntimeError(msg)
    except urllib.error.URLError as e:
        raise RuntimeError(f"ติดต่อ MrSmitety Hub ไม่ได้ ({e.reason})")


def login(base=FEED_URL, timeout=300):
    """Open Discord sign-in in the browser and wait. Returns {token, name, username, expires}."""
    cfg = _call(base, "/config")
    state = secrets.token_urlsafe(16)
    got = {}
    done = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            q = urllib.parse.parse_qs(u.query)
            if (q.get("state") or [""])[0] == state:
                got["code"] = (q.get("code") or [None])[0]
                got["error"] = (q.get("error_description") or q.get("error") or [None])[0]
            msg = "ล็อกอินเสร็จแล้ว ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย" if got.get("code") else \
                "ล็อกอินไม่สำเร็จ กลับไปที่โปรแกรมแล้วลองใหม่"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("<html><body style='font-family:Tahoma;background:#0B0D0F;color:#E8EAED;"
                              f"padding:40px'><h2>{msg}</h2></body></html>").encode("utf-8"))
            done.set()

    try:
        srv = HTTPServer(("127.0.0.1", CALLBACK_PORT), H)
    except OSError:
        raise RuntimeError(f"พอร์ต {CALLBACK_PORT} ถูกใช้อยู่ (มีอีกโปรแกรมกำลังล็อกอิน Discord อยู่หรือเปล่า)")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        webbrowser.open("https://discord.com/oauth2/authorize?" + urllib.parse.urlencode({
            "client_id": cfg["client_id"], "redirect_uri": cfg["redirect_uri"], "response_type": "code",
            "scope": cfg.get("scope", "identify"), "state": state, "prompt": "none"}))
        if not done.wait(timeout):
            raise RuntimeError("หมดเวลารอล็อกอิน Discord")
    finally:
        srv.shutdown()
    if not got.get("code"):
        raise RuntimeError(got.get("error") or "ยกเลิกการล็อกอิน Discord")
    return _call(base, "/session", {"code": got["code"]})


def messages(token, base=FEED_URL):
    """Recent announcements that hold a form link: [(text, timestamp)], newest first."""
    if not token:
        raise NeedLogin("ยังไม่ได้ล็อกอิน Discord")
    res = _call(base, "/forms", token=token)
    return [(m.get("text", ""), m.get("ts", "")) for m in res.get("messages", [])]


def expires_text(exp):
    try:
        return time.strftime("%d/%m/%Y", time.localtime(int(exp)))
    except Exception:
        return ""


def bot_messages(bot_token, channel_id, limit=30, timeout=10):
    """Old way (your own bot in your own server). Kept for anyone who set it up before."""
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id.strip()}/messages?limit={limit}",
        headers={"Authorization": f"Bot {bot_token.strip()}", "User-Agent": "DiscordBot (oh-creator-tools, 1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            msgs = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError("Bot token ไม่ถูกต้อง" if e.code == 401 else f"บอทอ่านห้องไม่ได้ (Discord {e.code})")
    out = []
    for m in msgs:
        parts = [m.get("content", "")]
        for emb in m.get("embeds", []) or []:
            parts += [emb.get("title") or "", emb.get("description") or ""]
            for f in emb.get("fields", []) or []:
                parts += [f.get("name") or "", f.get("value") or ""]
        out.append(("\n".join(parts), m.get("timestamp", "")))
    return out


def latest(settings, finder):
    """(link, timestamp) of the newest announcement where finder(text) finds a link.
    Uses the Discord sign-in if there is one, else an old own-bot setup."""
    if settings.get("feed_token"):
        msgs = messages(settings["feed_token"], settings.get("feed_url") or FEED_URL)
    elif settings.get("discord_bot_token") and settings.get("discord_channel"):
        msgs = bot_messages(settings["discord_bot_token"], settings["discord_channel"])
    else:
        raise NeedLogin("ยังไม่ได้ล็อกอิน Discord (ตั้งค่า → Discord)")
    for text, ts in msgs:
        link = finder(text)
        if link:
            return link, ts
    return None, None


def logged_in_text(settings):
    if settings.get("feed_token"):
        until = expires_text(settings.get("feed_expires"))
        return f"ล็อกอินแล้ว: {settings.get('feed_name', '')}" + (f" (ถึง {until})" if until else "")
    return ""
