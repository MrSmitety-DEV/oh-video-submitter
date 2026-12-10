"""First-run setup wizard: walks a new user through everything, does what it can by itself."""
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import vform
from theme import BG, CARD, CARD2, F, GREEN, LINE, M, MUTED, PINK, PINK_D, TEAL, TEAL_D, TEXT

GC = "https://console.cloud.google.com"
LINKS = {
    "project": f"{GC}/projectcreate",
    "youtube": f"{GC}/apis/library/youtube.googleapis.com",
    "branding": f"{GC}/auth/branding",
    "audience": f"{GC}/auth/audience",
    "client": f"{GC}/auth/clients/create",
}


def _btn(parent, text, cmd, kind="ghost", **kw):
    style = {"ghost": dict(fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT),
             "pink": dict(fg_color=PINK, hover_color=PINK_D, text_color=TEXT),
             "teal": dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG),
             "link": dict(fg_color="transparent", hover_color=CARD2, border_width=1, border_color=TEAL_D,
                          text_color=TEAL)}[kind]
    kw.setdefault("height", 32)
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3,
                         font=F(12, "normal" if kind == "ghost" else "bold"), **style, **kw)


def _entry(parent, var, **kw):
    return ctk.CTkEntry(parent, textvariable=var, fg_color=CARD2, border_color=LINE, border_width=1,
                        corner_radius=3, font=F(12), height=34, **kw)


def find_client_secret():
    """Newest client_secret*.json in Downloads (where Google Cloud saves it)."""
    cands = []
    for d in (Path.home() / "Downloads", Path.home() / "ดาวน์โหลด"):
        if d.is_dir():
            cands += [p for p in d.glob("client_secret*.json") if p.is_file()]
    return max(cands, key=lambda p: p.stat().st_mtime) if cands else None


class SetupWizard(ctk.CTkToplevel):
    STEPS = ["เริ่มต้น", "ข้อมูลฟอร์ม / TikTok", "เชื่อม YouTube", "เบราว์เซอร์",
             "กรองเกม / Discord", "Autopilot / เสร็จแล้ว"]

    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app, self.st = app, app.settings
        self.title("ตั้งค่าครั้งแรก • OH Video Submitter")
        w, h = 900, 640
        try:
            app.update_idletasks()
            x = app.winfo_rootx() + (app.winfo_width() - w) // 2
            y = app.winfo_rooty() + max(0, (app.winfo_height() - h) // 3)
            self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            self.geometry(f"{w}x{h}")
        self.minsize(820, 580)
        self.transient(app)
        self.done = {}
        self.i = 0

        side = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0, width=220)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ctk.CTkLabel(side, text="ตั้งค่าครั้งแรก", font=F(16, "bold"), text_color=TEAL).pack(anchor="w", padx=18, pady=(20, 12))
        self.side_lbls = []
        for n, s in enumerate(self.STEPS):
            lb = ctk.CTkLabel(side, text=f"  {n + 1:02d}  {s}", font=F(12), text_color=MUTED, anchor="w")
            lb.pack(fill="x", padx=10, pady=1)
            self.side_lbls.append(lb)

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        foot = ctk.CTkFrame(right, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=20, pady=14)
        self.back_b = _btn(foot, "‹ ย้อนกลับ", lambda: self.go(self.i - 1), width=110)
        self.back_b.pack(side="left")
        self.next_b = _btn(foot, "ถัดไป ›", lambda: self.go(self.i + 1), "teal", width=130)
        self.next_b.pack(side="right")
        self.skip_b = _btn(foot, "ข้ามไปก่อน", lambda: self.go(self.i + 1), width=110)
        self.skip_b.pack(side="right", padx=8)
        self.page = ctk.CTkScrollableFrame(right, fg_color="transparent", scrollbar_button_color=LINE)
        self.page.pack(fill="both", expand=True, padx=8, pady=(10, 0))
        self.protocol("WM_DELETE_WINDOW", self.finish)
        self.after(80, lambda: (self.lift(), self.focus_force()))
        self._precheck()
        self.go(0)

    # ------------------------------------------------------------ helpers
    def h1(self, text, sub=None):
        ctk.CTkLabel(self.page, text=text, font=F(20, "bold"), text_color=TEXT, anchor="w").pack(fill="x", padx=14, pady=(8, 2))
        if sub:
            ctk.CTkLabel(self.page, text=sub, font=F(12), text_color=MUTED, anchor="w", justify="left",
                         wraplength=600).pack(fill="x", padx=14, pady=(0, 10))

    def para(self, text, color=MUTED, size=12):
        ctk.CTkLabel(self.page, text=text, font=F(size), text_color=color, anchor="w", justify="left",
                     wraplength=600).pack(fill="x", padx=14, pady=2)

    def label(self, text):
        ctk.CTkLabel(self.page, text=text, font=F(12, "bold"), text_color=TEXT, anchor="w").pack(
            fill="x", padx=14, pady=(12, 4))

    def status_row(self, parent=None):
        lb = ctk.CTkLabel(parent or self.page, text="", font=F(12, "bold"), anchor="w", justify="left",
                          wraplength=600)
        lb.pack(fill="x", padx=14, pady=(4, 2))
        return lb

    def row(self, parent=None, pady=0):
        r = ctk.CTkFrame(parent or self.page, fg_color="transparent")
        r.pack(fill="x", padx=14, pady=pady)
        return r

    def step_box(self, num, title, desc, buttons=()):
        box = ctk.CTkFrame(self.page, fg_color=CARD2, corner_radius=3, border_width=1, border_color=LINE)
        box.pack(fill="x", padx=14, pady=4)
        top = ctk.CTkFrame(box, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(top, text=f"{num}", font=M(13), text_color=TEAL, width=26).pack(side="left")
        ctk.CTkLabel(top, text=title, font=F(13, "bold"), text_color=TEXT, anchor="w").pack(side="left")
        for t, cmd in reversed(list(buttons)):
            _btn(top, t, cmd, "link", width=120, height=28).pack(side="right", padx=(6, 0))
        ctk.CTkLabel(box, text=desc, font=F(11), text_color=MUTED, anchor="w", justify="left",
                     wraplength=560).pack(fill="x", padx=(40, 12), pady=(2, 8))
        return box

    def switch(self, text, var, cmd=None):
        ctk.CTkSwitch(self.page, text=text, variable=var, font=F(12), progress_color=TEAL_D,
                      command=cmd).pack(fill="x", padx=14, pady=4)

    def bg(self, work, done):
        def run():
            try:
                res = work()
            except Exception as e:
                res = e
            self.after(0, lambda: self.winfo_exists() and done(res))
        threading.Thread(target=run, daemon=True).start()

    def save(self):
        # remember() reads the main window's fields, so put the wizard's values there first
        try:
            self.app.discord.set(self.st.get("discord", ""))
            self.app.region.set(self.st.get("region", "SEA"))
            self.app.perm.set(vform.PERM.get(self.st.get("perm", "yes")))
        except Exception:
            pass
        self.app.remember()

    # ------------------------------------------------------------ navigation
    def go(self, i):
        if i < 0:
            return
        leave = getattr(self, f"leave_{self.i}", None)
        if leave and i > self.i and leave() is False:
            return
        if i >= len(self.STEPS):
            return self.finish()
        self.i = i
        for w in self.page.winfo_children():
            w.destroy()
        for n, lb in enumerate(self.side_lbls):
            mark = "✓" if self.done.get(n) else " "
            lb.configure(text=f"{mark} {n + 1:02d}  {self.STEPS[n]}",
                         text_color=TEAL if n == i else (GREEN if self.done.get(n) else MUTED),
                         font=F(12, "bold" if n == i else "normal"))
        self.back_b.configure(state="normal" if i > 0 else "disabled")
        last = i == len(self.STEPS) - 1
        self.next_b.configure(text="เริ่มใช้งาน" if last else "ถัดไป ›")
        self.skip_b.pack_forget() if last or i == 0 else self.skip_b.pack(side="right", padx=8)
        getattr(self, f"page_{i}")()
        self.page._parent_canvas.yview_moveto(0)

    def finish(self):
        self.st["setup_done"] = True
        self.save()
        self.app.reset_browser()
        self.destroy()

    def _precheck(self):
        """Mark steps that are already done (e.g. after importing from CCV)."""
        st = self.st
        self.done[1] = bool(st.get("discord") and st.get("tiktok_user"))
        y = self.app.youtube()
        self.done[2] = bool(y and y.logged_in())
        self.done[4] = bool(st.get("discord_bot_token") and st.get("discord_channel"))

    # ------------------------------------------------------------ 0 welcome
    def page_0(self):
        self.h1("ยินดีต้อนรับ", "ตัวช่วยนี้จะพาตั้งค่าทีละขั้น ใช้เวลาประมาณ 10–15 นาที (ถ้ามี CCV Calculator อยู่แล้ว ไม่ถึง 2 นาที) "
                "ขั้นไหนยังไม่พร้อม กด \"ข้ามไปก่อน\" แล้วกลับมาทำทีหลังได้ที่ ตั้งค่า → เปิดตัวช่วยตั้งค่า")
        self.para("โปรแกรมนี้ทำอะไร", TEXT, 13)
        for t in ("• ดึงคลิป YouTube (แยก Shorts / Long-Form) และ TikTok ที่ลงในรอบนั้น เฉพาะเกม Once Human",
                  "• หาลิงก์ฟอร์มจากประกาศใน Discord",
                  "• เปิดฟอร์มแล้วกรอกให้ทุกช่อง คุณตรวจแล้วกด Submit เอง"):
            self.para(t)
        self.para("")
        self.para("โปรแกรมเช็กให้แล้ว", TEXT, 13)
        import browserctl
        found = [n for k, n in browserctl.BROWSERS.items() if browserctl.find_browser(k)]
        self.para(("✓ เจอเบราว์เซอร์: " + ", ".join(found)) if found else
                  "✗ ไม่เจอ Brave / Chrome / Edge — ต้องติดตั้งอย่างใดอย่างหนึ่งเพื่อดึง TikTok และกรอกฟอร์ม",
                  GREEN if found else PINK)
        if self.app.ccv_dir().exists():
            self.para("✓ เจอ OH CCV Calculator ในเครื่อง — นำเข้าการล็อกอิน Google, บอท Discord, Region "
                      "และเบราว์เซอร์ที่ล็อกอินไว้ได้เลย", GREEN)
            r = self.row(pady=(6, 0))
            self.imp_b = _btn(r, "นำเข้าการตั้งค่าจาก CCV Calculator", self._import, "teal", width=260)
            self.imp_b.pack(side="left")
            self.imp_lbl = ctk.CTkLabel(r, text="", font=F(12), text_color=GREEN)
            self.imp_lbl.pack(side="left", padx=10)
        else:
            self.para("• ไม่เจอ OH CCV Calculator — ไม่เป็นไร ตัวช่วยจะพาตั้งค่าเองทั้งหมด")
        self.done[0] = True

    def _import(self):
        n = self.app.import_from_ccv(force=True)
        self.imp_lbl.configure(text=f"นำเข้าแล้ว {n} รายการ ✓")
        self._precheck()

    # ------------------------------------------------------------ 1 form details
    def page_1(self):
        self.h1("ข้อมูลที่ใช้กรอกฟอร์ม", "จำไว้ใช้ทุกรอบ แก้ได้ทีหลังในหน้าหลัก")
        self.label("Discord username")
        self.v_dc = tk.StringVar(value=self.st.get("discord", ""))
        _entry(self.row(), self.v_dc, width=260).pack(side="left")
        self.para("วิธีดู: ใน Discord กดรูปโปรไฟล์มุมซ้ายล่าง แล้วกดไอคอนคัดลอกข้างชื่อ (ไม่ต้องมี @ หรือ #)")
        self.label("Region")
        self.v_reg = tk.StringVar(value=self.st.get("region", "SEA"))
        ctk.CTkSegmentedButton(self.row(), values=vform.REGIONS, variable=self.v_reg, font=F(12),
                               selected_color=TEAL_D, selected_hover_color=TEAL_D,
                               unselected_color=CARD2).pack(side="left")
        self.label("Perm Items (ของรางวัลถาวร)")
        self.v_perm = tk.StringVar(value=vform.PERM.get(self.st.get("perm", "yes")))
        ctk.CTkOptionMenu(self.row(), values=list(vform.PERM.values()), variable=self.v_perm, font=F(12),
                          fg_color=CARD2, button_color=LINE, button_hover_color=TEAL_D, corner_radius=3,
                          dropdown_font=F(12), width=280).pack(side="left")
        self.label("ชื่อช่อง TikTok")
        r = self.row()
        ctk.CTkLabel(r, text="@", font=F(13), text_color=MUTED).pack(side="left")
        self.v_tt = tk.StringVar(value=self.st.get("tiktok_user", ""))
        _entry(r, self.v_tt, width=240).pack(side="left", padx=4)
        self.para("ไม่มีช่อง TikTok ปล่อยว่างได้ ช่อง TikTok ในฟอร์มจะใส่ N/A ให้")

    def leave_1(self):
        perm = next((k for k, v in vform.PERM.items() if v == self.v_perm.get()), "yes")
        self.st.update(discord=self.v_dc.get().strip().lstrip("@"), region=self.v_reg.get(), perm=perm,
                       tiktok_user=self.v_tt.get().strip().lstrip("@"))
        self.done[1] = bool(self.st["discord"])
        self.save()

    # ------------------------------------------------------------ 2 YouTube
    def page_2(self):
        self.h1("เชื่อม YouTube", "ใช้ดึงรายชื่อคลิปในช่อง (อ่านอย่างเดียว ไม่แก้อะไรในช่อง) ทำครั้งเดียว "
                "กดปุ่มทางขวาของแต่ละขั้นเพื่อเปิดหน้านั้นในเบราว์เซอร์")
        y = self.app.youtube()
        if y and y.logged_in():
            self.para("✓ มีการล็อกอิน YouTube อยู่แล้ว (เช่นนำเข้าจาก CCV Calculator) ข้ามขั้น 1–5 ได้เลย", GREEN)
        o = webbrowser.open
        self.step_box("1", "สร้างโปรเจกต์ใน Google Cloud", "ตั้งชื่ออะไรก็ได้ เช่น OH Clips แล้วกด Create "
                      "(หลังสร้าง ดูมุมซ้ายบนว่าเลือกโปรเจกต์นี้อยู่)", [("เปิดหน้านี้", lambda: o(LINKS["project"]))])
        self.step_box("2", "เปิดใช้ YouTube Data API v3", "กด Enable",
                      [("เปิดหน้านี้", lambda: o(LINKS["youtube"]))])
        self.step_box("3", "ตั้งค่าหน้าขอสิทธิ์", "กด Get started → ใส่ชื่อแอปและอีเมล → Audience เลือก External → "
                      "ใส่อีเมลติดต่อ → ติ๊กยอมรับ → Create", [("เปิดหน้านี้", lambda: o(LINKS["branding"]))])
        self.step_box("4", "เพิ่มตัวเองเป็น Test user", "Test users → Add users → ใส่อีเมลบัญชีที่เป็นเจ้าของช่อง → Save",
                      [("เปิดหน้านี้", lambda: o(LINKS["audience"]))])
        self.step_box("5", "สร้าง Client แล้วโหลดไฟล์", "Application type เลือก Desktop app → Create → "
                      "กด Download JSON (ไฟล์จะไปอยู่ใน Downloads)", [("เปิดหน้านี้", lambda: o(LINKS["client"]))])
        box = self.step_box("6", "ให้โปรแกรมหาไฟล์ แล้วล็อกอิน", "โปรแกรมหาไฟล์ client_secret ใน Downloads ให้เอง "
                            "(ถ้าขึ้นหน้าเตือน unverified app ให้กด Continue)")
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=(40, 12), pady=(0, 10))
        _btn(r, "หาไฟล์ใน Downloads", self._find_secret, width=150).pack(side="left")
        _btn(r, "เลือกไฟล์เอง…", self._pick_secret, width=110).pack(side="left", padx=6)
        self.login_b = _btn(r, "ล็อกอิน YouTube", self._yt_login, "pink", width=140)
        self.login_b.pack(side="left", padx=6)
        self.g_status = self.status_row()
        self.g_fix = None
        self._yt_state()

    def _yt_state(self):
        y = self.app.youtube()
        if not self.app.client_file():
            self.g_status.configure(text="ยังไม่มีไฟล์ client_secret (ทำขั้น 1–5 แล้วกด หาไฟล์ใน Downloads)", text_color=MUTED)
        elif not (y and y.logged_in()):
            self.g_status.configure(text="✓ มีไฟล์ client_secret แล้ว • กด ล็อกอิน YouTube", text_color=TEAL)
        else:
            self.g_status.configure(text="กำลังตรวจการเชื่อมต่อ…", text_color=MUTED)
            self.bg(lambda: y.channel()["snippet"]["title"], self._show_yt)

    def _show_yt(self, res):
        if self.g_fix:
            self.g_fix.destroy()
            self.g_fix = None
        if isinstance(res, Exception):
            import ytvideos
            msg, link = ytvideos.api_problem(res)
            self.g_status.configure(text=f"✗ {msg}", text_color=PINK)
            if link:
                self.g_fix = _btn(self.page, "เปิดหน้าเปิดใช้ API", lambda: webbrowser.open(link), "link", width=180)
                self.g_fix.pack(anchor="w", padx=14, pady=4)
            self.done[2] = False
            return
        self.g_status.configure(text=f"✓ เชื่อมช่อง YouTube แล้ว: {res}", text_color=GREEN)
        self.done[2] = True

    def _find_secret(self):
        f = find_client_secret()
        if not f:
            messagebox.showinfo("YouTube", "ยังไม่เจอไฟล์ client_secret…json ใน Downloads\nทำขั้นที่ 5 แล้วกด Download JSON ก่อนครับ",
                                parent=self)
            return
        if self.app.set_client_file(str(f)):
            self._yt_state()

    def _pick_secret(self):
        f = filedialog.askopenfilename(parent=self, title="เลือกไฟล์ client_secret", filetypes=[("JSON", "*.json")])
        if f and self.app.set_client_file(f):
            self._yt_state()

    def _yt_login(self):
        if not self.app.client_file():
            self._find_secret()
            if not self.app.client_file():
                return
        y = self.app.youtube()
        self.login_b.configure(state="disabled", text="รอล็อกอินในเบราว์เซอร์…")

        def done(res):
            self.login_b.configure(state="normal", text="ล็อกอิน YouTube")
            self._show_yt(res)
        self.bg(lambda: y.channel()["snippet"]["title"], done)

    # ------------------------------------------------------------ 3 browser
    def page_3(self):
        import browserctl
        self.h1("เบราว์เซอร์", "โปรแกรมเปิดเบราว์เซอร์แยกของตัวเอง (ไม่ปนกับที่คุณใช้ประจำ) ใช้อ่านหน้า TikTok และกรอกฟอร์ม "
                "ล็อกอินไว้ครั้งเดียวแล้วจำไว้")
        self.label("ใช้เบราว์เซอร์ไหน")
        names = {v: k for k, v in browserctl.BROWSERS.items()}
        self.v_br = tk.StringVar(value=browserctl.BROWSERS.get(self.st.get("browser", "brave"), "Brave"))
        ctk.CTkSegmentedButton(self.row(), values=list(browserctl.BROWSERS.values()), variable=self.v_br, font=F(12),
                               selected_color=TEAL_D, selected_hover_color=TEAL_D, unselected_color=CARD2,
                               command=lambda v: (self.st.update(browser=names[v]), self.save(),
                                                  self.app.reset_browser())).pack(side="left")
        if self.app.ccv_dir().exists():
            self.v_share = tk.BooleanVar(value=self.st.get("share_ccv_browser", True))
            self.switch("ใช้โปรไฟล์เบราว์เซอร์เดียวกับ CCV Calculator (ล็อกอินไว้แล้วไม่ต้องทำซ้ำ)", self.v_share,
                        lambda: (self.st.update(share_ccv_browser=self.v_share.get()), self.save(),
                                 self.app.reset_browser()))
        self.step_box("1", "ล็อกอิน Google และ TikTok", "กดปุ่มแล้วจะเปิด 2 แท็บ: ล็อกอิน Google ด้วยบัญชีที่ใช้ส่งฟอร์ม "
                      "และล็อกอิน TikTok (ไม่ล็อกอินก็อ่านได้ แต่อาจเจอ Captcha บ่อยกว่า) เสร็จแล้วปิดหน้าต่างเบราว์เซอร์",
                      [("เปิดเพื่อล็อกอิน", self._login)])
        box = self.step_box("2", "ทดสอบอ่านหน้า TikTok", "โปรแกรมจะเปิดหน้าโปรไฟล์ เลื่อนหน้า แล้วนับคลิป 30 วันล่าสุด "
                            "ถ้ามี Captcha ให้กดผ่านในหน้าต่างนั้น")
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=(40, 12), pady=(0, 10))
        self.tt_b = _btn(r, "ทดสอบเลย", self._test_tiktok, "teal", width=120)
        self.tt_b.pack(side="left")
        self.tt_lbl = ctk.CTkLabel(r, text="", font=F(12, "bold"), text_color=MUTED, anchor="w", wraplength=420,
                                   justify="left")
        self.tt_lbl.pack(side="left", padx=10, fill="x", expand=True)

    def _login(self):
        self.app.browser_login()

    def _test_tiktok(self):
        user = self.st.get("tiktok_user", "")
        if not user:
            self.tt_lbl.configure(text="ยังไม่ได้ใส่ชื่อช่อง TikTok (ขั้นที่ 2)", text_color=PINK)
            return
        self.tt_b.configure(state="disabled")
        self.tt_lbl.configure(text="กำลังเปิดหน้า TikTok…", text_color=TEAL)
        say = lambda m: self.after(0, lambda: self.winfo_exists() and self.tt_lbl.configure(text=m))
        start = time.time() - 30 * 86400

        def done(res):
            self.tt_b.configure(state="normal")
            if isinstance(res, Exception):
                self.tt_lbl.configure(text=f"✗ {str(res).splitlines()[0][:120]}", text_color=PINK)
                self.done[3] = False
                return
            import browserctl
            n = sum(1 for k in res if browserctl.tiktok_time(k) >= start)
            self.tt_lbl.configure(text=f"✓ อ่านได้ • เจอ {n} โพสต์ใน 30 วันล่าสุด", text_color=GREEN)
            self.done[3] = True
        self.bg(lambda: self.app.browser().tiktok_posts(user, start, on_status=say), done)

    # ------------------------------------------------------------ 4 game filter + Discord
    def page_4(self):
        self.h1("กรองเกม และลิงก์ฟอร์มจาก Discord")
        self.label("ส่งเฉพาะคลิป Once Human")
        self.v_gf = tk.BooleanVar(value=self.st.get("game_filter", True))
        self.switch("เปิดตัวกรองเกม", self.v_gf)
        self.para("YouTube: เช็คจาก Game title ที่ตั้งใน YouTube Studio ก่อน ถ้าไม่ได้ตั้ง ค่อยดูชื่อ / คำอธิบาย / แท็ก\n"
                  "TikTok: ดูจากแคปชัน • คลิปเกมอื่นยังอยู่ในตาราง แค่ไม่ติ๊กให้ กด ✓ เองได้")
        r = self.row(pady=(6, 0))
        ctk.CTkLabel(r, text="คำที่ใช้เช็ค", font=F(12), text_color=TEXT).pack(side="left")
        self.v_gk = tk.StringVar(value=self.st.get("game_keywords", vform.DEFAULT_GAME_KEYWORDS))
        _entry(r, self.v_gk).pack(side="left", fill="x", expand=True, padx=8)

        self.label("Discord (ไม่บังคับ)")
        self.para("ให้โปรแกรมหาลิงก์ฟอร์มจากประกาศเอง: Follow ห้องประกาศของ Once Human เข้าห้องในเซิร์ฟเวอร์ของคุณ "
                  "แล้วสร้างบอทของคุณเองใส่ไว้ในห้องนั้น (ถ้าใช้กับ CCV Calculator อยู่แล้ว ใช้บอทและห้องเดิมได้) "
                  "ถ้าไม่ทำ ใช้ปุ่ม วางประกาศ ในหน้าหลักแทนได้")
        self.v_bot = tk.StringVar(value=self.st.get("discord_bot_token", ""))
        self.v_ch = tk.StringVar(value=self.st.get("discord_channel", ""))
        for label, var, show in (("Bot token", self.v_bot, "•"), ("Channel ID", self.v_ch, "")):
            r = self.row(pady=(4, 0))
            ctk.CTkLabel(r, text=label, font=F(12), text_color=TEXT, width=90, anchor="w").pack(side="left")
            _entry(r, var, show=show).pack(side="left", fill="x", expand=True)
        r = self.row(pady=(6, 0))
        _btn(r, "ทดสอบ", self._test_discord, width=100).pack(side="left")
        self.dc_lbl = ctk.CTkLabel(r, text="", font=F(12, "bold"), text_color=MUTED, anchor="w")
        self.dc_lbl.pack(side="left", padx=10)

    def leave_4(self):
        self.st.update(game_filter=self.v_gf.get(),
                       game_keywords=self.v_gk.get().strip() or vform.DEFAULT_GAME_KEYWORDS,
                       discord_bot_token=self.v_bot.get().strip(), discord_channel=self.v_ch.get().strip())
        self.done[4] = True
        self.save()

    def _test_discord(self):
        tok, ch = self.v_bot.get().strip(), self.v_ch.get().strip()
        if not tok or not ch:
            self.dc_lbl.configure(text="ใส่ Bot token และ Channel ID ก่อน", text_color=PINK)
            return
        self.dc_lbl.configure(text="กำลังอ่านห้อง…", text_color=TEAL)
        rank = self.st.get("rank", "Gold")

        def work():
            msgs = vform.discord_messages(tok, ch)
            return len(msgs), next((l for l in (vform.find_video_form(t, rank) for t, _ in msgs) if l), None)

        def done(res):
            if isinstance(res, Exception):
                self.dc_lbl.configure(text=f"✗ {str(res)[:80]}", text_color=PINK)
                return
            n, link = res
            self.dc_lbl.configure(text=f"✓ อ่านห้องได้ • เจอลิงก์ฟอร์มคลิปแล้ว" if link else
                                  f"✓ อ่านห้องได้ ({n} ข้อความ) ยังไม่มีประกาศฟอร์มคลิป", text_color=GREEN)
        self.bg(work, done)

    # ------------------------------------------------------------ 5 autopilot + summary
    def page_5(self):
        self.h1("Autopilot และสรุป")
        self.v_auto = tk.BooleanVar(value=self.st.get("autopilot", False))
        self.v_form = tk.BooleanVar(value=self.st.get("autopilot_open_form", True))
        self.v_start = tk.BooleanVar(value=self.app.startup_enabled())

        def save_auto():
            if self.v_auto.get() and not self.st.get("autopilot"):
                self.app.mark_current_period_done()
            self.st.update(autopilot=self.v_auto.get(), autopilot_open_form=self.v_form.get())
            if self.v_start.get() != self.app.startup_enabled():
                self.app.set_startup(self.v_start.get())
            self.save()
        self.switch("Autopilot: พอรอบจบ (เวลา PT) ดึงคลิปและลิงก์ฟอร์มให้เอง", self.v_auto, save_auto)
        self.switch("แล้วเปิดฟอร์มกรอกให้เลย (คุณกด Submit เอง)", self.v_form, save_auto)
        self.switch("เปิดโปรแกรมพร้อม Windows (ย่อไว้ที่ taskbar)", self.v_start, save_auto)
        self.para("Autopilot ทำงานเมื่อโปรแกรมเปิดอยู่ (ย่อไว้ก็ได้) และไม่กดส่งฟอร์มให้")

        self.label("สถานะ")
        st = self.st
        y = self.app.youtube()
        checks = [("ข้อมูลฟอร์ม (Discord username)", bool(st.get("discord"))),
                  ("ชื่อช่อง TikTok", bool(st.get("tiktok_user"))),
                  ("เชื่อม YouTube", bool(y and y.logged_in())),
                  ("ทดสอบอ่าน TikTok", bool(self.done.get(3))),
                  ("บอท Discord (ไม่บังคับ)", bool(st.get("discord_bot_token") and st.get("discord_channel")))]
        for text, ok in checks:
            self.para(("✓ " if ok else "● ") + text, GREEN if ok else PINK)
        self.label("ใช้งานประจำเดือน")
        for t in ("1. กด ดึงคลิปทั้งหมด", "2. คลิกขวาคลิป UGC → ไม่ส่ง • เช็ค Shorts / Long-Form",
                  "3. กด ดึงจาก Discord (หรือ วางประกาศ) แล้วกด เปิดฟอร์มและกรอกให้",
                  "4. ตรวจในเบราว์เซอร์ กด Submit แล้วกลับมากด เริ่มเดือนใหม่"):
            self.para(t)
        self.done[5] = True
