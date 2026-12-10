"""Settings, update, add-links and paste-announcement windows."""
import re
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk

import updater
import vform
from theme import *  # noqa: F401,F403

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def round_name(a, b):
    return f"{fmt_date(a)} - {fmt_date(b)}"


def _btn(parent, text, cmd, kind="ghost", **kw):
    style = {"ghost": dict(fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE,
                           text_color=TEXT),
             "pink": dict(fg_color=PINK, hover_color=PINK_D, text_color=TEXT),
             "teal": dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG)}[kind]
    kw.setdefault("height", 36)
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3,
                         font=F(12, "bold" if kind != "ghost" else "normal"), **style, **kw)


def _entry(parent, var, **kw):
    return ctk.CTkEntry(parent, textvariable=var, fg_color=CARD2, border_color=LINE, border_width=1,
                        corner_radius=3, font=F(12), height=34, **kw)


class _Dialog(ctk.CTkToplevel):
    def __init__(self, master, title, size):
        super().__init__(master, fg_color=BG)
        self.title(title)
        w, h = (int(v) for v in size.split("x"))
        try:
            master.update_idletasks()
            x = master.winfo_rootx() + (master.winfo_width() - w) // 2
            y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // 3)
            self.geometry(f"{size}+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            self.geometry(size)
        self.resizable(False, False)
        self.transient(master)
        self.after(50, self._modal)

    def _modal(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def section(self, text):
        ctk.CTkLabel(getattr(self, "body", self), text=text, font=F(12, "bold"), text_color=TEAL,
                     anchor="w").pack(fill="x", padx=20, pady=(16, 6))

    def note(self, text, color=MUTED):
        lbl = ctk.CTkLabel(getattr(self, "body", self), text=text, font=F(11), text_color=color,
                           anchor="w", justify="left", wraplength=540)
        lbl.pack(fill="x", padx=20, pady=(4, 0))
        return lbl

    def row(self):
        f = ctk.CTkFrame(getattr(self, "body", self), fg_color="transparent")
        f.pack(fill="x", padx=20)
        return f


# ---------------------------------------------------------------- settings
class SettingsDialog(_Dialog):
    def __init__(self, app):
        super().__init__(app, "ตั้งค่า", "620x780")
        self.app = app
        st = app.settings
        _btn(self, "ปิด", self._close, "teal", width=100).pack(side="bottom", anchor="e", padx=20, pady=14)
        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=LINE)
        self.body.pack(fill="both", expand=True)

        r = self.row()
        r.pack_configure(pady=(14, 0))
        ctk.CTkLabel(r, text="ตั้งค่าไม่ครบ หรือเพิ่งเริ่มใช้?", font=F(12), text_color=MUTED).pack(side="left")
        _btn(r, "เปิดตัวช่วยตั้งค่า", lambda: (self._close(), app.open_wizard()), "teal",
             width=150, height=32).pack(side="right")
        if app.ccv_dir().exists():
            r = self.row()
            r.pack_configure(pady=(8, 0))
            ctk.CTkLabel(r, text="มีการตั้งค่าของ OH CCV Calculator อยู่ในเครื่อง", font=F(12),
                         text_color=MUTED).pack(side="left")
            _btn(r, "นำเข้าอีกครั้ง", self._import, width=120, height=32).pack(side="right")

        # ---- YouTube
        self.section("YouTube (ดึงคลิปจากช่อง)")
        r = self.row()
        self.yt_lbl = ctk.CTkLabel(r, text="", font=F(12), text_color=TEXT, anchor="w")
        self.yt_lbl.pack(side="left", fill="x", expand=True)
        self.yt_btn = _btn(r, "ล็อกอิน", self._yt_login, "teal", width=100)
        self.yt_btn.pack(side="right")
        _btn(r, "ไฟล์ client_secret…", self._pick_client, width=150).pack(side="right", padx=8)
        self.note("ใช้ไฟล์ client_secret.json ตัวเดียวกับ CCV Calculator ได้ (ต้องเปิด YouTube Data API v3 ไว้)")
        self._yt_status()

        # ---- TikTok + browser
        self.section("TikTok และเบราว์เซอร์")
        r = self.row()
        ctk.CTkLabel(r, text="ชื่อช่อง TikTok  @", font=F(12), text_color=TEXT).pack(side="left")
        self.tt = tk.StringVar(value=st.get("tiktok_user", ""))
        _entry(r, self.tt, width=200).pack(side="left", padx=6)
        r = self.row()
        r.pack_configure(pady=(10, 0))
        ctk.CTkLabel(r, text="เบราว์เซอร์", font=F(12), text_color=TEXT).pack(side="left")
        import browserctl
        self.br_names = {v: k for k, v in browserctl.BROWSERS.items()}
        self.br = tk.StringVar(value=browserctl.BROWSERS.get(st.get("browser", "brave"), "Brave"))
        ctk.CTkSegmentedButton(r, values=list(browserctl.BROWSERS.values()), variable=self.br,
                               font=F(12), selected_color=TEAL_D, selected_hover_color=TEAL_D,
                               unselected_color=CARD2, command=lambda _v: self._save()).pack(side="left", padx=8)
        _btn(r, "ล็อกอิน Google / TikTok", self._browser_login, width=170).pack(side="right")
        self.share = tk.BooleanVar(value=st.get("share_ccv_browser", True))
        if app.ccv_dir().exists():
            ctk.CTkSwitch(self.body, text="ใช้โปรไฟล์เบราว์เซอร์เดียวกับ CCV Calculator (ล็อกอินไว้แล้วไม่ต้องทำซ้ำ)",
                          variable=self.share, font=F(12), progress_color=TEAL_D,
                          command=self._save).pack(fill="x", padx=20, pady=(10, 0))
        self.note("โปรแกรมเปิดเบราว์เซอร์แยกของตัวเอง (ไม่ใช่ Brave ที่คุณใช้ประจำ) ล็อกอิน Google บัญชีที่ใช้ส่งฟอร์ม "
                  "และ TikTok ไว้ครั้งเดียว ถ้าไม่ล็อกอิน TikTok ก็ยังอ่านหน้าโปรไฟล์ได้ แต่อาจเจอ Captcha บ่อยกว่า")

        # ---- Discord
        self.section("Discord (ดึงลิงก์ฟอร์มจากประกาศ)")
        self.bot = tk.StringVar(value=st.get("discord_bot_token", ""))
        self.chan = tk.StringVar(value=st.get("discord_channel", ""))
        for label, var, show in (("Bot token", self.bot, "•"), ("Channel ID", self.chan, "")):
            r = self.row()
            r.pack_configure(pady=(0, 6))
            ctk.CTkLabel(r, text=label, font=F(12), text_color=TEXT, width=90, anchor="w").pack(side="left")
            _entry(r, var, show=show).pack(side="left", fill="x", expand=True)
        r = self.row()
        self.dc_lbl = ctk.CTkLabel(r, text="ใช้บอทและห้องเดียวกับ CCV Calculator ได้", font=F(11),
                                   text_color=MUTED, anchor="w")
        self.dc_lbl.pack(side="left", fill="x", expand=True)
        _btn(r, "ทดสอบ", self._test_discord, width=90, height=32).pack(side="right")

        # ---- game filter
        self.section("กรองเฉพาะเกม")
        self.gf = tk.BooleanVar(value=st.get("game_filter", True))
        ctk.CTkSwitch(self.body, text="ส่งเฉพาะคลิปของเกมนี้ (เช็คจาก Game title ก่อน ถ้าไม่ได้ตั้งค่อยดูชื่อ/คำอธิบาย/แท็ก)", variable=self.gf,
                      font=F(12), progress_color=TEAL_D, command=self._save).pack(fill="x", padx=20, pady=(0, 6))
        r = self.row()
        ctk.CTkLabel(r, text="คำที่ใช้เช็ค", font=F(12), text_color=TEXT, width=90, anchor="w").pack(side="left")
        self.gk = tk.StringVar(value=st.get("game_keywords", vform.DEFAULT_GAME_KEYWORDS))
        _entry(r, self.gk).pack(side="left", fill="x", expand=True)
        self.note("คั่นด้วยจุลภาค ไม่สนตัวพิมพ์เล็กใหญ่และช่องว่าง (Once Human = oncehuman = #OnceHuman) "
                  "คลิปเกมอื่นยังอยู่ในตาราง แค่ไม่ติ๊ก กด ✓ เองได้")

        # ---- autopilot
        self.section("Autopilot")
        self.auto = tk.BooleanVar(value=st.get("autopilot", False))
        self.auto_form = tk.BooleanVar(value=st.get("autopilot_open_form", True))
        self.startup = tk.BooleanVar(value=app.startup_enabled())
        for text, var in (("พอรอบจบ (เวลา PT) ดึงคลิป YouTube + TikTok และลิงก์ฟอร์มให้เอง", self.auto),
                          ("แล้วเปิดฟอร์มกรอกให้เลย (คุณกด Submit เอง)", self.auto_form),
                          ("เปิดโปรแกรมพร้อม Windows (ย่อไว้ที่ taskbar)", self.startup)):
            ctk.CTkSwitch(self.body, text=text, variable=var, font=F(12), progress_color=TEAL_D,
                          command=self._save).pack(fill="x", padx=20, pady=4)
        self.note("โปรแกรมต้องเปิดอยู่ (ย่อไว้ก็ได้) เช็คทุก 30 นาที ทำรอบละครั้ง และไม่กดส่งฟอร์มให้")

        # ---- updates
        self.section("อัปเดตโปรแกรม")
        r = self.row()
        self.upd = tk.BooleanVar(value=st.get("check_updates", True))
        ctk.CTkSwitch(r, text="เช็คอัปเดตตอนเปิดโปรแกรม", variable=self.upd, font=F(12),
                      progress_color=TEAL_D, command=self._save).pack(side="left")
        _btn(r, "เช็คตอนนี้", lambda: app.check_updates(manual=True), width=100).pack(side="right")
        self.note(f"เวอร์ชันที่ใช้อยู่ {updater.APP_VERSION}")
        self.protocol("WM_DELETE_WINDOW", self._close)

    # ------------------------------------------------------------
    def _save(self):
        st = self.app.settings
        old_auto = st.get("autopilot", False)
        st.update(tiktok_user=self.tt.get().strip().lstrip("@"),
                  browser=self.br_names.get(self.br.get(), "brave"),
                  share_ccv_browser=self.share.get(),
                  discord_bot_token=self.bot.get().strip(), discord_channel=self.chan.get().strip(),
                  autopilot=self.auto.get(), autopilot_open_form=self.auto_form.get(),
                  check_updates=self.upd.get(), game_filter=self.gf.get(),
                  game_keywords=self.gk.get().strip() or vform.DEFAULT_GAME_KEYWORDS)
        if self.auto.get() and not old_auto:
            self.app.mark_current_period_done()
        if self.startup.get() != self.app.startup_enabled():
            self.app.set_startup(self.startup.get())
        self.app.remember()
        self.app.reset_browser()

    def _close(self):
        self._save()
        self.destroy()

    def _import(self):
        n = self.app.import_from_ccv(force=True)
        messagebox.showinfo("นำเข้า", f"นำเข้าการตั้งค่าจาก CCV Calculator แล้ว ({n} รายการ)\nเปิดหน้าตั้งค่าใหม่เพื่อดูค่า",
                            parent=self)
        self.destroy()

    def _yt_status(self):
        y = self.app.youtube()
        if not self.app.client_file():
            self.yt_lbl.configure(text="ยังไม่มีไฟล์ client_secret.json", text_color=MUTED)
            self.yt_btn.configure(text="ล็อกอิน")
        elif y and y.logged_in():
            self.yt_lbl.configure(text="ล็อกอินแล้ว ✓", text_color=GREEN)
            self.yt_btn.configure(text="ออกจากระบบ")
        else:
            self.yt_lbl.configure(text="ยังไม่ได้ล็อกอิน", text_color=MUTED)
            self.yt_btn.configure(text="ล็อกอิน")

    def _pick_client(self):
        f = filedialog.askopenfilename(parent=self, title="เลือกไฟล์ client_secret.json",
                                       filetypes=[("JSON", "*.json")])
        if f and self.app.set_client_file(f):
            self._yt_status()

    def _yt_login(self):
        y = self.app.youtube()
        if y is None:
            messagebox.showinfo("YouTube", "เลือกไฟล์ client_secret.json ก่อนครับ", parent=self)
            return
        if y.logged_in():
            y.logout()
            self._yt_status()
            return
        self.yt_lbl.configure(text="รอล็อกอินในเบราว์เซอร์…", text_color=TEAL)

        def work():
            try:
                ch = y.channel()["snippet"]["title"]
                self.after(0, lambda: (self._yt_status(), self.yt_lbl.configure(text=f"ล็อกอินแล้ว ✓  {ch}")))
            except Exception as e:
                import ytvideos
                msg, link = ytvideos.api_problem(e)
                self.after(0, lambda: (self._yt_status(), self.yt_lbl.configure(text=msg[:70], text_color=RED)))
                if link:
                    webbrowser.open(link)
        threading.Thread(target=work, daemon=True).start()

    def _browser_login(self):
        self._save()
        self.app.browser_login()

    def _test_discord(self):
        self._save()
        tok, ch = self.bot.get().strip(), self.chan.get().strip()
        if not tok or not ch:
            self.dc_lbl.configure(text="ใส่ Bot token และ Channel ID ก่อน", text_color=RED)
            return
        self.dc_lbl.configure(text="กำลังอ่านห้อง…", text_color=TEAL)
        rank = self.app.settings.get("rank", "Gold")

        def work():
            try:
                msgs = vform.discord_messages(tok, ch)
                link = next((vform.find_video_form(t, rank) for t, _ in msgs
                             if vform.find_video_form(t, rank)), None)
                text = (f"อ่านห้องได้ ✓  เจอลิงก์ฟอร์มคลิป: {link[:45]}…" if link else
                        f"อ่านห้องได้ ✓ ({len(msgs)} ข้อความ) แต่ยังไม่เจอลิงก์ฟอร์มคลิป")
                self.after(0, lambda: self.dc_lbl.configure(text=text, text_color=GREEN))
            except Exception as e:
                self.after(0, lambda: self.dc_lbl.configure(text=str(e)[:80], text_color=RED))
        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- update
class UpdateDialog(_Dialog):
    def __init__(self, app, info):
        super().__init__(app, "มีเวอร์ชันใหม่", "520x420")
        self.app, self.info = app, info
        ctk.CTkLabel(self, text=f"เวอร์ชัน {info['version']} พร้อมให้อัปเดต", font=F(17, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=20, pady=(20, 2))
        ctk.CTkLabel(self, text=f"ตอนนี้ใช้ {updater.APP_VERSION}", font=F(11),
                     text_color=MUTED, anchor="w").pack(fill="x", padx=20)
        box = ctk.CTkTextbox(self, height=180, fg_color=CARD, border_color=LINE, border_width=1,
                             corner_radius=3, font=F(12))
        box.pack(fill="both", expand=True, padx=20, pady=12)
        box.insert("1.0", info.get("notes") or "(ไม่มีรายละเอียด)")
        box.configure(state="disabled")
        self.bar = ctk.CTkProgressBar(self, height=4, corner_radius=0, progress_color=PINK, fg_color=CARD2)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=20)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=16)
        self.go = _btn(foot, "อัปเดตเลย", self._update, "teal", width=120)
        self.go.pack(side="right")
        _btn(foot, "ไว้ทีหลัง", self.destroy, width=90).pack(side="right", padx=8)
        _btn(foot, "ข้ามเวอร์ชันนี้", self._skip, width=110).pack(side="left")

    def _skip(self):
        self.app.settings["skip_version"] = self.info["version"]
        self.app.remember()
        self.destroy()

    def _update(self):
        if not updater.is_frozen() or not self.info.get("url"):
            webbrowser.open(self.info["page"])  # running from source: open the release page
            self.destroy()
            return
        self.go.configure(state="disabled", text="กำลังโหลด…")

        def work():
            try:
                new = updater.download_and_stage(
                    self.info["url"], progress=lambda p: self.after(0, self.bar.set, p))
                updater.apply_and_restart(new)
                self.after(0, self.app.destroy)
            except Exception as e:
                self.after(0, lambda: (messagebox.showerror("อัปเดตไม่สำเร็จ", str(e), parent=self),
                                       self.go.configure(state="normal", text="อัปเดตเลย")))
        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- add links by hand
LINK_PATTERNS = [
    ("tiktok", re.compile(r"tiktok\.com/@([^/\s?#]+)/(video|photo)/(\d+)")),
    ("yt_short", re.compile(r"youtube\.com/shorts/([A-Za-z0-9_-]{11})")),
    ("yt_long", re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|live/))([A-Za-z0-9_-]{11})")),
]


def parse_link(text):
    """One pasted link → item dict, or None."""
    text = text.strip()
    if re.search(r"(vm|vt)\.tiktok\.com/", text):  # short share link: follow it
        try:
            import urllib.request
            req = urllib.request.Request(text if text.startswith("http") else "https://" + text,
                                         headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                text = r.geturl()
        except Exception:
            return None
    for plat, rx in LINK_PATTERNS:
        m = rx.search(text)
        if not m:
            continue
        if plat == "tiktok":
            return {"platform": "tiktok", "user": m.group(1), "kind": m.group(2), "id": m.group(3)}
        return {"platform": plat, "id": m.group(1)}
    return None


class AddLinksDialog(_Dialog):
    def __init__(self, app):
        super().__init__(app, "เพิ่มลิงก์เอง", "560x400")
        self.app = app
        ctk.CTkLabel(self, text="วางลิงก์คลิป บรรทัดละลิงก์ (YouTube / Shorts / TikTok)", font=F(13, "bold"),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=20, pady=(18, 6))
        self.box = ctk.CTkTextbox(self, fg_color=CARD, border_color=LINE, border_width=1,
                                  corner_radius=3, font=F(12))
        self.box.pack(fill="both", expand=True, padx=20)
        self.msg = ctk.CTkLabel(self, text="", font=F(11), text_color=MUTED, anchor="w")
        self.msg.pack(fill="x", padx=20, pady=(6, 0))
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=14)
        self.ok = _btn(foot, "เพิ่ม", self._add, "teal", width=100)
        self.ok.pack(side="right")
        _btn(foot, "ยกเลิก", self.destroy, width=90).pack(side="right", padx=8)

    def _add(self):
        lines = [l for l in self.box.get("1.0", "end").splitlines() if l.strip()]
        self.ok.configure(state="disabled", text="กำลังเพิ่ม…")

        def work():
            items, bad = [], []
            for l in lines:
                it = parse_link(l)
                (items.append(it) if it else bad.append(l.strip()))
            self.after(0, lambda: self._done(items, bad))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, items, bad):
        n = self.app.add_manual(items)
        if bad:
            self.msg.configure(text=f"เพิ่มแล้ว {n} ลิงก์ • อ่านไม่ออก {len(bad)}: {bad[0][:50]}", text_color=RED)
            self.ok.configure(state="normal", text="เพิ่ม")
        else:
            self.destroy()


# ---------------------------------------------------------------- paste announcement
class PasteDialog(_Dialog):
    def __init__(self, app, on_link):
        super().__init__(app, "วางประกาศจาก Discord", "560x380")
        self.on_link = on_link
        ctk.CTkLabel(self, text="คัดลอกข้อความประกาศจาก Discord มาวาง โปรแกรมจะหาลิงก์ฟอร์มคลิปให้",
                     font=F(12, "bold"), text_color=TEXT, anchor="w").pack(fill="x", padx=20, pady=(18, 6))
        self.box = ctk.CTkTextbox(self, fg_color=CARD, border_color=LINE, border_width=1,
                                  corner_radius=3, font=F(12))
        self.box.pack(fill="both", expand=True, padx=20)
        self.msg = ctk.CTkLabel(self, text="", font=F(11), text_color=RED, anchor="w")
        self.msg.pack(fill="x", padx=20, pady=(6, 0))
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=14)
        _btn(foot, "หาลิงก์", self._find, "teal", width=100).pack(side="right")
        _btn(foot, "ยกเลิก", self.destroy, width=90).pack(side="right", padx=8)

    def _find(self):
        text = self.box.get("1.0", "end")
        link = vform.find_video_form(text) or (vform.LINK_RE.findall(text) or [None])[0]
        if not link:
            self.msg.configure(text="ไม่เจอลิงก์ Google Form ในข้อความนี้")
            return
        self.on_link(link)
        self.destroy()
