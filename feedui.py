"""'Sign in with Discord' row used in Settings and the setup wizard."""
import threading
import tkinter as tk

import customtkinter as ctk

import formfeed
from theme import CARD2, F, GREEN, LINE, MUTED, PINK, TEAL, TEXT


def _btn(parent, text, cmd, **kw):
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3, height=32, font=F(12),
                         fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT, **kw)


class DiscordLogin(ctk.CTkFrame):
    """Status + ล็อกอิน / ออกจากระบบ / ทดสอบ. finder(text) -> link picks this program's form."""

    def __init__(self, parent, app, finder, what="ลิงก์ฟอร์ม"):
        super().__init__(parent, fg_color="transparent")
        self.app, self.finder, self.what = app, finder, what
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        self.lbl = ctk.CTkLabel(top, text="", font=F(12, "bold"), anchor="w")
        self.lbl.pack(side="left", fill="x", expand=True)
        self.test_b = _btn(top, "ทดสอบ", self._test, width=80)
        self.test_b.pack(side="right")
        self.login_b = _btn(top, "ล็อกอิน Discord", self._login, width=130)
        self.login_b.pack(side="right", padx=6)
        self.msg = ctk.CTkLabel(self, text="", font=F(11), text_color=MUTED, anchor="w", justify="left",
                                wraplength=540)
        self.msg.pack(fill="x", pady=(4, 0))
        self._show()

    def ok(self):
        return bool(self.app.settings.get("feed_token"))

    def _show(self):
        st = self.app.settings
        if self.ok():
            self.lbl.configure(text="✓ " + formfeed.logged_in_text(st), text_color=GREEN)
            self.login_b.configure(text="ออกจากระบบ", command=self._logout)
        else:
            self.lbl.configure(text="ยังไม่ได้ล็อกอิน Discord", text_color=MUTED)
            self.login_b.configure(text="ล็อกอิน Discord", command=self._login)
        self.msg.configure(text="ล็อกอินครั้งเดียว ใช้บัญชีที่อยู่ในเซิร์ฟเวอร์ Discord ครีเอเตอร์ไทย "
                                "แล้วโปรแกรมจะดึงลิงก์ฟอร์มจากประกาศให้เอง ไม่ต้องตั้งบอท", text_color=MUTED)

    def _ui(self, fn):
        self.after(0, lambda: self.winfo_exists() and fn())

    def _login(self):
        self.login_b.configure(state="disabled", text="รอในเบราว์เซอร์…")

        def work():
            try:
                s = formfeed.login(self.app.settings.get("feed_url") or formfeed.FEED_URL)
                self.app.settings.update(feed_token=s["token"], feed_name=s.get("name", ""),
                                         feed_expires=s.get("expires"))
                for k in ("discord_bot_token", "discord_channel"):  # the old own-bot setup isn't used any more
                    self.app.settings.pop(k, None)
                self.app.after(0, self.app.remember)
                self._ui(lambda: (self.login_b.configure(state="normal"), self._show()))
            except Exception as e:
                m = str(e)
                self._ui(lambda: (self.login_b.configure(state="normal"), self._show(),
                                  self.msg.configure(text=f"✗ {m}", text_color=PINK)))
        threading.Thread(target=work, daemon=True).start()

    def _logout(self):
        for k in ("feed_token", "feed_name", "feed_expires"):
            self.app.settings.pop(k, None)
        self.app.remember()
        self._show()

    def _test(self):
        if not self.ok():
            self.msg.configure(text="กด ล็อกอิน Discord ก่อน แล้วค่อยกดทดสอบ", text_color=PINK)
            return
        self.msg.configure(text="กำลังดึงประกาศ…", text_color=TEAL)

        def work():
            try:
                link, ts = formfeed.latest(self.app.settings, self.finder)
                t = f"✓ เจอ{self.what} ล่าสุด: {link}" if link else f"✓ ดึงประกาศได้ แต่ยังไม่มี{self.what}"
                self._ui(lambda: self.msg.configure(text=t, text_color=GREEN))
            except formfeed.NeedLogin as e:
                m = str(e)
                self._ui(lambda: (self._logout() if self.ok() else None,
                                  self.msg.configure(text=f"✗ {m}", text_color=PINK)))
            except Exception as e:
                m = str(e)
                self._ui(lambda: self.msg.configure(text=f"✗ {m}", text_color=PINK))
        threading.Thread(target=work, daemon=True).start()
