"""OH Video Submitter — gather the clips you posted in a Creator Program round
(YouTube long-form, YouTube Shorts, TikTok) and fill the monthly video submission form.

1. Pick the round (11th → 10th, Pacific Time)
2. ดึงคลิปทั้งหมด — YouTube from the API, TikTok from your profile page
3. Untick anything that shouldn't go in (UGC clips, re-uploads…)
4. เปิดฟอร์มและกรอกให้ — the form opens filled in; you check it and press Submit
   (Full Auto, off by default, does all of it and presses Submit when every check passes)
"""
import json
import os
import shutil
import sys
import traceback

APP_DIR_NAME = "OHVideoSubmitter"


def _fatal(exc_type, exc, tb):
    """pythonw has no console: write the error to a log and show it in a message box."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    log = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_DIR_NAME, "crash.log")
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass
    msg = f"OH Video Submitter มีปัญหา\n\n{exc_type.__name__}: {exc}\n\nรายละเอียดอยู่ที่\n{log}"
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "OH Video Submitter", 0x10)
    except Exception:
        sys.__stderr__ and sys.__stderr__.write(text)


sys.excepthook = _fatal
import datetime as dt  # noqa: E402
import threading
import time  # noqa: E402
import tkinter as tk  # noqa: E402
import webbrowser  # noqa: E402
from pathlib import Path  # noqa: E402
from tkinter import messagebox, ttk  # noqa: E402

import customtkinter as ctk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dialogs  # noqa: E402
import updater  # noqa: E402
import vform  # noqa: E402
from theme import *  # noqa: E402,F401,F403

APP_TITLE = "OH Video Submitter"
CHECK_TASK = "OH Video Submitter - check"
INSTANCE_PORT = 47340
APPDATA = Path(os.environ.get("APPDATA", Path.home()))
HOME = APPDATA / APP_DIR_NAME
SETTINGS = HOME / "settings.json"
ROUNDS = HOME / "rounds"
CCV_DIR = APPDATA / "MrSmitetyCCV"
PLAT_LABEL = {"tiktok": "TikTok", "yt_short": "YT Shorts", "yt_long": "YT Long-Form"}


def resource(rel):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(s):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- periods (Pacific Time)
def today_pt():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    except Exception:
        return dt.date.today()


def period_of(day, start_day=11):
    """Round that contains `day`: the 11th → the 10th of the next month."""
    if day.day >= start_day:
        s = day.replace(day=start_day)
    else:
        s = (day.replace(day=1) - dt.timedelta(days=1)).replace(day=start_day)
    nm = (s.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return s, nm.replace(day=start_day - 1)


def shift_period(period, months):
    s, _ = period
    m = s.month - 1 + months
    return period_of(dt.date(s.year + m // 12, m % 12 + 1, 11))


def last_completed_period():
    return period_of(period_of(today_pt())[0] - dt.timedelta(days=1))


def in_submit_window(period, days=6):
    """The form for a round is open for a few days after it ends (11th–15th PT).
    Autopilot never goes back to an older round."""
    return 0 < (today_pt() - period[1]).days <= days


def round_sent(period):
    try:
        f = ROUNDS / f"{dialogs.round_name(*period)}.json"
        return bool(json.loads(f.read_text(encoding="utf-8")).get("sent"))
    except Exception:
        return False


def default_period():
    """While the form window is open (11th–15th PT) show the round that just ended,
    unless you already pressed เริ่มเดือนใหม่ for it."""
    t = today_pt()
    last = last_completed_period()
    return last if 11 <= t.day <= 15 and not round_sent(last) else period_of(t)


# ---------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode("dark")
        self.title(f"{APP_TITLE}  {updater.APP_VERSION}")
        self.geometry("1180x820")
        self.minsize(1000, 700)
        try:
            ico = resource("assets/vsub.ico")
            if ico.exists() and sys.platform == "win32":
                self.iconbitmap(str(ico))
        except tk.TclError:
            pass
        install_edit_shortcuts(self)
        self.report_callback_exception = lambda *a: _fatal(*a)

        self.settings = load_settings()
        imported = 0
        if not SETTINGS.exists():
            imported = self.import_from_ccv()
        self.period = default_period()
        self.items, self.form_url = [], tk.StringVar()
        self._browser = self._yt = None
        self._busy = False
        self._auto_on = self.check_mode = False  # Full Auto running / opened by --check
        self._told, self._again_at, self.fetch_errors = None, 0, []

        self._build()
        self.load_round()
        self.status.set("นำเข้าการตั้งค่าจาก OH CCV Calculator แล้ว — เช็คชื่อช่อง TikTok ในหน้าตั้งค่า"
                        if imported else "พร้อม • กด ดึงคลิปทั้งหมด เพื่อเริ่ม")
        threading.Thread(target=updater.clean_old_temp, args=("assets/vsub.ico",), daemon=True).start()
        if self.settings.get("check_updates", True):
            self.after(2500, self.check_updates)
        self.after(5000, self._auto_tick)
        if not self.settings.get("setup_done") and (not self.settings.get("tiktok_user") or not self.client_file()):
            self.after(600, self.open_wizard)

    # ------------------------------------------------------------ layout
    def _card(self, parent, num, title, right=None):
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=4, border_width=1, border_color=LINE)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 6))
        ctk.CTkLabel(head, text=num, font=M(12), text_color=PINK).pack(side="left")
        ctk.CTkLabel(head, text=title, font=F(14, "bold"), text_color=TEXT).pack(side="left", padx=8)
        return card, head

    def _build(self):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(16, 8))
        try:
            from PIL import Image
            img = Image.open(resource("assets/vsub_logo_512.png"))
            ctk.CTkLabel(top, text="", image=ctk.CTkImage(img, size=(38, 38))).pack(side="left")
        except Exception:
            pass
        tb = ctk.CTkFrame(top, fg_color="transparent")
        tb.pack(side="left", padx=10)
        ctk.CTkLabel(tb, text="OH VIDEO SUBMITTER", font=M(18), text_color=TEAL, anchor="w").pack(anchor="w")
        ctk.CTkLabel(tb, text="ส่งคลิป YouTube / Shorts / TikTok ประจำเดือน • Once Human Creator Program",
                     font=F(11), text_color=MUTED, anchor="w").pack(anchor="w")
        dialogs._btn(top, "ตั้งค่า", lambda: dialogs.SettingsDialog(self), width=90).pack(side="right")

        self.status = tk.StringVar()
        bar = ctk.CTkFrame(self, fg_color=CARD2, corner_radius=0, height=30)
        bar.pack(fill="x", side="bottom")
        ctk.CTkLabel(bar, textvariable=self.status, font=F(11), text_color=MUTED, anchor="w").pack(
            fill="x", padx=20, pady=4)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        # ---- 01 round
        c1, h1 = self._card(body, "01", "รอบ")
        c1.pack(fill="x", pady=(0, 10))
        r = ctk.CTkFrame(c1, fg_color="transparent")
        r.pack(fill="x", padx=16, pady=(0, 12))
        dialogs._btn(r, "◀", lambda: self.move_round(-1), width=36).pack(side="left")
        self.round_lbl = ctk.CTkLabel(r, text="", font=M(15), text_color=TEXT, width=280)
        self.round_lbl.pack(side="left", padx=6)
        dialogs._btn(r, "▶", lambda: self.move_round(1), width=36).pack(side="left")
        self.round_note = ctk.CTkLabel(r, text="", font=F(11), text_color=MUTED, anchor="w")
        self.round_note.pack(side="left", padx=14)
        dialogs._btn(r, "+ เพิ่มลิงก์เอง", lambda: dialogs.AddLinksDialog(self), width=120).pack(side="right")
        self.tt_btn = dialogs._btn(r, "TikTok", lambda: self.fetch(("tiktok",)), width=80)
        self.tt_btn.pack(side="right", padx=6)
        self.yt_btn = dialogs._btn(r, "YouTube", lambda: self.fetch(("youtube",)), width=80)
        self.yt_btn.pack(side="right")
        self.all_btn = dialogs._btn(r, "ดึงคลิปทั้งหมด", lambda: self.fetch(), "teal", width=140)
        self.all_btn.pack(side="right", padx=6)

        # ---- 03 form (packed bottom first so the table takes the rest)
        c3, h3 = self._card(body, "03", "กรอกฟอร์ม")
        c3.pack(side="bottom", fill="x", pady=(10, 0))
        g = ctk.CTkFrame(c3, fg_color="transparent")
        g.pack(fill="x", padx=16, pady=(0, 6))
        ctk.CTkLabel(g, text="Discord username", font=F(12), text_color=MUTED).grid(row=0, column=0, sticky="w")
        self.discord = tk.StringVar(value=self.settings.get("discord", ""))
        dialogs._entry(g, self.discord, width=200).grid(row=1, column=0, sticky="w", padx=(0, 16))
        ctk.CTkLabel(g, text="Region", font=F(12), text_color=MUTED).grid(row=0, column=1, sticky="w")
        self.region = tk.StringVar(value=self.settings.get("region", "SEA"))
        ctk.CTkSegmentedButton(g, values=vform.REGIONS, variable=self.region, font=F(12),
                               selected_color=TEAL_D, selected_hover_color=TEAL_D, unselected_color=CARD2,
                               command=lambda _v: self.remember()).grid(row=1, column=1, sticky="w", padx=(0, 16))
        ctk.CTkLabel(g, text="Perm Items", font=F(12), text_color=MUTED).grid(row=0, column=2, sticky="w")
        self.perm = tk.StringVar(value=vform.PERM.get(self.settings.get("perm", "yes")))
        ctk.CTkOptionMenu(g, values=list(vform.PERM.values()), variable=self.perm, font=F(12),
                          fg_color=CARD2, button_color=LINE, button_hover_color=TEAL_D, corner_radius=3,
                          dropdown_font=F(12), width=250,
                          command=lambda _v: self.remember()).grid(row=1, column=2, sticky="w")
        u = ctk.CTkFrame(c3, fg_color="transparent")
        u.pack(fill="x", padx=16, pady=(6, 4))
        ctk.CTkLabel(u, text="ลิงก์ฟอร์ม", font=F(12), text_color=MUTED).pack(side="left")
        dialogs._entry(u, self.form_url).pack(side="left", fill="x", expand=True, padx=8)
        dialogs._btn(u, "วางประกาศ", lambda: dialogs.PasteDialog(self, self.set_form_url), width=100).pack(side="right")
        self.dc_btn = dialogs._btn(u, "ดึงจาก Discord", self.form_from_discord, width=120)
        self.dc_btn.pack(side="right", padx=6)
        f = ctk.CTkFrame(c3, fg_color="transparent")
        f.pack(fill="x", padx=16, pady=(6, 14))
        self.form_btn = dialogs._btn(f, "เปิดฟอร์มและกรอกให้", self.open_form, "pink", width=200, height=40)
        self.form_btn.pack(side="right")
        self.new_btn = dialogs._btn(f, "เริ่มเดือนใหม่", self.new_month, width=120, height=40)
        self.new_btn.pack(side="right", padx=(0, 8))
        ctk.CTkLabel(f, text="คัดลอกลิงก์:", font=F(12), text_color=MUTED).pack(side="left")
        for plat in ("tiktok", "yt_short", "yt_long"):
            dialogs._btn(f, PLAT_LABEL[plat], lambda p=plat: self.copy_links(p), width=110,
                         height=32).pack(side="left", padx=(6, 0))
        self.sent_lbl = ctk.CTkLabel(f, text="", font=F(12), text_color=GREEN)
        self.sent_lbl.pack(side="right", padx=14)

        # ---- 02 table
        c2, h2 = self._card(body, "02", "คลิปในรอบนี้")
        c2.pack(fill="both", expand=True)
        self.count_lbl = ctk.CTkLabel(h2, text="", font=F(12), text_color=MUTED)
        self.count_lbl.pack(side="right")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("V.Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                        rowheight=28, borderwidth=0, font=(FONT_NAME, 11))
        style.configure("V.Treeview.Heading", background=CARD2, foreground=MUTED, relief="flat",
                        font=(FONT_NAME, 10, "bold"))
        style.map("V.Treeview", background=[("selected", "#1F3B3A")], foreground=[("selected", TEXT)])
        wrap = ctk.CTkFrame(c2, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        cols = ("use", "plat", "date", "title", "link", "note")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", style="V.Treeview", selectmode="browse")
        for col, text, w, anchor, stretch in (("use", "ใช้", 46, "center", False),
                                               ("plat", "แพลตฟอร์ม", 135, "w", False),
                                               ("date", "วันที่ (PT)", 125, "w", False),
                                               ("title", "ชื่อคลิป", 300, "w", True),
                                               ("link", "ลิงก์", 330, "w", True),
                                               ("note", "หมายเหตุ", 170, "w", True)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anchor, stretch=stretch)
        sb = ctk.CTkScrollbar(wrap, command=self.tree.yview, button_color=LINE)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("off", foreground="#5C6470")
        self.tree.tag_configure("tiktok", foreground=TEXT)
        self.tree.bind("<Button-1>", self._click)
        self.tree.bind("<Double-1>", self._dbl)
        self.tree.bind("<Button-3>", self._menu)
        self.tree.bind("<Delete>", lambda e: self._remove_sel())
        ctk.CTkLabel(c2, text="คลิก ✓ = เอาออก/ใส่กลับ (เช่นคลิป UGC) • ดับเบิลคลิกแพลตฟอร์ม = สลับ Shorts/Long • คลิกขวา = เมนู",
                     font=F(11), text_color=MUTED, anchor="w").pack(fill="x", padx=16, pady=(0, 10))


    # ------------------------------------------------------------ round data
    def round_name(self):
        return dialogs.round_name(*self.period)

    def round_file(self):
        return ROUNDS / f"{self.round_name()}.json"

    def load_round(self):
        s, e = self.period
        self.round_lbl.configure(text=self.round_name())
        t = today_pt()
        state = "กำลังดำเนินอยู่" if s <= t <= e else ("จบแล้ว" if t > e else "ยังไม่เริ่ม")
        self.round_note.configure(text=f"คลิปที่ลง {s:%m/%d/%Y} – {e:%m/%d/%Y} เวลา PT • {state}")
        try:
            data = json.loads(self.round_file().read_text(encoding="utf-8"))
        except Exception:
            data = {}
        self.items = data.get("items", [])
        self.form_url.set(data.get("form_url", ""))
        self.round_meta = data
        self.refresh()

    def save_round(self):
        ROUNDS.mkdir(parents=True, exist_ok=True)
        data = dict(self.round_meta, items=self.items, form_url=self.form_url.get().strip())
        self.round_meta = data
        self.round_file().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    def new_month(self):
        """Mark this round as sent (autopilot won't redo it) and move to the next round.
        The round's list stays saved; ◀ brings it back."""
        if self._busy:
            return
        name = self.round_name()
        nxt = dialogs.round_name(*shift_period(self.period, 1))
        if not messagebox.askyesno(APP_TITLE, f"ส่งฟอร์มรอบ {name} เรียบร้อยแล้วใช่ไหม?\n\n"
                                              f"• บันทึกว่ารอบนี้ส่งแล้ว (Autopilot จะไม่ทำซ้ำ)\n"
                                              f"• ไปรอบใหม่ {nxt}\n\n"
                                              "รายการคลิปของรอบเดิมยังเก็บไว้ กด ◀ กลับไปดูหรือแก้ได้"):
            return
        self.round_meta["sent"] = dt.datetime.now().strftime("%d/%m %H:%M")
        self.save_round()
        done = self.settings.setdefault("autopilot_done", [])
        if name not in done:
            done.append(name)
        self.remember()
        self.period = shift_period(self.period, 1)
        self.load_round()
        self.status.set(f"เริ่มรอบใหม่ {nxt} แล้ว • รอบ {name} บันทึกว่าส่งแล้ว")

    def move_round(self, n):
        if self._busy:
            return
        self.save_round()
        self.period = shift_period(self.period, n)
        self.load_round()

    def merge(self, new, platforms):
        """Replace the fetched platforms' rows, keeping your ticks and hand-added links."""
        old = {(i["platform"] if i["platform"] == "tiktok" else "yt", i["id"]): i for i in self.items}
        keep = [i for i in self.items if i.get("manual") or
                (("tiktok" if i["platform"] == "tiktok" else "youtube") not in platforms)]
        keep_keys = {(i["platform"] if i["platform"] == "tiktok" else "yt", i["id"]) for i in keep}
        for it in new:
            k = (it["platform"] if it["platform"] == "tiktok" else "yt", it["id"])
            if k in keep_keys:
                continue
            prev = old.get(k)
            if prev:
                it["use"] = prev.get("use", it.get("use", True))
                if prev.get("platform_fixed"):
                    it["platform"], it["platform_fixed"] = prev["platform"], True
                if it.get("other_game") and prev.get("use", True) and not prev.get("other_game"):
                    it.update(use=True, note="")  # you ticked it before: keep it
                if prev.get("ugc"):
                    it["ugc"], it["note"] = True, "UGC — ไม่ส่ง"
            keep.append(it)
        keep.sort(key=lambda i: i.get("published", ""))
        self.items = keep
        self.save_round()
        self.refresh()

    def add_manual(self, items):
        have = {(i["platform"], i["id"]) for i in self.items}
        n = 0
        for it in items:
            if (it["platform"], it["id"]) in have:
                continue
            if it["platform"] == "tiktok":
                import browserctl
                t = browserctl.tiktok_time(it["id"])
                it["published"] = dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat() if t else ""
            it.update(use=True, manual=True, title=it.get("title", ""), note="เพิ่มเอง")
            self.items.append(it)
            n += 1
        self.items.sort(key=lambda i: i.get("published", ""))
        self.save_round()
        self.refresh()
        return n

    # ------------------------------------------------------------ table
    def _date_pt(self, iso):
        if not iso:
            return "—"
        try:
            from zoneinfo import ZoneInfo
            return dt.datetime.fromisoformat(iso).astimezone(ZoneInfo("America/Los_Angeles")).strftime("%d %b %Y")
        except Exception:
            return iso[:10]

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        s, e = self.period
        counts = {"tiktok": 0, "yt_short": 0, "yt_long": 0}
        for idx, it in enumerate(self.items):
            use = it.get("use", True)
            note = it.get("note", "")
            if it.get("published"):
                d = self._date_pt_date(it["published"])
                if d and not (s <= d <= e):
                    note = (note + " • " if note else "") + "นอกช่วงเวลา"
            if use:
                counts[it["platform"]] += 1
            self.tree.insert("", "end", iid=str(idx), tags=() if use else ("off",),
                             values=("✓" if use else "—", PLAT_LABEL[it["platform"]],
                                     self._date_pt(it.get("published")), it.get("title") or "",
                                     vform.link_for(self._with_user(it)), note))
        self.count_lbl.configure(text=f"TikTok {counts['tiktok']}  •  Shorts {counts['yt_short']}  •  "
                                      f"Long-Form {counts['yt_long']}  —  จะส่ง {sum(counts.values())} คลิป")
        sent, opened = self.round_meta.get("sent"), self.round_meta.get("form_opened")
        self.sent_lbl.configure(text=f"ส่งรอบนี้แล้ว ✓ {sent}" if sent else
                                f"เปิดฟอร์มกรอกแล้ว {opened}" if opened else "")

    def _date_pt_date(self, iso):
        try:
            from zoneinfo import ZoneInfo
            return dt.datetime.fromisoformat(iso).astimezone(ZoneInfo("America/Los_Angeles")).date()
        except Exception:
            return None

    def _with_user(self, it):
        if it["platform"] == "tiktok" and not it.get("user"):
            return dict(it, user=self.settings.get("tiktok_user", ""))
        return it

    def _row(self, event):
        iid = self.tree.identify_row(event.y)
        return (int(iid), self.tree.identify_column(event.x)) if iid else (None, None)

    def _click(self, event):
        idx, col = self._row(event)
        if idx is not None and col == "#1":
            it = self.items[idx]
            it["use"] = not it.get("use", True)
            self.save_round()
            self.refresh()
            self.tree.selection_set(str(idx))
            return "break"

    def _dbl(self, event):
        idx, col = self._row(event)
        if idx is None:
            return
        if col == "#2":
            self._swap(idx)
        elif col in ("#4", "#5"):
            webbrowser.open(vform.link_for(self._with_user(self.items[idx])))

    def _swap(self, idx):
        it = self.items[idx]
        if it["platform"] == "tiktok":
            return
        it["platform"] = "yt_short" if it["platform"] == "yt_long" else "yt_long"
        it["platform_fixed"] = True
        self.save_round()
        self.refresh()

    def _menu(self, event):
        idx, _ = self._row(event)
        if idx is None:
            return
        self.tree.selection_set(str(idx))
        it = self.items[idx]
        link = vform.link_for(self._with_user(it))
        m = tk.Menu(self, tearoff=0, bg=CARD2, fg=TEXT, activebackground=TEAL_D, activeforeground=BG, bd=0)
        m.add_command(label="เปิดลิงก์", command=lambda: webbrowser.open(link))
        m.add_command(label="คัดลอกลิงก์", command=lambda: self._clip(link, "คัดลอกลิงก์แล้ว"))
        if it["platform"] != "tiktok":
            m.add_command(label="สลับ Shorts / Long-Form", command=lambda: self._swap(idx))
        m.add_separator()
        m.add_command(label="เอากลับมาส่ง" if it.get("ugc") else "เป็นคลิป UGC (ไม่ส่ง)",
                      command=lambda: self._ugc(idx))
        if it.get("manual"):
            m.add_command(label="ลบลิงก์นี้", command=self._remove_sel)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _ugc(self, idx):
        it = self.items[idx]
        if it.get("ugc"):
            it.update(ugc=False, use=True, note="")
        else:
            it.update(ugc=True, use=False, note="UGC — ไม่ส่ง")
        self.save_round()
        self.refresh()

    def _remove_sel(self):
        sel = self.tree.selection()
        if sel and self.items[int(sel[0])].get("manual"):
            del self.items[int(sel[0])]
            self.save_round()
            self.refresh()

    def _clip(self, text, msg):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.set(msg)

    def copy_links(self, plat):
        items = [self._with_user(i) for i in self.items]
        self._clip(vform.links_text(items, plat), f"คัดลอกลิงก์ {PLAT_LABEL[plat]} แล้ว — วางในช่องของฟอร์มได้เลย")

    def open_wizard(self):
        import wizard
        if getattr(self, "_wizard", None) is not None and self._wizard.winfo_exists():
            self._wizard.lift()
            return
        self._wizard = wizard.SetupWizard(self)

    # ------------------------------------------------------------ services
    def ccv_dir(self):
        return CCV_DIR

    def client_file(self):
        p = HOME / "client_secret.json"
        return p if p.exists() else None

    def set_client_file(self, f):
        try:
            data = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if "installed" not in data:
            messagebox.showerror(APP_TITLE, "ไฟล์นี้ไม่ใช่ OAuth client แบบ Desktop app\n(ต้องมีคำว่า \"installed\" อยู่ข้างใน)")
            return False
        HOME.mkdir(parents=True, exist_ok=True)
        (HOME / "client_secret.json").write_text(Path(f).read_text(encoding="utf-8"), encoding="utf-8")
        self._yt = None
        return True

    def youtube(self):
        if self._yt is None:
            cf = self.client_file()
            if not cf:
                return None
            import ytvideos
            self._yt = ytvideos.YouTube(cf, HOME / "yt_token.json")
        return self._yt

    def browser(self):
        if self._browser is None:
            import browserctl
            share = self.settings.get("share_ccv_browser", True) and CCV_DIR.exists()
            root = CCV_DIR / "browser" if share else HOME / "browser"
            self._browser = browserctl.Browser(root, self.settings.get("browser", "brave"))
        return self._browser

    def reset_browser(self):
        b = self._browser
        if b is not None and b._inst is not None and b._inst.alive():
            return  # keep the open window; new choice applies next time
        self._browser = None

    def browser_login(self):
        def work():
            try:
                self.browser().login(["https://accounts.google.com/", "https://www.tiktok.com/login"],
                                     on_status=lambda m: self.after(0, self.status.set, m))
                self.after(0, self.status.set, "บันทึกการล็อกอินในเบราว์เซอร์แล้ว")
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: messagebox.showerror(APP_TITLE, msg))
        threading.Thread(target=work, daemon=True).start()

    def import_from_ccv(self, force=False):
        """First start: take the Google sign-in, Discord bot, browser and form details
        you already set up in OH CCV Calculator."""
        if not CCV_DIR.exists():
            return 0
        n = 0
        HOME.mkdir(parents=True, exist_ok=True)
        for name in ("client_secret.json", "yt_token.json"):
            src = CCV_DIR / name
            if src.exists() and (force or not (HOME / name).exists()):
                shutil.copyfile(src, HOME / name)
                n += 1
        try:
            ccv = json.loads((CCV_DIR / "settings.json").read_text(encoding="utf-8"))
        except Exception:
            ccv = {}
        reg = str(ccv.get("region", "SEA"))
        region = "region II" if reg.startswith("Ⅱ") else "region I" if reg.startswith("Ⅰ") else "SEA"
        take = {"discord": ccv.get("discord"), "feed_token": ccv.get("feed_token"),
                "feed_name": ccv.get("feed_name"), "feed_expires": ccv.get("feed_expires"),
                "browser": ccv.get("studio_browser"),
                "rank": ccv.get("rank"), "region": region}
        for k, v in take.items():
            if v and (force or not self.settings.get(k)):
                self.settings[k] = v
                n += 1
        self._yt = None
        save_settings(self.settings)
        if hasattr(self, "discord"):
            self.discord.set(self.settings.get("discord", ""))
            self.region.set(self.settings.get("region", "SEA"))
        return n

    def remember(self):
        perm = next((k for k, v in vform.PERM.items() if v == self.perm.get()), "yes")
        self.settings.update(discord=self.discord.get().strip(), region=self.region.get(), perm=perm)
        save_settings(self.settings)

    # ------------------------------------------------------------ fetching
    def _set_busy(self, busy, text=None):
        self._busy = busy
        for b in (self.all_btn, self.yt_btn, self.tt_btn, self.form_btn, self.dc_btn, self.new_btn):
            b.configure(state="disabled" if busy else "normal")
        self.all_btn.configure(text=text if busy and text else "ดึงคลิปทั้งหมด")

    def fetch(self, which=("youtube", "tiktok"), auto=False, on_done=None):
        if self._busy:
            return
        y = self.youtube() if "youtube" in which else None
        tt = self.settings.get("tiktok_user", "")
        if "youtube" in which and y is None:
            if auto:
                which = tuple(w for w in which if w != "youtube")
            else:
                messagebox.showinfo(APP_TITLE, "ต้องเลือกไฟล์ client_secret.json และล็อกอิน YouTube ก่อน (หน้าตั้งค่า)")
                dialogs.SettingsDialog(self)
                return
        if "tiktok" in which and not tt:
            if auto:
                which = tuple(w for w in which if w != "tiktok")
            else:
                messagebox.showinfo(APP_TITLE, "ใส่ชื่อช่อง TikTok ในหน้าตั้งค่าก่อนครับ")
                dialogs.SettingsDialog(self)
                return
        if not which:
            return
        self._set_busy(True, "กำลังดึง…")
        s, e = self.period
        say = lambda m: self.after(0, self.status.set, m)

        def work():
            errors, got = [], {}
            if "youtube" in which:
                try:
                    say("ดึงคลิปจาก YouTube…")
                    vids = y.uploads(s, e, on_status=say)
                    if vids and self.settings.get("game_filter", True):
                        say("เช็ค Game title ของคลิป…")
                        games = vform.yt_game_titles([v["id"] for v in vids])
                        for v in vids:
                            v["game"], v["page_read"] = games.get(v["id"], (None, False))
                    got["youtube"] = vids
                except Exception as ex:
                    import ytvideos
                    errors.append("YouTube: " + ytvideos.api_problem(ex)[0])
            if "tiktok" in which:
                try:
                    got["tiktok"] = self._tiktok(tt, s, e, say)
                except Exception as ex:
                    errors.append("TikTok: " + str(ex).splitlines()[0][:120])
            self.after(0, lambda: self._fetched(got, errors, auto, on_done))
        threading.Thread(target=work, daemon=True).start()

    def _tiktok(self, user, s, e, say):
        import browserctl
        import ytvideos
        a, b = ytvideos.period_bounds_utc(s, e)
        say("เปิดหน้า TikTok ในเบราว์เซอร์…")
        posts = self.browser().tiktok_posts(user, a.timestamp(), on_status=say)
        out = []
        for pid, (kind, caption) in posts.items():
            t = browserctl.tiktok_time(pid)
            if not (a.timestamp() <= t < b.timestamp()):
                continue
            out.append({"platform": "tiktok", "id": pid, "kind": kind, "user": user.lstrip("@"),
                        "published": dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(),
                        "title": caption or ("(โพสต์รูป)" if kind == "photo" else ""), "use": True, "note": "",
                        "text": caption})
        return out

    def game_filter(self, new):
        """Clips of other games come in unticked, so they don't go in the form.
        A clip with no text to judge stays ticked."""
        if not self.settings.get("game_filter", True):
            for it in new:
                it.pop("text", None)
                it.pop("page_read", None)
            return 0
        kw = self.settings.get("game_keywords", vform.DEFAULT_GAME_KEYWORDS)
        n = 0
        for it in new:
            game, read = it.get("game"), it.pop("page_read", True)
            if vform.judge_game(game, read, it.pop("text", ""), kw) is False:
                why = f"Game title: {game}" if game else "ไม่มีชื่อเกมในคลิป"
                it.update(use=False, other_game=True, note=f"ไม่ใช่ Once Human? ({why}) — คลิก ✓ ถ้าจะส่ง")
                n += 1
        return n

    def _fetched(self, got, errors, auto, on_done):
        self.fetch_errors = errors
        skipped = sum(self.game_filter(new) for new in got.values())
        for plat, new in got.items():
            self.merge(new, (plat,))
        self._set_busy(False)
        parts = [f"{'YouTube' if k == 'youtube' else 'TikTok'} {len(v)} คลิป" for k, v in got.items()]
        msg = ("ดึงแล้ว: " + " • ".join(parts)) if parts else ""
        if skipped:
            msg += f" • ไม่ติ๊กให้ {skipped} คลิปที่ไม่ใช่ Once Human"
        if errors:
            msg = (msg + "  |  " if msg else "") + "ไม่สำเร็จ — " + " / ".join(errors)
            if not auto:
                messagebox.showwarning(APP_TITLE, "\n".join(errors))
        self.status.set(msg or "ไม่มีอะไรให้ดึง")
        if on_done:
            on_done(bool(got))

    # ------------------------------------------------------------ form
    def set_form_url(self, link):
        self.form_url.set(link)
        self.save_round()
        self.status.set("ได้ลิงก์ฟอร์มแล้ว")

    def form_from_discord(self, then=None, quiet=False):
        import formfeed
        st = self.settings
        if not st.get("feed_token"):
            if not quiet:
                messagebox.showinfo(APP_TITLE, "ยังไม่ได้ล็อกอิน Discord (ตั้งค่า → Discord) — หรือกด วางประกาศ แล้ววางข้อความแทน")
            if then:
                then(False)
            return
        self.status.set("ดึงประกาศจาก Discord…")
        rank = st.get("rank", "Gold")

        def work():
            try:
                link, ts = formfeed.latest(st, lambda t: vform.find_video_form(t, rank))
                err = None
            except formfeed.NeedLogin as ex:
                for k in ("feed_token", "feed_name", "feed_expires"):
                    st.pop(k, None)
                self.after(0, self.remember)
                link, err = None, f"{ex} — ล็อกอิน Discord ใหม่ในหน้าตั้งค่า"
            except Exception as ex:
                link, err = None, str(ex)
            self.after(0, lambda: self._got_form(link, err, then, quiet))
        threading.Thread(target=work, daemon=True).start()

    def _got_form(self, link, err, then, quiet):
        if link:
            self.set_form_url(link)
        else:
            msg = err or "ยังไม่เจอประกาศที่มีลิงก์ฟอร์มส่งคลิป"
            self.status.set(f"Discord: {msg}")
            if not quiet:
                messagebox.showinfo(APP_TITLE, f"{msg}\nถ้ามีประกาศแล้ว กด วางประกาศ แล้ววางข้อความแทนได้")
        if then:
            then(bool(link))

    def open_form(self, auto=False, submit=False):
        url = self.form_url.get().strip()
        if not url.startswith(("https://forms.gle/", "https://docs.google.com/forms/")):
            if not auto:
                messagebox.showinfo(APP_TITLE, "ใส่ลิงก์ Google Form ก่อน (กด ดึงจาก Discord หรือ วางประกาศ)")
            return
        self.remember()
        if not self.discord.get().strip() and not auto:
            if not messagebox.askyesno(APP_TITLE, "ยังไม่ได้ใส่ Discord username จะเปิดฟอร์มต่อเลยไหม?"):
                return
        items = [self._with_user(i) for i in self.items]
        ans = vform.build_answers(items, self.discord.get(), self.region.get(),
                                  next((k for k, v in vform.PERM.items() if v == self.perm.get()), "yes"))
        self._set_busy(True, "เปิดฟอร์ม…")
        say = lambda m: self.after(0, self.status.set, m)
        period = self.period
        full = self._send_plan(period, items, ans) if submit else None

        def work():
            try:
                res = self.browser().open_form(url, lambda q: vform.match(q, ans), on_status=say, auto=full)
                if submit:
                    self.after(0, lambda: (self._set_busy(False), self._auto_end(period, res["state"], res["reasons"], res)))
                else:
                    self.after(0, lambda: self._form_done(res, period))
            except Exception as ex:
                err = str(ex)
                if submit:
                    self.after(0, lambda: (self._set_busy(False), self._auto_end(period, "retry", [err])))
                    return
                self.after(0, lambda: (self._set_busy(False), self.status.set(f"เปิดฟอร์มไม่สำเร็จ: {err}"),
                                       None if auto else messagebox.showerror(APP_TITLE, err)))
        threading.Thread(target=work, daemon=True).start()

    def _form_done(self, res, period):
        self._set_busy(False)
        if period == self.period:
            self.round_meta["form_opened"] = dt.datetime.now().strftime("%d/%m %H:%M")
            self.save_round()
            self.refresh()
        msg = ("กรอกหน้า Edit your response ให้แล้ว " if res["editing"] else "กรอกฟอร์มให้แล้ว ") + \
              f"{res['n']} ช่อง — ตรวจในเบราว์เซอร์แล้วกด Submit เอง"
        if res["missed"]:
            msg += "  •  ช่องที่ต้องกรอกเอง: " + ", ".join(m[:30] for m in res["missed"])
        import gform
        found = gform.periods(res.get("text") or res.get("desc", ""))
        if found and self.period not in found:
            msg += f"  •  ⚠ ฟอร์มนี้เป็นรอบ {dialogs.round_name(*found[0])} ไม่ตรงกับรอบที่เลือก"
        title = (res.get("title") or "").lower()
        if title and "video" not in title and "content" not in title:
            msg += "  •  ⚠ ชื่อฟอร์มไม่ใช่ฟอร์มส่งคลิป เช็คลิงก์อีกครั้ง"
        self.status.set(msg)

    # ------------------------------------------------------------ Full Auto (sends the form too)
    def ask_full_auto(self, parent):
        """The question shown before Full Auto is switched on, with what it will answer for you."""
        import autoui
        self.remember()
        st = self.settings
        if not st.get("discord"):
            messagebox.showinfo("Full Auto", "ใส่ Discord username ก่อนครับ (ช่อง 03 ในหน้าหลัก)", parent=parent)
            return False
        return autoui.ask(parent, [f"Discord username: {st['discord']}", f"Region: {st.get('region', 'SEA')}",
                                   f"Perm Items: {vform.PERM.get(st.get('perm', 'yes'))}",
                                   "ลิงก์คลิปทุกอันที่ติ๊ก ✓ อยู่ (คลิป UGC ต้องคลิกขวาเอาออกก่อนรอบจบ)"])

    def _round_state(self, period):
        try:
            return json.loads((ROUNDS / f"{dialogs.round_name(*period)}.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _note_round(self, period, **kw):
        """Write something down in the round's file (None removes it). Safe from any thread."""
        if period == self.period:
            data = self.round_meta
        else:
            data = self._round_state(period)
        for k, v in kw.items():
            if v is None:
                data.pop(k, None)
            else:
                data[k] = v
        ROUNDS.mkdir(parents=True, exist_ok=True)
        (ROUNDS / f"{dialogs.round_name(*period)}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    def _handled(self, link):
        """The quiet check doesn't come back to this link."""
        handled = self.settings.setdefault("feed_handled", [])
        if link and link not in handled:
            handled.append(link)
            del handled[:-24]
            self.remember()

    def full_auto(self, period, link=None):
        """Form link → clips → fill in → check → send. When something isn't ready yet
        (no announcement, no network) it leaves the round alone and tries again later."""
        if self._busy or self._auto_on:
            return
        self._auto_on = True
        if period == self.period:
            self.save_round()
        link = link or self._round_state(period).get("form_url")
        if link:
            return self._auto_clips(period, link)
        self.status.set("Full Auto: รอประกาศฟอร์มใน Discord…")
        st = dict(self.settings)

        def work():
            import formfeed
            found, why = None, "ยังไม่มีประกาศฟอร์มของรอบนี้"
            try:
                found, _ = formfeed.latest(st, lambda t: vform.find_video_form(t, st.get("rank", "Gold")))
            except formfeed.NeedLogin:
                why = "ยังไม่ได้ล็อกอิน Discord โปรแกรมเลยหาลิงก์ฟอร์มเองไม่ได้ (ตั้งค่า → Discord)"
            except Exception as ex:
                why = f"เช็คประกาศใน Discord ไม่ได้: {ex}"
            if found in st.get("feed_handled", []):
                found = None  # last month's announcement
            self.after(0, lambda: self._auto_clips(period, found) if found else self._auto_end(period, "wait", [why]))
        threading.Thread(target=work, daemon=True).start()

    def _auto_clips(self, period, link):
        if self._busy:  # you started something meanwhile
            self._auto_on = False
            return
        if period != self.period:
            self.save_round()
            self.period = period
            self.load_round()
        self.form_url.set(link)
        self.save_round()
        if not self.client_file() and not self.settings.get("tiktok_user"):
            return self._auto_end(period, "held", ["ยังไม่ได้เชื่อม YouTube หรือใส่ชื่อช่อง TikTok (หน้าตั้งค่า)"])
        self.status.set(f"Full Auto: กำลังดึงคลิปรอบ {dialogs.round_name(*period)}…")
        self.browser().wait = 20 * 60
        self.fetch(auto=True, on_done=lambda ok: self._auto_form(period))

    def _auto_form(self, period):
        if self.fetch_errors:  # never send half of the clips
            return self._auto_end(period, "retry", ["ดึงคลิปไม่ครบ — " + " / ".join(self.fetch_errors)])
        used = [i for i in self.items if i.get("use", True)]
        s, e = period
        stop = []
        if not used:
            stop.append("ไม่มีคลิป Once Human ในรอบนี้")
        if not self.discord.get().strip():
            stop.append("ยังไม่ได้ใส่ Discord username")
        late = [i for i in used if i.get("published") and not (s <= (self._date_pt_date(i["published"]) or s) <= e)]
        if late:
            stop.append(f"มีคลิปที่ลงนอกช่วงของรอบ {len(late)} คลิป")
        if stop:
            return self._auto_end(period, "held", stop)
        self.open_form(auto=True, submit=True)

    def _send_plan(self, period, items, ans):
        """What gform needs to send the form by itself."""
        import autoui
        name = dialogs.round_name(*period)
        used = [i for i in items if i.get("use", True)]
        n = {p: sum(1 for i in used if i["platform"] == p) for p in vform.PLATFORMS}
        listing = [f"{PLAT_LABEL[i['platform']]}  {i.get('title') or vform.link_for(i)}" for i in used]

        def approve(info, params):
            lines = [f"ส่งคลิปรอบ {name}",
                     f"TikTok {n['tiktok']}  •  Shorts {n['yt_short']}  •  Long-Form {n['yt_long']}",
                     f"Discord {ans['discord']}  •  Region {ans['region']}" +
                     (f"  •  {info['email']}" if info.get("email") else ""),
                     "มีคลิป UGC ปนอยู่ไหม? ถ้ามี กดหยุดก่อน"]
            return autoui.approve(self, "Full Auto • OH Video Submitter", lines, listing)
        return {"period": period, "must": vform.MUST, "allow": not self._round_state(period).get("sending"),
                "approve": approve, "proof": str(HOME / "sent" / name),
                "before_send": lambda: self._note_round(period, sending=dt.datetime.now().isoformat(timespec="seconds"))}

    def _auto_end(self, period, state, reasons, res=None):
        """Finish a Full Auto run: remember what happened and tell you when you need to know."""
        import autoui
        self._auto_on = False
        if self._browser is not None:
            self._browser.wait = 0
        res = res or {}
        name = dialogs.round_name(*period)
        link = self._round_state(period).get("form_url") or ""
        now = dt.datetime.now().strftime("%d/%m %H:%M")
        why = " / ".join(reasons)
        over = state in ("sent", "already", "held", "unknown")
        if over:
            done = self.settings.setdefault("autopilot_done", [])
            if name not in done:
                done.append(name)
        if over or state in ("wrong_round", "closed"):
            self._handled(link)
        if state in ("sent", "already"):
            self._note_round(period, sent=now, sending=None, edit_url=res.get("edit_url"), proof=res.get("proof") or None)
        elif state == "held":
            self._note_round(period, form_opened=now if res else None)
        elif state in ("wrong_round", "closed"):  # last month's form: keep looking for the new one
            if period == self.period:
                self.form_url.set("")
            self._note_round(period, form_url=None)
        self.remember()
        if period == self.period:
            self.refresh()
        try:
            with open(HOME / "check.log", "a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} full auto {name}: {state} {why}\n")
        except OSError:
            pass

        title = "Full Auto • OH Video Submitter"
        show = lambda head, lines, ok=None: autoui.Result(self, title, head, lines, ok, res.get("proof") or (),
                                                          res.get("edit_url"))
        if state == "sent":
            self.status.set(f"Full Auto: ส่งฟอร์มรอบ {name} แล้ว ✓")
            extra = ["ช่องที่ไม่ได้กรอก (ไม่บังคับ): " + ", ".join(m.strip()[:40] for m in res["missed"])] if res.get("missed") else []
            return show("ส่งฟอร์มคลิปแล้ว", [f"รอบ {name}", "จะมีอีเมลยืนยันจาก Google Forms ส่งไปด้วย",
                                          "ถ้าอยากแก้ กด แก้คำตอบ ได้จนกว่าฟอร์มจะปิดรับ"] + extra, True)
        if state == "already":
            self.status.set(f"Full Auto: รอบ {name} ส่งไปก่อนแล้ว ไม่ส่งซ้ำ")
            return show("รอบนี้ส่งไปก่อนแล้ว", [f"รอบ {name}", "โปรแกรมไม่ได้ส่งทับให้"])
        if state == "held":
            self.status.set(f"Full Auto: ยังไม่ได้ส่งรอบ {name} — {why}")
            tail = "กรอกรอไว้ในเบราว์เซอร์แล้ว ตรวจแล้วกดส่งเองได้เลย" if res else "แก้แล้วกด เปิดฟอร์มและกรอกให้ ในโปรแกรม"
            return show("ยังไม่ได้ส่งฟอร์ม รอคุณตรวจ", [f"รอบ {name}"] + ["• " + r for r in reasons] + [tail], False)
        if state == "unknown":
            self.status.set(f"Full Auto: ไม่แน่ใจว่าส่งรอบ {name} สำเร็จไหม — ตรวจในเบราว์เซอร์")
            return show("ไม่แน่ใจว่าส่งสำเร็จไหม", [f"รอบ {name}"] + ["• " + r for r in reasons] +
                        ["เช็คว่ามีอีเมลยืนยันจาก Google Forms ไหม ถ้าไม่มี เปิดฟอร์มแล้วส่งเอง", "โปรแกรมจะไม่กดซ้ำให้"], False)

        # not this time: try again at the next check
        if state == "retry":  # it opened browser windows: not every 30 minutes
            self._again_at = time.time() + 2 * 3600
        self.status.set(f"Full Auto: {why} — จะลองใหม่เอง")
        ending = (today_pt() - period[1]).days >= 4  # the form closes on the 15th PT
        key = f"{name}|{state}|{today_pt() if ending else ''}"
        if (ending or state == "retry" or (state == "wait" and not self.settings.get("feed_token"))) and key != self._told:
            self._told = key
            return show("ใกล้ปิดรับฟอร์มแล้ว ยังไม่ได้ส่ง" if ending else "ยังส่งฟอร์มไม่ได้",
                        [f"รอบ {name}"] + ["• " + r for r in reasons] + ["โปรแกรมจะลองใหม่เองในรอบเช็คถัดไป"], False)
        if res.get("unsure") and key != self._told:
            self._told = key
            return show("เช็คฟอร์มให้หน่อย", [f"รอบ {name}"] + ["• " + r for r in reasons] +
                        ["ถ้ารอบนี้คุณส่งเองแล้ว กด เริ่มเดือนใหม่ ในโปรแกรม"], False)
        if self.check_mode:  # opened by the quiet check and there is nothing to do yet
            self.after(500, self.destroy)

    # ------------------------------------------------------------ autopilot
    def mark_current_period_done(self):
        """Switching autopilot on doesn't redo the round that already ended."""
        done = self.settings.setdefault("autopilot_done", [])
        name = dialogs.round_name(*last_completed_period())
        if name not in done:
            done.append(name)

    def _auto_tick(self):
        try:
            if self.settings.get("autopilot") and not self._busy:
                period = last_completed_period()
                name = dialogs.round_name(*period)
                done = self.settings.setdefault("autopilot_done", [])
                if name not in done and in_submit_window(period):
                    if not self.settings.get("autopilot_submit"):
                        self.run_autopilot(period)
                    elif not round_sent(period) and time.time() >= self._again_at:
                        self.full_auto(period)
        finally:
            self.after(30 * 60 * 1000, self._auto_tick)

    def run_autopilot(self, period, link=None):
        if self.settings.get("autopilot_submit"):
            return self.full_auto(period, link)
        name = dialogs.round_name(*period)
        self.save_round()
        self.period = period
        self.load_round()
        if link:  # found by the quiet check (--check)
            self.form_url.set(link)
            self.save_round()
        self.status.set(f"Autopilot: รอบ {name} จบแล้ว กำลังดึงคลิป…")

        def after_fetch(ok):
            if not ok:
                return  # try again at the next check
            self.settings.setdefault("autopilot_done", []).append(name)
            self.remember()
            if not self.settings.get("autopilot_open_form", True):
                self._notify(f"Autopilot: ดึงคลิปรอบ {name} แล้ว — ตรวจแล้วกด เปิดฟอร์มและกรอกให้")
                return

            def after_link(found):
                url = self.form_url.get().strip()
                if url:
                    handled = self.settings.setdefault("feed_handled", [])
                    if url not in handled:
                        handled.append(url)
                        del handled[:-24]
                        self.remember()
                    self.open_form(auto=True)
                    self._notify(f"Autopilot: เปิดฟอร์มรอบ {name} กรอกให้แล้ว — ตรวจแล้วกด Submit")
                else:
                    self._notify(f"Autopilot: ดึงคลิปรอบ {name} แล้ว แต่ยังไม่เจอลิงก์ฟอร์มใน Discord")
            if self.form_url.get().strip():
                after_link(True)
            else:
                self.form_from_discord(then=after_link, quiet=True)
        self.fetch(auto=True, on_done=after_fetch)

    def _notify(self, msg):
        self.status.set(msg)
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(800, lambda: self.attributes("-topmost", False))
        except tk.TclError:
            pass

    # ------------------------------------------------------------ startup with Windows
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    RUN_NAME = "OH Video Submitter"

    def _startup_cmd(self):
        import checkloop
        exe, args = checkloop.launch_cmd(__file__)
        return f'"{exe}" {args} --check'.replace("  ", " ")

    def startup_value(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                return winreg.QueryValueEx(k, self.RUN_NAME)[0]
        except OSError:
            return None

    def migrate_startup(self):
        """Older versions started minimized with Windows; now they start in quiet check mode."""
        v = self.startup_value() if sys.platform == "win32" else None
        if v and v != self._startup_cmd():
            self.set_startup(True)

    def startup_enabled(self):
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, self.RUN_NAME)
            return True
        except OSError:
            return False

    def set_startup(self, on):
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, self.RUN_NAME, 0, winreg.REG_SZ, self._startup_cmd())
                else:
                    try:
                        winreg.DeleteValue(k, self.RUN_NAME)
                    except OSError:
                        pass
            import checkloop
            threading.Thread(target=(lambda: checkloop.schedule_next(CHECK_TASK, __file__)) if on else
                             (lambda: checkloop.unschedule(CHECK_TASK)), daemon=True).start()
            return True
        except OSError:
            return False

    # ------------------------------------------------------------ updates
    def check_updates(self, manual=False):
        def work():
            try:
                info = updater.check_latest()
            except Exception as e:
                if manual:
                    msg = str(e)
                    self.after(0, lambda: messagebox.showwarning(APP_TITLE, f"เช็คอัปเดตไม่ได้: {msg}"))
                return
            if info is None:
                if manual:
                    self.after(0, lambda: messagebox.showinfo(APP_TITLE, f"ใช้เวอร์ชันล่าสุดอยู่แล้ว ({updater.APP_VERSION})"))
                return
            if not manual and self.settings.get("skip_version") == info["version"]:
                return
            self.after(0, lambda: dialogs.UpdateDialog(self, info))
        threading.Thread(target=work, daemon=True).start()

    def destroy(self):
        try:
            self.save_round()
        except Exception:
            pass
        super().destroy()


def run_check():
    """--check: a quiet look for a new form announcement. Returns (period, link) when
    there is work to do, else None (the program then exits)."""
    import checkloop
    st = load_settings()
    log = checkloop.log_to(HOME / "check.log")
    if not st.get("autopilot"):
        log("autopilot is off → exit")
        return None
    checkloop.schedule_next(CHECK_TASK, __file__)
    period = last_completed_period()
    name = dialogs.round_name(*period)
    if name in st.get("autopilot_done", []) or round_sent(period) or not in_submit_window(period):
        log(f"{name} done or outside the submission days → exit, next check in {checkloop.EVERY_HOURS} h")
        return None
    rank = st.get("rank", "Gold")
    state, link = checkloop.wait_for_alert(st, lambda t: vform.find_video_form(t, rank), log=log)
    if state == "none" and st.get("autopilot_submit") and (today_pt() - period[1]).days >= 4:
        log(f"{name}: not sent yet and the form closes soon → open and say so")
        return period, None
    if state == "none":
        log(f"no new announcement → exit, next check in {checkloop.EVERY_HOURS} h")
        return None
    log(f"{name}: {'new announcement ' + link if link else 'not signed in to Discord, round ended'} → run")
    return period, link


if __name__ == "__main__":
    import checkloop
    if "--check" in sys.argv:
        if not checkloop.hold_instance(INSTANCE_PORT):
            sys.exit(0)  # already open: that copy checks by itself
        job = run_check()
        if not job:
            sys.exit(0)
        app = App()
        app.check_mode = True
        app.iconify()
        app.after(1500, lambda: app.run_autopilot(*job))
    else:
        checkloop.hold_instance(INSTANCE_PORT)
        app = App()
        if "--minimized" in sys.argv:
            app.after(200, app.iconify)
    app.after(3000, app.migrate_startup)
    app.mainloop()
