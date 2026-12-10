"""Answers for the monthly 'Content Creator Video Submission Form', and finding its link.

The form asks for:
  Discord username • read the guidelines (Yes) • region • TikTok links •
  YouTube Shorts links • YouTube long-form links • Perm Items
Email is collected by Google from the signed-in account.
"""
import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request

PLATFORMS = {"tiktok": "TikTok", "yt_short": "YT Shorts", "yt_long": "YT Long-Form"}
REGIONS = ["SEA", "region I", "region II"]
PERM = {"yes": "Yes – ได้รับของแล้ว",
        "no_50k": "No – ยอดวิวรวมถึง 50K แล้ว",
        "no_under": "No – ยอดวิวรวมยังไม่ถึง 50K"}


def link_for(item):
    vid = item["id"]
    if item["platform"] == "tiktok":
        kind = item.get("kind", "video")
        return f"https://www.tiktok.com/@{item.get('user', '')}/{kind}/{vid}"
    if item["platform"] == "yt_short":
        return f"https://www.youtube.com/shorts/{vid}"
    return f"https://youtu.be/{vid}"


def links_text(items, platform):
    lines = [link_for(i) for i in items if i["platform"] == platform and i.get("use", True)]
    return "\n".join(lines) if lines else "N/A"


def build_answers(items, discord, region, perm):
    return {"discord": (discord or "").strip().lstrip("@"), "region": region, "perm": perm,
            "tiktok": links_text(items, "tiktok"),
            "yt_short": links_text(items, "yt_short"),
            "yt_long": links_text(items, "yt_long")}


# ---------------------------------------------------------------- game filter
DEFAULT_GAME_KEYWORDS = "Once Human, วันฮิวแมน"


def _norm(t):
    return re.sub(r"[\s#_\-.]+", "", (t or "").lower())


def game_match(text, keywords=DEFAULT_GAME_KEYWORDS):
    """True if the title / description / tags / caption mention the game,
    False if they don't, None when there is no text to judge (or no keywords)."""
    keys = [_norm(k) for k in (keywords or "").split(",") if _norm(k)]
    t = _norm(text)
    if not keys or not t:
        return None
    return any(k in t for k in keys)


# ---------------------------------------------------------------- matching
def _pick(options, *needles, avoid=()):
    for o in options:
        lo = o.lower()
        if all(n in lo for n in needles) and not any(a in lo for a in avoid):
            return o
    return None


def _region(options, region):
    want = (region or "SEA").strip().lower()
    for o in options:
        if o.strip().lower() == want:
            return o
    return _pick(options, "sea") if want == "sea" else None


def match(questions, ans):
    """questions: [[title, entry_id, type, [options]]] → (params, unmatched titles)."""
    params, missed = [], []
    for title, eid, qtype, opts in questions:
        t = (title or "").lower()
        val = None
        if "discord" in t:
            val = ans["discord"] or None
        elif "guideline" in t or "read through" in t:
            val = _pick(opts, "yes")
        elif "region" in t and opts:
            val = _region(opts, ans["region"])
        elif "perm" in t and opts:
            p = ans.get("perm", "yes")
            if p == "yes":
                val = _pick(opts, "yes")
            elif p == "no_50k":
                val = _pick(opts, "no", "achieved", avoid=("not",))
            else:
                val = _pick(opts, "no", "not")
        elif "tiktok" in t and not opts:
            val = ans["tiktok"]
        elif "short" in t and not opts:
            val = ans["yt_short"]
        elif ("long" in t or "youtube" in t) and not opts:
            val = ans["yt_long"]
        if val:
            params.append((f"entry.{eid}", val))
        else:
            missed.append(title)
    return params, missed


def prefill_url(form_url, params):
    """Pre-filled link. Keeps edit2=… so an 'Edit your response' link stays in edit mode."""
    edit = urllib.parse.parse_qs(urllib.parse.urlparse(form_url).query).get("edit2")
    base = re.sub(r"/(viewform|formResponse|edit).*$", "", form_url.split("?")[0])
    base = base.rstrip("/") + "/viewform"
    extra = [("edit2", edit[0])] if edit else [("usp", "pp_url")]
    return base + "?" + urllib.parse.urlencode(extra + list(params), quote_via=urllib.parse.quote)


# ---------------------------------------------------------------- period in the form text
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug",
                                         "sep", "oct", "nov", "dec"], 1)}


def parse_period(text):
    """'video links created from 11/11/2026-12/10/2026' or
    'Event Time: November 11th 2026 - December 10th 2026 PT' → (start, end) dates."""
    text = text or ""
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*[-–~]\s*(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if m:
        a = [int(x) for x in m.groups()]
        try:
            return dt.date(a[2], a[0], a[1]), dt.date(a[5], a[3], a[4])
        except ValueError:
            pass
    m = re.search(r"([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\s*[-–~]\s*"
                  r"([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text)
    if m:
        m1, d1, y1, m2, d2, y2 = m.groups()
        try:
            return (dt.date(int(y1), _MONTHS[m1[:3].lower()], int(d1)),
                    dt.date(int(y2), _MONTHS[m2[:3].lower()], int(d2)))
        except (KeyError, ValueError):
            pass
    return None


# ---------------------------------------------------------------- Discord
LINK_RE = re.compile(r"https://(?:forms\.gle/[A-Za-z0-9]+|docs\.google\.com/forms/[^\s)>*\]]+)")


def find_video_form(text, rank="Gold"):
    """Pick the clip/video submission form out of an announcement.
    Lines about streams / lives (the CCV form) are skipped."""
    best, best_score = None, -99
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        for m in LINK_RE.finditer(line):
            ctx = LINK_RE.sub("", line).lower()
            if len(re.sub(r"[^a-z]", "", ctx)) < 4 and i > 0:  # label sits on the line above
                ctx = lines[i - 1].lower()
            score = 0
            for w in ("video", "clip", "content", "tiktok", "short"):
                score += 2 if w in ctx else 0
            for w in ("stream", "live", "ccv", "ugc"):
                score -= 4 if w in ctx else 0
            if rank and rank.lower() in ctx:
                score += 1
            if score > best_score:
                best, best_score = m.group(0), score
    return best if best_score > 0 else None


def discord_messages(bot_token, channel_id, limit=30, timeout=10):
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id.strip()}/messages?limit={limit}",
        headers={"Authorization": f"Bot {bot_token.strip()}",
                 "User-Agent": "DiscordBot (https://github.com/MrSmitety-DEV/oh-video-submitter, 1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            msgs = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError("Bot token ไม่ถูกต้อง")
        if e.code in (403, 404):
            raise RuntimeError("บอทเข้าห้องนี้ไม่ได้ (เช็ค Channel ID และสิทธิ์ View Channel / Read Message History)")
        raise
    out = []
    for m in msgs:  # newest first
        parts = [m.get("content", "")]
        for emb in m.get("embeds", []) or []:
            parts += [emb.get("title") or "", emb.get("description") or ""]
            for f in emb.get("fields", []) or []:
                parts += [f.get("name") or "", f.get("value") or ""]
        out.append(("\n".join(parts), m.get("timestamp", "")))
    return out


def fetch_from_channel(bot_token, channel_id, rank="Gold"):
    """(link, message time) of the newest announcement with a video submission form."""
    for text, ts in discord_messages(bot_token, channel_id):
        link = find_video_form(text, rank)
        if link:
            return link, ts
    return None, None


# ---------------------------------------------------------------- game title (YouTube)
def _decode(s):
    import json as _j
    try:
        return _j.loads('"' + s + '"')
    except Exception:
        return s


def yt_game_title(video_id, timeout=10):
    """The 'Game title' you set in YouTube Studio, read from the public watch page
    (the Data API doesn't give it). Returns (title or None, page_was_read)."""
    import re as _re
    import urllib.request as _u
    req = _u.Request(f"https://www.youtube.com/watch?v={video_id}&hl=en&gl=US",
                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                              "Accept-Language": "en-US,en;q=0.8",
                              "Cookie": "CONSENT=YES+1; SOCS=CAI"})
    try:
        with _u.urlopen(req, timeout=timeout) as r:
            page = r.read().decode("utf-8", "replace")
    except Exception:
        return None, False
    if "ytInitialData" not in page:
        return None, False
    for m in _re.finditer(r'"richMetadataRenderer":\{', page):
        chunk = page[m.end():m.end() + 1500]
        if '"style":"RICH_METADATA_RENDERER_STYLE_BOX_ART"' not in chunk and "BOX_ART" not in chunk:
            continue
        t = _re.search(r'"title":\{"simpleText":"((?:[^"\\]|\\.)*)"', chunk) or \
            _re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', chunk)
        if t:
            return _decode(t.group(1)), True
    return None, True


def yt_game_titles(video_ids, workers=6):
    """{video_id: (title or None, page_was_read)} for many videos at once."""
    from concurrent.futures import ThreadPoolExecutor
    ids = list(dict.fromkeys(video_ids))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return dict(zip(ids, ex.map(yt_game_title, ids)))


def judge_game(game_title, page_read, text, keywords):
    """True / False / None (can't tell).
    The Game title decides when it is set; otherwise the title / description / tags."""
    if game_title:
        return game_match(game_title, keywords)
    by_text = game_match(text, keywords)
    if by_text is False and not page_read:
        return None  # couldn't reach YouTube: don't untick on text alone
    return by_text
