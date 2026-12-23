"""Open a Google Form in the program's browser, fill it in and (Full Auto) send it.

Shared by OH CCV Calculator and OH Video Submitter: the file is the same in both.

`run()` fills the form. With `auto` it also presses the send button, but only when every
check passes. Anything it is not sure about → it stops with the filled form left open,
so you can look and send it yourself. It presses the button once and never again.

What the real page looks like (checked on docs.google.com, Dec 2026):
* answers that get sent live in hidden inputs  input[name="entry.<id>"]
* the send button is  [role=button][jsname=M2UYVd]  (its text follows your language: Submit / ส่ง)
* a saved draft pops up a question over the form, unless the link has  srd=true
* clicks are only handled when the page is painted, so a window fully covered by a
  game would sit there. The browser is started with FLAGS and we ask for a frame.
"""
import base64
import datetime as dt
import json
import re
import socket
import time
import urllib.parse
import urllib.request
from pathlib import Path

# keep the page alive while a full-screen game covers the browser window
FLAGS = ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
         "--disable-background-timer-throttling", "--disable-features=CalculateNativeWinOcclusion"]


TURN_PORT = 47351  # held for the few seconds a browser takes to start


# ---------------------------------------------------------------- one browser window per profile
def in_use(profile):
    """True while a window of this profile is open (CCV Calculator and Video Submitter share one)."""
    try:
        port = int((Path(profile) / "DevToolsActivePort").read_text().split()[0])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            return b"webSocketDebuggerUrl" in r.read()
    except Exception:
        return False


class my_turn:
    """with my_turn(profile, seconds): start the browser. Both programs wake up at the same
    announcement, so wait until the other one has closed its window."""

    def __init__(self, profile, seconds=0, on_status=None):
        self.profile, self.until, self.say = profile, time.time() + seconds, on_status or (lambda m: None)

    def __enter__(self):
        told, start = False, time.time()
        while True:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind(("127.0.0.1", TURN_PORT))
                if not in_use(self.profile):
                    self.s = s
                    return self
                busy = True
            except OSError:
                busy = False  # the other program is starting its browser right now
            s.close()
            if time.time() > (self.until if busy else max(self.until, start + 30)):
                raise RuntimeError("หน้าต่างเบราว์เซอร์ของ CCV Calculator หรือ Video Submitter เปิดค้างอยู่ "
                                   "ปิดหน้าต่างนั้นก่อนแล้วลองใหม่")
            if not told:
                self.say("รออีกโปรแกรมใช้เบราว์เซอร์ให้เสร็จก่อน…")
                told = True
            time.sleep(1)

    def __exit__(self, *a):
        self.s.close()


# ---------------------------------------------------------------- links
def prefill_url(form_url, params):
    """Pre-filled link. Keeps edit2=… so an 'Edit your response' link stays in edit mode."""
    edit = urllib.parse.parse_qs(urllib.parse.urlparse(form_url).query).get("edit2")
    base = re.sub(r"/(viewform|formResponse|edit|alreadyresponded).*$", "", form_url.split("?")[0])
    base = base.rstrip("/") + "/viewform"
    extra = [("edit2", edit[0])] if edit else [("usp", "pp_url")]
    return base + "?" + urllib.parse.urlencode(extra + list(params) + [("srd", "true")],
                                               quote_via=urllib.parse.quote)


# ---------------------------------------------------------------- the round written in the form
_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug",
                                      "sep", "oct", "nov", "dec"], 1)}
_NUM = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\s*(?:[-–—~]|to)\s*(\d{1,2})/(\d{1,2})/(\d{4})")
_TXT = re.compile(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?(?:\s+(\d{4}))?\s*(?:[-–—~]|to)\s*"
                  r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})")


def periods(text):
    """Every date range written in the form, as [(start, end)]: '11/11/2026-12/10/2026',
    'December 11th 2026 - January 10th 2027', also with the first year left out."""
    out = []

    def add(m1, d1, y1, m2, d2, y2):
        y2 = int(y2)
        y1 = int(y1) if y1 else (y2 if m1 <= m2 else y2 - 1)
        try:
            p = (dt.date(y1, m1, int(d1)), dt.date(y2, m2, int(d2)))
        except ValueError:
            return
        if p not in out:
            out.append(p)
    for m in _NUM.finditer(text or ""):
        a, b, y1, c, d, y2 = m.groups()
        add(int(a), b, y1, int(c), d, y2)
    for m in _TXT.finditer(text or ""):
        a, d1, y1, b, d2, y2 = m.groups()
        if a[:3].lower() in _MON and b[:3].lower() in _MON:
            add(_MON[a[:3].lower()], d1, y1, _MON[b[:3].lower()], d2, y2)
    return out


def _d(p):
    return f"{p[0]:%d/%m/%Y} – {p[1]:%d/%m/%Y}"


# ---------------------------------------------------------------- page scripts
_JS = r"""
const boxOf = id => [...document.querySelectorAll('[data-params]')].find(e =>
  e.getAttribute('data-params').indexOf('[[' + id + ',') >= 0);
const hiddenOf = id => [...document.querySelectorAll('input[type=hidden]')].filter(i => i.name === 'entry.' + id);
const shown = e => !!(e && e.getClientRects().length);
const sendBtn = () => [...document.querySelectorAll('[role=button][jsname="M2UYVd"]')].find(shown) ||
  [...document.querySelectorAll('[role=button]')].find(b => shown(b) && /^(submit|send|ส่ง|ส่งคำตอบ)$/i.test(b.innerText.trim()));
const labelOf = c => {
  const t = [c.getAttribute('aria-label') || ''];
  (c.getAttribute('aria-labelledby') || '').split(/\s+/).forEach(i => {
    const e = i && document.getElementById(i); if (e) t.push(e.innerText); });
  let e = c.parentElement;
  for (let k = 0; e && k < 6; k++, e = e.parentElement) {
    const s = e.innerText || ''; if (s.length > 240) break; t.push(s); }
  return t.join(' ');
};
// "Record you@gmail.com as the email to be included with my response"
const emailTicks = () => [...document.querySelectorAll('[role=checkbox]')].filter(c => {
  const b = c.closest('[data-params]');
  return !(b && /\[\[\d+,/.test(b.getAttribute('data-params'))) && /@/.test(labelOf(c)); });
"""


def _script(body, arg=None):
    a = json.dumps(arg, ensure_ascii=False)
    return "(async (ARG) => {" + _JS + body + "})(" + a + ")"


_READ = _script(r"""
  const d = window.FB_PUBLIC_LOAD_DATA_;
  const edit = [...document.querySelectorAll('a[href*="edit2="]')].map(a => a.href)[0] || null;
  const path = location.pathname;
  const o = {ready: false, edit, url: location.href,
             signin: /accounts\.google\.com/.test(location.host),
             closed: /\/closedform$/.test(path), already: /\/alreadyresponded$/.test(path)};
  if (!d || o.closed || o.already || !document.querySelector('[data-params]')) return o;
  const items = d[1][1] || [];
  o.q = items.filter(i => i[4] && i[4][0]).map(i =>
    [i[1] || '', i[4][0][0], i[3], (i[4][0][1] || []).map(x => x[0])]);
  o.required = items.filter(i => i[4] && i[4][0] && i[4].some(e => e[2])).map(i => i[4][0][0]);
  o.pages = 1 + items.filter(i => i[3] === 8).length;
  o.title = document.title; o.desc = d[1][0] || '';
  o.text = [o.title, d[1][8] || '', o.desc].concat(items.map(i => (i[1] || '') + '\n' + (i[2] || ''))).join('\n');
  o.email = ((document.body.innerText.match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/) || [])[0]) || '';
  o.typedEmail = [...document.querySelectorAll('input[type=email]')].some(e =>
    !(e.closest('[data-params]') && /\[\[\d+,/.test(e.closest('[data-params]').getAttribute('data-params'))) && !e.value);
  o.editing = location.href.indexOf('edit2=') >= 0;
  o.ready = true;
  return o;
""")

_VALUES = r"""
  const out = {};
  ARG.forEach(id => {
    const h = hiddenOf(id);
    if (h.length) { out[id] = h.map(i => i.value).join('\n'); return; }
    const b = boxOf(id); if (!b) { out[id] = null; return; }
    const r = b.querySelector('[role=radio][aria-checked=true]');
    const t = b.querySelector('textarea, input[type=text], input[type=url], input:not([type])');
    out[id] = r ? r.getAttribute('data-value') : t ? t.value : null;
  });
  return out;
"""

_FILL = r"""
  let n = 0;
  ARG.forEach(([eid, val]) => {
    const box = boxOf(eid);
    if (!box) return;
    const r = [...box.querySelectorAll('[role=radio]')].find(x => x.getAttribute('data-value') === val);
    if (r) { if (r.getAttribute('aria-checked') !== 'true') r.click(); n++; return; }
    const t = box.querySelector('textarea, input[type=text], input[type=url], input:not([type])');
    if (t) {
      const proto = t.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(t, val);
      t.dispatchEvent(new Event('input', {bubbles: true}));
      t.dispatchEvent(new Event('change', {bubbles: true}));
      n++;
    }
  });
  return n;
"""

_TICK_EMAIL = _script("""
  const c = emailTicks();
  c.filter(x => x.getAttribute('aria-checked') !== 'true').forEach(x => x.click());
  return c.length;
""")
_EMAIL_LEFT = _script("return emailTicks().filter(x => x.getAttribute('aria-checked') !== 'true').length;")
_HAS_SEND = _script("const b = sendBtn(); return !!b && b.getAttribute('aria-disabled') !== 'true';")
_PRESS = _script("const b = sendBtn(); if (!b) return false; b.scrollIntoView({block: 'center'}); b.click(); return true;")

_AFTER = _script(r"""
  const path = location.pathname;
  return {
    sent: /\/formResponse$/.test(path) && !sendBtn() && !document.querySelector('[data-params]'),
    already: /\/alreadyresponded$/.test(path), closed: /\/closedform$/.test(path),
    edit: [...document.querySelectorAll('a[href*="edit2="]')].map(a => a.href)[0] || null,
    captcha: [...document.querySelectorAll('iframe[src*="recaptcha"][src*="bframe"], iframe[title*="challenge"]')]
      .some(f => { const r = f.getBoundingClientRect(); return r.width > 60 && r.height > 60 &&
                   getComputedStyle(f).visibility !== 'hidden' && r.top > -50; }),
    errors: [...document.querySelectorAll('[role=alert]')].filter(shown).map(e => e.innerText.trim()).filter(Boolean)
  };
""")


# ---------------------------------------------------------------- small helpers
class _limit:
    """A command sent just as the page changes may never be answered: don't wait long."""

    def __init__(self, p, seconds):
        self.ws, self.s = p.ws, seconds

    def __enter__(self):
        self.old = self.ws.gettimeout()
        self.ws.settimeout(self.s)

    def __exit__(self, *a):
        self.ws.settimeout(self.old)


def _js(p, expr, seconds=10):
    """Run a script; None while the page is changing."""
    try:
        with _limit(p, seconds):
            return p.js(expr)
    except Exception:
        return None


def _wake(p):
    """Bring the window back from the taskbar and make the page act as if it is in front."""
    for method, kw in (("Emulation.setFocusEmulationEnabled", {"enabled": True}),
                       ("Page.setWebLifecycleState", {"state": "active"}),
                       ("Page.bringToFront", {})):
        try:
            p.call(method, **kw)
        except Exception:
            pass
    try:
        w = p.call("Browser.getWindowForTarget")
        if w.get("bounds", {}).get("windowState") == "minimized":
            p.call("Browser.setWindowBounds", windowId=w["windowId"], bounds={"windowState": "normal"})
    except Exception:
        pass


def _paint(p):
    """Make the browser draw a frame (the form handles clicks when it is drawn)."""
    try:
        with _limit(p, 2):
            p.call("Page.captureScreenshot", format="jpeg", quality=1,
                   clip={"x": 0, "y": 0, "width": 8, "height": 8, "scale": 1})
    except Exception:
        pass


def _goto(p, url, wait=2.0):
    p.call("Page.navigate", url=url)
    time.sleep(wait)
    for _ in range(60):
        if _js(p, "document.readyState") == "complete":
            break
        time.sleep(0.25)


def _photo(p, path):
    """Whole-page picture, kept as proof."""
    try:
        with _limit(p, 15):
            size = p.call("Page.getLayoutMetrics").get("cssContentSize", {})
            shot = p.call("Page.captureScreenshot", format="jpeg", quality=75, captureBeyondViewport=True,
                          clip={"x": 0, "y": 0, "width": size.get("width", 1200),
                                "height": min(size.get("height", 1600), 12000), "scale": 1})
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(shot["data"]))
        return str(path)
    except Exception:
        return None


def _same(a, b):
    n = lambda s: re.sub(r"\r\n?", "\n", s or "").strip()
    return n(a) == n(b)


def _wrong(p, params):
    """Entry ids whose value in the page is not what we want to send."""
    want = {k.split(".", 1)[1]: v for k, v in params}
    now = _js(p, _script(_VALUES, list(want))) or {}
    return [k for k, v in want.items() if not _same(now.get(k), v)]


# ---------------------------------------------------------------- checks before sending
def problems(info, params, period, must):
    """Reasons not to send, in Thai. `must`: [(name, regex)] questions this form has to have."""
    ids = {k.split(".", 1)[1] for k, _ in params}
    titles = {str(e): t for t, e, *_ in info["q"]}
    out = []
    left = [titles.get(str(e), "?") for e in info.get("required", []) if str(e) not in ids]
    if left:
        out.append("มีช่องบังคับที่โปรแกรมไม่รู้จัก: " + ", ".join(t.strip()[:50] or "(ไม่มีชื่อ)" for t in left))
    filled = [titles.get(i, "") for i in ids]
    lost = [name for name, rx in must if not any(re.search(rx, t, re.I) for t in filled)]
    if lost:
        out.append("ฟอร์มนี้ไม่มีช่อง " + ", ".join(lost) + " (อาจเป็นคนละฟอร์ม)")
    if info.get("pages", 1) > 1:
        out.append("ฟอร์มมีหลายหน้า")
    if info.get("typedEmail"):
        out.append("ฟอร์มให้พิมพ์อีเมลเอง")
    if period and not periods(info.get("text", "")):
        out.append("อ่านช่วงวันที่ของรอบในฟอร์มไม่ออก")
    return out


# ---------------------------------------------------------------- the whole job
def run(p, url, make_params, on_status=None, wait_login=300, auto=None):
    """Fill the form on tab `p`. make_params(questions) → (params, missed).

    auto = None: only fill. Else a dict:
      period      (start, end) the form must be for
      must        [(name, regex)] questions the form must have
      allow       False → never press send (it was pressed before and the result is unknown)
      approve     fn(info, params) → bool, last chance to stop (countdown)
      before_send fn() called right before the button is pressed (write it down first)
      proof       path without extension for the before / after pictures

    Returns dict: state, n, missed, title, desc, text, editing, email, reasons, edit_url, proof
    state: filled | sent | already | wrong_round | closed | held | unknown"""
    say = on_status or (lambda m: None)
    _wake(p)
    _goto(p, url, wait=3)
    info, told, t0 = {}, False, time.time()
    while time.time() - t0 < wait_login:
        info = _js(p, _READ) or {}
        if info.get("ready"):
            break
        if info.get("closed"):
            if auto:
                return _result(info, "closed", reasons=["ฟอร์มนี้ปิดรับแล้ว"])
            raise RuntimeError("ฟอร์มนี้ปิดรับแล้ว")
        if info.get("already") or info.get("edit"):  # "You've already responded"
            if auto:
                return _already(p, info, auto.get("period"))
            if info.get("edit"):
                say("ฟอร์มนี้ส่งไปแล้ว — เปิดหน้า Edit your response ให้")
                _goto(p, info["edit"], wait=3)
                continue
            raise RuntimeError("ฟอร์มนี้ส่งไปแล้ว และแก้คำตอบไม่ได้")
        if not told and time.time() - t0 > 4:
            say("ล็อกอิน Google ในหน้าต่างเบราว์เซอร์ก่อน (บัญชีที่ใช้ส่งฟอร์ม) แล้วโปรแกรมจะกรอกต่อให้เอง")
            told = True
        time.sleep(1)
    if not info.get("ready"):
        raise RuntimeError("เปิดฟอร์มไม่ได้ (ยังไม่ได้ล็อกอิน Google หรือลิงก์ฟอร์มผิด)")

    if auto and auto.get("period"):
        found = periods(info.get("text", ""))
        if found and tuple(auto["period"]) not in found:
            return _result(info, "wrong_round", reasons=[f"ฟอร์มนี้เป็นของรอบ {_d(found[0])}"])

    params, missed = make_params(info["q"])
    pairs = [[k.split(".", 1)[1], v] for k, v in params]
    if info.get("editing"):
        _js(p, _script(_FILL, pairs))
    else:
        _goto(p, prefill_url(info["url"], params), wait=2)
        for _ in range(40):  # the page puts the answers in place after it loads
            if _js(p, "!!document.querySelector('[data-params]')") and not _wrong(p, params):
                break
            time.sleep(0.25)
        else:
            if not _js(p, "!!document.querySelector('[data-params]')"):
                _goto(p, info["url"], wait=2)  # link too long, etc.: open it plain and type instead
        left = _wrong(p, params)
        if left:
            _js(p, _script(_FILL, [x for x in pairs if x[0] in left]))
    _js(p, _TICK_EMAIL)
    _paint(p)
    for _ in range(12):
        if not _wrong(p, params) and not _js(p, _EMAIL_LEFT):
            break
        time.sleep(0.5)
        _paint(p)
    base = dict(n=len(params) - len(_wrong(p, params)), missed=missed)
    if not auto:
        return _result(info, "filled", **base)

    # ---- Full Auto
    reasons = problems(info, params, auto.get("period"), auto.get("must", []))
    wrong = _wrong(p, params)
    if wrong:
        names = {str(e): t for t, e, *_ in info["q"]}
        reasons.append("ค่าที่กรอกไม่เข้าช่อง: " + ", ".join(names.get(i, i).strip()[:40] for i in wrong))
    if _js(p, _EMAIL_LEFT):
        reasons.append("ติ๊กช่องบันทึกอีเมลไม่สำเร็จ")
    if not _js(p, _HAS_SEND):
        reasons.append("หาปุ่มส่งไม่เจอ")
    if info.get("editing"):
        reasons.append("ลิงก์นี้เป็นหน้าแก้คำตอบเดิม")
    if not auto.get("allow", True):
        reasons.append("รอบนี้เคยกดส่งไปแล้วครั้งหนึ่งแต่ไม่เห็นหน้ายืนยัน")
    if reasons:
        return _result(info, "held", reasons=reasons, **base)
    if auto.get("approve") and not auto["approve"](info, params):
        return _result(info, "held", reasons=["คุณกดหยุดไว้"], **base)
    _wake(p)
    if _wrong(p, params) or _js(p, _EMAIL_LEFT) or not _js(p, _HAS_SEND):
        return _result(info, "held", reasons=["คำตอบในฟอร์มถูกแก้ระหว่างรอ"], **base)

    proof = auto.get("proof")
    shots = [_photo(p, f"{proof}_1_form.jpg")] if proof else []
    if auto.get("before_send"):
        auto["before_send"]()
    say("กำลังส่งฟอร์ม…")
    if not _js(p, _PRESS):
        return _result(info, "unknown", reasons=["กดปุ่มส่งแล้วไม่มีการตอบกลับ"], proof=shots, **base)
    t0, st = time.time(), {}
    while time.time() - t0 < 60:
        _paint(p)
        st = _js(p, _AFTER) or {}
        if st.get("sent") or st.get("already"):
            time.sleep(0.8)
            if proof:
                shots.append(_photo(p, f"{proof}_2_sent.jpg"))
            return _result(info, "sent", edit_url=st.get("edit"), proof=[s for s in shots if s], **base)
        if st.get("captcha"):
            return _result(info, "held", reasons=["Google ขอให้ยืนยันว่าไม่ใช่บอท (Captcha) — กดผ่านแล้วกดส่งเองได้เลย"], **base)
        if st.get("errors"):
            return _result(info, "held", reasons=["ฟอร์มไม่รับคำตอบ: " + " / ".join(dict.fromkeys(st["errors"]))[:160]], **base)
        time.sleep(0.7)
    # No answer. Look at the form again: a form that takes one response says so if it got ours.
    _goto(p, url, wait=4)
    st = _js(p, _READ) or {}
    if st.get("already") or (st.get("edit") and not st.get("ready")):
        return _result(info, "sent", edit_url=st.get("edit"), proof=[s for s in shots if s], **base)
    return _result(info, "unknown", reasons=["กดส่งแล้วแต่ไม่เห็นหน้ายืนยันจาก Google"],
                   proof=[s for s in shots if s], **base)


def _already(p, info, period):
    """The form has your answer. Which round is it? Until the new announcement is out, the
    newest link is still last month's form, so look inside (nothing is changed)."""
    edit, inside = info.get("edit"), {}
    if edit:
        _goto(p, edit, wait=3)
        for _ in range(10):
            inside = _js(p, _READ) or {}
            if inside.get("ready") or inside.get("closed"):
                break
            time.sleep(1)
    found = periods(inside.get("text", ""))
    if period and tuple(period) in found:
        return _result(inside, "already", edit_url=edit)
    why = f"ฟอร์มนี้เป็นของรอบ {_d(found[0])}" if found else "ฟอร์มนี้ส่งไปแล้ว แต่อ่านไม่ได้ว่าเป็นของรอบไหน"
    return _result(inside or info, "wrong_round", reasons=[why], unsure=not found, edit_url=edit)


def _result(info, state, **kw):
    out = {"state": state, "n": 0, "missed": [], "reasons": [], "edit_url": None, "proof": [],
           "title": info.get("title", ""), "desc": info.get("desc", ""), "text": info.get("text", ""),
           "email": info.get("email", ""), "editing": bool(info.get("editing"))}
    out.update(kw)
    return out
