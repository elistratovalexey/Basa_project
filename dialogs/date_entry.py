# -*- coding: utf-8 -*-
"""Поле даты с кнопкой календаря. Формат дд-мм-гг, без внешних зависимостей."""
import calendar
import tkinter as tk
from tkinter import ttk
from datetime import datetime, date

DFMT = "%d-%m-%y"
MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
          "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
WD = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def parse(v):
    s = str(v or "").strip()
    if not s:
        return None
    for f in (DFMT, "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def fmt(d):
    return d.strftime(DFMT) if d else ""


class _Calendar(tk.Toplevel):
    def __init__(self, owner, on_pick):
        super().__init__(owner)
        self.owner, self.on_pick = owner, on_pick
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        d = parse(owner.get()) or date.today()
        self.y, self.m, self.sel = d.year, d.month, d
        self._build()
        self.update_idletasks()
        self.geometry("+%d+%d" % (owner.winfo_rootx(),
                                  owner.winfo_rooty() + owner.winfo_height()))
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<FocusOut>", self._out)
        self.focus_set()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _out(self, e=None):
        try:
            w = self.focus_get()
            if w is None or not str(w).startswith(str(self)):
                self.destroy()
        except Exception:
            pass

    def _shift(self, n):
        t = self.m - 1 + n
        self.y += t // 12
        self.m = t % 12 + 1
        self._build()

    def _pick(self, d):
        self.on_pick(fmt(d))
        self.destroy()

    def _build(self):
        for w in self.winfo_children():
            w.destroy()
        top = ttk.Frame(self, padding=4)
        top.pack(fill="x")
        ttk.Button(top, text="◀◀", width=3, command=lambda: self._shift(-12)).pack(side=tk.LEFT)
        ttk.Button(top, text="◀", width=3, command=lambda: self._shift(-1)).pack(side=tk.LEFT)
        ttk.Label(top, text="%s %d" % (MONTHS[self.m - 1], self.y),
                  width=17, anchor="center").pack(side=tk.LEFT, expand=True)
        ttk.Button(top, text="▶▶", width=3, command=lambda: self._shift(12)).pack(side=tk.RIGHT)
        ttk.Button(top, text="▶", width=3, command=lambda: self._shift(1)).pack(side=tk.RIGHT)
        g = ttk.Frame(self, padding=(4, 0, 4, 4))
        g.pack()
        for j, wd in enumerate(WD):
            ttk.Label(g, text=wd, width=4, anchor="center",
                      foreground="#b02a37" if j > 4 else "#666666").grid(row=0, column=j)
        for i, week in enumerate(calendar.monthcalendar(self.y, self.m), start=1):
            for j, day in enumerate(week):
                if day == 0:
                    ttk.Label(g, text="", width=4).grid(row=i, column=j)
                    continue
                d = date(self.y, self.m, day)
                kw = {}
                if d == self.sel:
                    kw = {"bg": "#0a58ca", "fg": "white"}
                elif d == date.today():
                    kw = {"bg": "#e8f0fe"}
                tk.Button(g, text=str(day), width=3, relief="flat",
                          command=lambda dd=d: self._pick(dd), **kw).grid(row=i, column=j, padx=1, pady=1)
        bot = ttk.Frame(self, padding=4)
        bot.pack(fill="x")
        ttk.Button(bot, text="Сегодня", command=lambda: self._pick(date.today())).pack(side=tk.LEFT)
        ttk.Button(bot, text="Очистить",
                   command=lambda: (self.on_pick(""), self.destroy())).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT)


class DateEntry(ttk.Frame):
    """Entry + кнопка календаря. Совместим по API с ttk.Entry."""

    def __init__(self, master, width=12, **kw):
        super().__init__(master, **kw)
        self.entry = ttk.Entry(self, width=width)
        self.entry.pack(side=tk.LEFT, fill="both", expand=True)
        self.btn = ttk.Button(self, text="📅", width=3, command=self.open)
        self.btn.pack(side=tk.RIGHT)
        self._cal = None
        self.entry.bind("<FocusOut>", self._norm)
        self.entry.bind("<Return>", self._norm)
        self.entry.bind("<Down>", lambda e: self.open())

    def get(self):
        return self.entry.get()

    def set(self, v):
        d = parse(v)
        self.entry.delete(0, tk.END)
        self.entry.insert(0, fmt(d) if d else str(v or ""))

    def delete(self, *a):
        return self.entry.delete(*a)

    def insert(self, *a):
        return self.entry.insert(*a)

    def bind(self, sequence=None, func=None, add=None):
        if sequence in ("<Destroy>", "<Configure>", "<Map>", "<Unmap>", "<Expose>"):
            return super().bind(sequence, func, add)
        return self.entry.bind(sequence, func, add)

    def focus_set(self):
        return self.entry.focus_set()

    def select_range(self, a, b):
        return self.entry.select_range(a, b)

    def cget(self, key):
        if key == "state":
            return self.entry.cget("state")
        return super().cget(key)

    def configure(self, cnf=None, **kw):
        if "state" in kw:
            self.entry.configure(state=kw.pop("state"))
        if kw:
            super().configure(**kw)

    config = configure

    def _norm(self, e=None):
        d = parse(self.entry.get())
        if d:
            self.entry.delete(0, tk.END)
            self.entry.insert(0, fmt(d))

    def open(self):
        if self._cal is not None:
            try:
                self._cal.destroy()
            except Exception:
                pass
        self._cal = _Calendar(self, self.set)
