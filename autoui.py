"""Full Auto windows: the switch's question, the countdown before sending, and the result.
Shared by OH CCV Calculator and OH Video Submitter (same file in both)."""
import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from theme import BG, CARD, F, GREEN, LINE, MUTED, PINK, PINK_D, TEAL, TEAL_D, TEXT

SECONDS = 60


def ask(parent, answers):
    """Shown when Full Auto is switched on. answers: ['Discord: …', 'Region: …', …]"""
    return messagebox.askyesno(
        "Full Auto", "ให้โปรแกรมกดส่งฟอร์มแทนคุณเลยไหม?\n\n"
        "โปรแกรมจะส่งด้วยบัญชี Google ที่ล็อกอินไว้ในเบราว์เซอร์ของโปรแกรม และตอบแทนคุณว่า\n"
        "• อ่าน Submission Guidelines แล้ว: Yes\n"
        "• บันทึกอีเมลของคุณไปกับคำตอบ\n" + "\n".join("• " + a for a in answers) +
        f"\n\nก่อนส่งจะนับถอยหลัง {SECONDS} วินาที กดหยุดได้ ถ้ามีอะไรไม่ตรง โปรแกรมจะไม่ส่งและเด้งบอกแทน "
        "ส่งแล้วยังแก้ได้จนกว่าฟอร์มจะปิดรับ", parent=parent)


def _button(parent, text, cmd, kind="ghost", width=120):
    style = {"ghost": dict(fg_color=CARD, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT),
             "pink": dict(fg_color=PINK, hover_color=PINK_D, text_color=TEXT),
             "teal": dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG)}[kind]
    return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3, height=38, width=width,
                         font=F(13, "bold" if kind != "ghost" else "normal"), **style)


class _Window(ctk.CTkToplevel):
    """Its own window on top of everything (the program itself may be minimized)."""

    def __init__(self, app, title, w, h):
        super().__init__(app, fg_color=BG)
        self.title(title)
        self.geometry(f"{w}x{h}+{max(0, (self.winfo_screenwidth() - w) // 2)}"
                      f"+{max(0, (self.winfo_screenheight() - h) // 3)}")
        self.resizable(False, False)
        self.after(60, self._front)

    def _front(self):
        try:
            self.attributes("-topmost", True)
            self.lift()
        except tk.TclError:
            pass

    def head(self, text, color):
        ctk.CTkFrame(self, fg_color=color, height=3, corner_radius=0).pack(fill="x")
        ctk.CTkLabel(self, text=text, font=F(18, "bold"), text_color=color, anchor="w", justify="left",
                     wraplength=500).pack(fill="x", padx=22, pady=(18, 8))

    def lines(self, lines, color=TEXT):
        for t in lines:
            ctk.CTkLabel(self, text=t, font=F(13), text_color=color, anchor="w", justify="left",
                         wraplength=500).pack(fill="x", padx=22, pady=1)


class Countdown(_Window):
    def __init__(self, app, title, lines, listing, done, seconds=SECONDS):
        super().__init__(app, title, 550, 460)
        self.left, self.done = seconds, done
        self.head("กำลังจะส่งฟอร์ม", TEAL)
        self.lines(lines)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=22, pady=16)
        _button(foot, "หยุด ขอตรวจเอง", lambda: self.finish(False), "pink", 150).pack(side="right")
        _button(foot, "ส่งเลย", lambda: self.finish(True), "teal", 100).pack(side="right", padx=8)
        self.num = ctk.CTkLabel(foot, text="", font=F(17, "bold"), text_color=TEAL, anchor="w")
        self.num.pack(side="left")
        if listing:
            box = ctk.CTkTextbox(self, fg_color=CARD, border_color=LINE, border_width=1, corner_radius=3, font=F(12))
            box.pack(fill="both", expand=True, padx=22, pady=(10, 0))
            box.insert("1.0", "\n".join(listing))
            box.configure(state="disabled")
        self.protocol("WM_DELETE_WINDOW", lambda: self.finish(False))
        self.tick()

    def tick(self):
        self.num.configure(text=f"ส่งใน {self.left} วิ")
        if self.left <= 0:
            return self.finish(True)
        self.left -= 1
        self._job = self.after(1000, self.tick)

    def finish(self, ok):
        if self.done is None:
            return
        done, self.done = self.done, None
        try:
            self.after_cancel(self._job)
        except (AttributeError, tk.TclError):
            pass
        self.destroy()
        done(ok)


def approve(app, title, lines, listing=(), seconds=None):
    """Call from a worker thread: shows the countdown and waits. True = go ahead.
    If the window can't be shown the answer is no."""
    seconds = SECONDS if seconds is None else seconds
    ev, out = threading.Event(), {}

    def done(ok):
        out["ok"] = ok
        ev.set()

    def show():
        try:
            Countdown(app, title, list(lines), list(listing), done, seconds)
        except Exception:
            done(False)
    app.after(0, show)
    ev.wait(seconds + 60)
    return out.get("ok", False)


def open_file(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


class Result(_Window):
    """What happened. ok=True sent, False needs you, None just so you know."""

    def __init__(self, app, title, head, lines, ok=None, proof=(), edit_url=None):
        super().__init__(app, title, 550, 190 + 34 * len(lines) + 24 * sum(len(t) // 62 for t in lines))
        self.head(head, {True: GREEN, False: PINK, None: TEAL}[ok])
        self.lines(lines)
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=22, pady=16)
        _button(foot, "ปิด", self.destroy, "teal", 90).pack(side="right")
        if proof:
            _button(foot, "ดูภาพหลักฐาน", lambda: open_file(proof[-1]), width=130).pack(side="left")
        if edit_url:
            _button(foot, "แก้คำตอบ", lambda: webbrowser.open(edit_url), width=100).pack(side="left", padx=8)
        ctk.CTkLabel(self, text="", text_color=MUTED).pack()
