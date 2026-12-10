"""Colours and fonts shared by the app and its dialogs."""
import sys

import customtkinter as ctk

# ---- look
BG = "#0B0D0F"
CARD = "#121518"
CARD2 = "#191D21"
LINE = "#2B3136"
TEXT = "#E8EAED"
MUTED = "#8A93A3"
TEAL = "#00DCD2"
TEAL_D = "#00A89F"
PINK = "#DC1E78"
PINK_D = "#B0175F"
RED = "#FF5C6C"
GREEN = "#3DDC84"
FONT_NAME = "Leelawadee UI" if sys.platform == "win32" else "Tahoma"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


def M(size=13, weight="bold"):
    return ctk.CTkFont(family=MONO, size=size, weight=weight)


def F(size=13, weight="normal"):
    return ctk.CTkFont(family=FONT_NAME, size=size, weight=weight)


def install_edit_shortcuts(root):
    """Make Ctrl+V/C/X/A work in every text box even when the keyboard is set to Thai
    (Tk only binds the Latin keysyms), and add a right-click Cut/Copy/Paste menu."""
    import tkinter as tk
    # physical key codes on Windows/X11 are the same for any layout
    codes = {86: "<<Paste>>", 67: "<<Copy>>", 88: "<<Cut>>", 65: "<<SelectAll>>"} if sys.platform == "win32" \
        else {55: "<<Paste>>", 54: "<<Copy>>", 53: "<<Cut>>", 38: "<<SelectAll>>"}
    latin = {"v", "c", "x", "a"}

    def on_ctrl(e):
        if e.keysym.lower() in latin:
            return None  # Tk already handles it
        ev = codes.get(e.keycode)
        if ev:
            if ev == "<<SelectAll>>" and isinstance(e.widget, tk.Entry):
                e.widget.select_range(0, "end")
                e.widget.icursor("end")
            else:
                e.widget.event_generate(ev)
            return "break"
        return None

    menu = tk.Menu(root, tearoff=0, bg="#191D21", fg="#E8EAED", activebackground="#00A89F",
                   activeforeground="#0B0D0F", bd=0)
    target = {"w": None}
    for label, ev in (("ตัด", "<<Cut>>"), ("คัดลอก", "<<Copy>>"), ("วาง", "<<Paste>>")):
        menu.add_command(label=label, command=lambda ev=ev: target["w"] and target["w"].event_generate(ev))
    menu.add_separator()
    menu.add_command(label="เลือกทั้งหมด", command=lambda: target["w"] and (
        target["w"].select_range(0, "end") if isinstance(target["w"], tk.Entry)
        else target["w"].tag_add("sel", "1.0", "end")))

    def on_right(e):
        target["w"] = e.widget
        try:
            e.widget.focus_set()
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    for cls in ("Entry", "Text"):
        root.bind_class(cls, "<Control-KeyPress>", on_ctrl, add="+")
        root.bind_class(cls, "<Button-3>", on_right, add="+")
