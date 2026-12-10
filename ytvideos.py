"""List the clips you uploaded to YouTube in a period (PT), split into Shorts and long-form.

Uses the YouTube Data API with a read-only sign-in. Live streams (and their VODs) are left
out — they go in the stream (CCV) form. Premieres count as normal uploads.
"""
import datetime as dt
import re
import urllib.error
import urllib.request
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
PT = "America/Los_Angeles"  # the creator program counts days in Pacific Time


def pt_zone():
    from zoneinfo import ZoneInfo
    return ZoneInfo(PT)


def period_bounds_utc(start_date, end_date):
    """[start 00:00 PT, end+1 00:00 PT) as aware UTC datetimes."""
    tz = pt_zone()
    a = dt.datetime.combine(start_date, dt.time(0, 0), tz)
    b = dt.datetime.combine(end_date + dt.timedelta(days=1), dt.time(0, 0), tz)
    return a.astimezone(dt.timezone.utc), b.astimezone(dt.timezone.utc)


def _ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def iso_seconds(d):
    """'PT1H2M3S' → 3723."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return ((dd * 24 + h) * 60 + mi) * 60 + s


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(video_id, timeout=8):
    """youtube.com/shorts/<id> answers 200 for a Short and redirects a normal video.
    Returns True / False, or None when it can't tell."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}", method="HEAD",
                                 headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return False
        return None
    except Exception:
        return None


class YouTube:
    def __init__(self, client_file, token_file):
        self.client_file = Path(client_file) if client_file else None
        self.token_file = Path(token_file)
        self._yt = None

    def _creds(self, interactive=True):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        creds = None
        if self.token_file.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(self.token_file))
            except Exception:
                creds = None
        if creds and not set(SCOPES) <= set(creds.scopes or []):
            creds = None
        if creds and creds.valid:
            return creds
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self._save(creds)
                return creds
            except Exception:
                creds = None
        if not interactive:
            return None
        if not self.client_file or not self.client_file.exists():
            raise RuntimeError("ยังไม่ได้เลือกไฟล์ OAuth client (client_secret.json) ในหน้าตั้งค่า")
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(str(self.client_file), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="ล็อกอิน YouTube สำเร็จ ปิดหน้านี้แล้วกลับไปที่โปรแกรมได้เลย")
        self._save(creds)
        return creds

    def _save(self, creds):
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(creds.to_json(), encoding="utf-8")

    def logged_in(self):
        try:
            return self._creds(interactive=False) is not None
        except Exception:
            return False

    def logout(self):
        self._yt = None
        if self.token_file.exists():
            self.token_file.unlink()

    def service(self):
        if self._yt is None:
            from googleapiclient.discovery import build
            self._yt = build("youtube", "v3", credentials=self._creds(), cache_discovery=False)
        return self._yt

    def channel(self):
        res = self.service().channels().list(part="snippet,contentDetails", mine=True).execute()
        items = res.get("items") or []
        if not items:
            raise RuntimeError("บัญชีนี้ไม่มีช่อง YouTube (ถ้าช่องเป็น Brand Account ให้ล็อกอินใหม่แล้วเลือกช่อง)")
        return items[0]

    # ------------------------------------------------------------ data
    def _live_ids(self, a, b):
        """Ids of live streams that started in [a - 2 days, b)."""
        yt, out, token = self.service(), set(), None
        for _ in range(20):
            res = yt.liveBroadcasts().list(part="snippet", broadcastStatus="completed",
                                           broadcastType="all", maxResults=50, pageToken=token).execute()
            older = False
            for it in res.get("items", []):
                s = _ts(it.get("snippet", {}).get("actualStartTime"))
                if s and s < a - dt.timedelta(days=2):
                    older = True
                out.add(it["id"])
            token = res.get("nextPageToken")
            if not token or older:
                break
        return out

    def uploads(self, start_date, end_date, on_status=None):
        """Public clips published in the period. Returns list of dicts:
        id, platform ('yt_long' / 'yt_short'), title, published (UTC iso), seconds, note, use."""
        say = on_status or (lambda m: None)
        yt = self.service()
        a, b = period_bounds_utc(start_date, end_date)
        uploads = self.channel()["contentDetails"]["relatedPlaylists"]["uploads"]

        say("อ่านรายการคลิปในช่อง…")
        ids, token = [], None
        for _ in range(40):
            res = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50,
                                          pageToken=token).execute()
            items = res.get("items", [])
            page_old = 0
            for it in items:
                cd = it.get("contentDetails", {})
                t = _ts(cd.get("videoPublishedAt"))
                if t and t < a - dt.timedelta(days=3):
                    page_old += 1
                    continue
                ids.append(cd["videoId"])
            token = res.get("nextPageToken")
            if not token or (items and page_old == len(items)):
                break

        out = []
        for i in range(0, len(ids), 50):
            res = yt.videos().list(part="snippet,contentDetails,status,liveStreamingDetails",
                                   id=",".join(ids[i:i + 50])).execute()
            for v in res.get("items", []):
                sn, st = v.get("snippet", {}), v.get("status", {})
                t = _ts(sn.get("publishedAt"))
                if not t or not (a <= t < b) or st.get("privacyStatus") != "public":
                    continue
                out.append({"id": v["id"], "title": sn.get("title", ""),
                            "text": " ".join([sn.get("title", ""), sn.get("description", "")]
                                             + list(sn.get("tags") or [])),
                            "published": t.isoformat(), "seconds": iso_seconds(
                                v.get("contentDetails", {}).get("duration")),
                            "streamed": "liveStreamingDetails" in v,
                            "live_now": sn.get("liveBroadcastContent") in ("live", "upcoming")})

        lives, lives_ok = set(), True
        if any(v["streamed"] for v in out):
            say("แยกไลฟ์ออก…")
            try:
                lives = self._live_ids(a, b)
            except Exception:
                lives_ok = False

        result = []
        for v in out:
            item = {"id": v["id"], "title": v["title"], "published": v["published"], "text": v["text"],
                    "seconds": v["seconds"], "platform": "yt_long", "use": True, "note": ""}
            if v["live_now"] or v["id"] in lives:
                continue  # a live stream: goes in the stream form, not here
            if v["streamed"] and not lives_ok:
                item.update(use=False, note="อาจเป็นไลฟ์ — ติ๊กเองถ้าเป็น Premiere")
            elif v["streamed"]:
                item["note"] = "Premiere"
            if 0 < v["seconds"] <= 180:
                say(f"เช็คว่าเป็น Shorts ไหม: {v['title'][:40]}")
                s = is_short(v["id"])
                if s or (s is None and v["seconds"] <= 60):
                    item["platform"] = "yt_short"
                if s is None:
                    item["note"] = "เช็ค Shorts ไม่ได้ — ดับเบิลคลิกช่องแพลตฟอร์มเพื่อสลับ"
            result.append(item)
        result.sort(key=lambda x: x["published"])
        return result


def api_problem(err):
    """Thai message (+ link) for the common Google API set-up mistakes."""
    msg = str(err)
    low = msg.lower()
    if "has not been used" in low or "disabled" in low or "accessnotconfigured" in low:
        return ("ยังไม่ได้เปิด YouTube Data API v3 ใน Google Cloud",
                "https://console.cloud.google.com/apis/library/youtube.googleapis.com")
    return (msg.splitlines()[0][:160], None)
