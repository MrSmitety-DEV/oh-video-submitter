"""ภาพประกอบทีละขั้นของตัวช่วยตั้งค่า (GIF จากหน้าจอ Google Cloud จริง)

ภาพถ่ายจากโปรเจกต์เปล่าที่สร้างไว้ถ่ายโดยเฉพาะ จึงตรงกับที่ผู้ใช้ใหม่เห็นจริง
(ไม่ใช่โปรเจกต์ที่ตั้งค่าเสร็จแล้ว ซึ่งจะขึ้นปุ่ม Manage แทน Enable)
ข้อมูลส่วนตัวในภาพ — รูปโปรไฟล์ อีเมล Client ID/secret — เบลอไว้แล้ว
"""
import json
import sys
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from theme import BG, CARD, CARD2, F, LINE, M, MUTED, TEAL, TEAL_D, TEXT

# ลำดับภาพของแต่ละขั้นในหน้า "เชื่อม Google"
STEP_SHOTS = {
    "project":  ["01-new-project"],
    "apis":     ["02a-apis-menu", "02b-library-search", "02c-library-typed",
                 "02-enable-youtube", "03-enable-drive", "04-enable-analytics"],
    "apis_yt":  ["02a-apis-menu", "02b-library-search", "02c-library-typed", "02-enable-youtube"],
    "consent":  ["05-branding-getstarted", "06-branding-appinfo", "07-branding-email",
                 "08-audience-external", "09-contact-info"],
    "testuser": ["10-testusers", "11-add-testuser"],
    "client":   ["12-create-client", "13-desktop-app", "14-client-name", "15-download-json"],
}


def folder():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "guide"


def available():
    return (folder() / "captions.json").exists()


def _captions():
    try:
        return json.loads((folder() / "captions.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


class GuideWindow(ctk.CTkToplevel):
    """หน้าต่างดูภาพประกอบ: เล่น GIF วนไป พร้อมปุ่มย้อน/ถัดไป"""

    W, H = 760, 475   # ภาพต้นฉบับ 800x500

    def __init__(self, master, names, title="ภาพประกอบ"):
        super().__init__(master, fg_color=BG)
        self.title(title)
        self.names = [n for n in names if (folder() / f"{n}.gif").exists()]
        if not self.names:
            self.destroy()
            return
        self.caps = _captions()
        self.i = 0
        self._frames, self._fi, self._job = [], 0, None

        self.geometry(f"{self.W + 40}x{self.H + 150}")
        self.minsize(self.W + 40, self.H + 150)
        self.transient(master)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(14, 0))
        self.count = ctk.CTkLabel(head, text="", font=M(12), text_color=TEAL)
        self.count.pack(side="left")
        ctk.CTkLabel(head, text="ภาพจากหน้าจอจริง · ข้อมูลส่วนตัวเบลอไว้แล้ว",
                     font=F(11), text_color=MUTED).pack(side="right")

        self.cap = ctk.CTkLabel(self, text="", font=F(13, "bold"), text_color=TEXT,
                                anchor="w", justify="left", wraplength=self.W)
        self.cap.pack(fill="x", padx=20, pady=(4, 8))

        self.view = ctk.CTkLabel(self, text="", fg_color=CARD, corner_radius=3,
                                 width=self.W, height=self.H)
        self.view.pack(padx=20)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=14)
        self.back_b = self._btn(foot, "‹ ก่อนหน้า", lambda: self.go(self.i - 1))
        self.back_b.pack(side="left")
        self._btn(foot, "ปิด", self.destroy).pack(side="right")
        self.next_b = self._btn(foot, "ถัดไป ›", lambda: self.go(self.i + 1), teal=True)
        self.next_b.pack(side="right", padx=8)

        self.bind("<Left>", lambda e: self.go(self.i - 1))
        self.bind("<Right>", lambda e: self.go(self.i + 1))
        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.after(60, lambda: (self.lift(), self.focus_force()))
        self.go(0)

    @staticmethod
    def _btn(parent, text, cmd, teal=False):
        style = (dict(fg_color=TEAL, hover_color=TEAL_D, text_color=BG) if teal else
                 dict(fg_color=CARD2, hover_color=LINE, border_width=1, border_color=LINE, text_color=TEXT))
        return ctk.CTkButton(parent, text=text, command=cmd, corner_radius=3, height=34,
                             width=110, font=F(12, "bold" if teal else "normal"), **style)

    # ------------------------------------------------------------ frames
    def go(self, i):
        if not (0 <= i < len(self.names)):
            return
        self.i = i
        name = self.names[i]
        self.count.configure(text=f"{i + 1} / {len(self.names)}")
        self.cap.configure(text=self.caps.get(name, ""))
        self.back_b.configure(state="normal" if i else "disabled")
        self.next_b.configure(state="disabled" if i == len(self.names) - 1 else "normal")
        self._load(folder() / f"{name}.gif")

    def _load(self, path):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        self._frames, self._fi = [], 0
        try:
            from PIL import Image, ImageSequence
            im = Image.open(path)
            for f in ImageSequence.Iterator(im):
                self._frames.append(ctk.CTkImage(f.convert("RGB").resize((self.W, self.H), Image.LANCZOS),
                                                 size=(self.W, self.H)))
        except Exception:
            self._frames = []
        if self._frames:
            self._tick()

    def _tick(self):
        if not self.winfo_exists() or not self._frames:
            return
        self.view.configure(image=self._frames[self._fi], text="")
        self._fi = (self._fi + 1) % len(self._frames)
        self._job = self.after(130, self._tick)

    def destroy(self):
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self._frames = []
        super().destroy()


_open = {}


def show(master, step, title="ภาพประกอบ"):
    """เปิดหน้าต่างภาพประกอบของขั้นนั้น (เปิดซ้ำ = ยกหน้าต่างเดิมขึ้นมา)"""
    names = STEP_SHOTS.get(step, [])
    w = _open.get("w")
    if w is not None and w.winfo_exists():
        w.destroy()
    w = GuideWindow(master, names, title)
    _open["w"] = w if w.winfo_exists() else None
    return w
