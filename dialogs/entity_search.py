# -*- coding: utf-8 -*-
"""Поиск юридического лица по названию с выдачей ИНН: локальный справочник + DaData."""
import threading
import tkinter as tk
from tkinter import ttk, messagebox


def _td():
    try:
        from dialogs import transport_dialog as T
        return T
    except Exception:
        try:
            import transport_dialog as T
            return T
        except Exception:
            return None


def token(conn):
    T = _td()
    if T is not None:
        try:
            return T.get_token(conn) or ""
        except Exception:
            pass
    try:
        r = conn.execute("SELECT dadata_token FROM transport_settings WHERE id=1").fetchone()
        return (r[0] if r else "") or ""
    except Exception:
        return ""


def save_token(conn, tok):
    T = _td()
    if T is not None:
        try:
            T.set_token(conn, tok)
            return True
        except Exception:
            pass
    try:
        conn.execute("INSERT OR IGNORE INTO transport_settings (id) VALUES (1)")
        conn.execute("UPDATE transport_settings SET dadata_token=? WHERE id=1", (tok.strip(),))
        conn.commit()
        return True
    except Exception:
        return False


def inn_valid(inn):
    T = _td()
    if T is not None:
        try:
            return bool(T.inn_ok(inn))
        except Exception:
            pass
    d = "".join(ch for ch in str(inn or "") if ch.isdigit())
    return len(d) in (10, 12)


def local_search(conn, q, limit=12):
    out = []
    try:
        like = "%" + str(q).strip() + "%"
        for r in conn.execute(
                "SELECT name, inn, kpp, ogrn, legal_address FROM transport_orgs "
                "WHERE name LIKE ? ORDER BY name LIMIT ?", (like, limit)):
            out.append({"name": r[0] or "", "inn": r[1] or "", "kpp": r[2] or "",
                        "ogrn": r[3] or "", "address": r[4] or "", "status": "",
                        "src": "справочник"})
    except Exception:
        pass
    return out


def remote_search(conn, q, limit=12):
    T = _td()
    tok = token(conn)
    if T is None or not tok:
        return []
    try:
        rows = T.suggest_party(q, tok, count=limit)
        for r in rows:
            r["src"] = "DaData"
        return rows
    except Exception:
        return []


def search(conn, q, limit=12):
    """Сначала справочник, затем DaData; без дублей по ИНН."""
    q = str(q or "").strip()
    if len(q) < 3:
        return []
    out, seen = [], set()
    for r in local_search(conn, q, limit) + remote_search(conn, q, limit):
        key = (r.get("inn") or "") + "|" + (r.get("name") or "").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
        if len(out) >= limit:
            break
    return out


def remember(conn, item):
    """Найденную организацию запоминаем в справочнике транспорта."""
    name = (item.get("name") or "").strip()
    if not name:
        return
    try:
        conn.execute("INSERT OR IGNORE INTO transport_orgs (name) VALUES (?)", (name,))
        conn.execute("UPDATE transport_orgs SET inn=?, kpp=?, ogrn=?, legal_address=? "
                     "WHERE name=?", (item.get("inn") or "", item.get("kpp") or "",
                                      item.get("ogrn") or "", item.get("address") or "", name))
        conn.commit()
    except Exception:
        pass


def _line(r):
    inn = r.get("inn") or "—"
    kpp = (" КПП " + r["kpp"]) if r.get("kpp") else ""
    st = (" · " + r["status"]) if r.get("status") and r["status"] != "ACTIVE" else ""
    return "%s · ИНН %s%s%s" % (r.get("name") or "", inn, kpp, st)


class Suggest:
    """Всплывающие подсказки под полем названия."""

    def __init__(self, entry, conn, on_pick):
        self.e, self.conn, self.on_pick = entry, conn, on_pick
        self.win = None
        self.lb = None
        self.rows = []
        self._job = None
        self._seq = 0
        entry.bind("<KeyRelease>", self._key, add="+")
        entry.bind("<Escape>", lambda e: self.hide(), add="+")
        entry.bind("<FocusOut>", lambda e: self.e.after(200, self.hide), add="+")

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
            self.lb = None

    def _key(self, ev):
        if ev.keysym in ("Return", "Escape", "Up", "Down", "Tab"):
            if ev.keysym == "Down" and self.lb is not None:
                self.lb.focus_set()
                self.lb.selection_set(0)
            return
        q = self.e.get().strip()
        if len(q) < 3:
            self.hide()
            return
        if self._job:
            try:
                self.e.after_cancel(self._job)
            except Exception:
                pass
        self._job = self.e.after(450, lambda: self._run(q))

    def _run(self, q):
        self._seq += 1
        seq = self._seq

        def work():
            rows = search(self.conn, q)

            def done():
                if seq != self._seq or not rows:
                    return
                try:
                    if self.e.focus_get() is not self.e and self.lb is None:
                        return
                except Exception:
                    pass
                self.show(rows)
            try:
                self.e.after(0, done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def show(self, rows):
        self.hide()
        self.rows = rows
        w = tk.Toplevel(self.e)
        w.wm_overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            x = self.e.winfo_rootx()
            y = self.e.winfo_rooty() + self.e.winfo_height()
            wd = max(self.e.winfo_width(), 520)
            w.geometry("%dx%d+%d+%d" % (wd, min(28 * len(rows) + 6, 240), x, y))
        except Exception:
            pass
        lb = tk.Listbox(w, activestyle="dotbox", font=("Arial", 9))
        for r in rows:
            lb.insert(tk.END, _line(r))
        lb.pack(fill="both", expand=True)
        lb.selection_set(0)

        def pick(ev=None):
            s = lb.curselection()
            if not s:
                return
            r = self.rows[s[0]]
            self.hide()
            self.on_pick(r)
        lb.bind("<Return>", pick)
        lb.bind("<Double-1>", pick)
        lb.bind("<Escape>", lambda e: self.hide())
        lb.bind("<FocusOut>", lambda e: self.hide())
        self.win, self.lb = w, lb


def open_finder(parent, conn, on_pick):
    """Окно поиска: название → список с ИНН, КПП, ОГРН, адресом."""
    w = tk.Toplevel(parent)
    w.title("Поиск юридического лица")
    w.geometry("900x520")
    w.transient(parent)
    top = ttk.Frame(w, padding=(10, 8)); top.pack(fill="x")
    ttk.Label(top, text="Название или ИНН:").pack(side=tk.LEFT)
    e = ttk.Entry(top, width=44); e.pack(side=tk.LEFT, padx=6)
    e.focus_set()
    lbl = ttk.Label(top, text="", foreground="#0a58ca"); lbl.pack(side=tk.LEFT, padx=8)
    tv = ttk.Treeview(w, columns=("name", "inn", "kpp", "ogrn", "addr", "src"),
                      show="headings", height=14)
    for k, t, wd in (("name", "Наименование", 300), ("inn", "ИНН", 110), ("kpp", "КПП", 90),
                     ("ogrn", "ОГРН", 130), ("addr", "Адрес", 240), ("src", "Источник", 90)):
        tv.heading(k, text=t)
        tv.column(k, width=wd, anchor="w")
    tv.pack(fill="both", expand=True, padx=10)
    rows = {"v": []}

    def run(ev=None):
        q = e.get().strip()
        if len(q) < 3:
            lbl.config(text="введите минимум 3 символа", foreground="#b8860b")
            return
        lbl.config(text="поиск…", foreground="#666")
        for i in tv.get_children():
            tv.delete(i)

        def work():
            res = search(conn, q, limit=20)

            def done():
                rows["v"] = res
                for r in res:
                    tv.insert("", tk.END, values=(r.get("name"), r.get("inn"), r.get("kpp"),
                                                  r.get("ogrn"), r.get("address"), r.get("src")))
                if res:
                    lbl.config(text="найдено: %d" % len(res), foreground="#198754")
                else:
                    hint = "ничего не найдено"
                    if not token(conn):
                        hint += " · задайте токен DaData для поиска по всей базе"
                    lbl.config(text=hint, foreground="#b02a37")
            try:
                w.after(0, done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def pick(ev=None):
        s = tv.selection()
        if not s:
            return
        r = rows["v"][tv.index(s[0])]
        remember(conn, r)
        w.destroy()
        on_pick(r)

    def set_tok():
        win = tk.Toplevel(w)
        win.title("Токен DaData")
        win.geometry("560x170")
        win.transient(w)
        ttk.Label(win, text="Токен API DaData (suggestions):").pack(anchor="w", padx=12, pady=(12, 2))
        te = ttk.Entry(win, width=64)
        te.pack(padx=12)
        te.insert(0, token(conn))
        ttk.Label(win, foreground="#666", justify="left",
                  text="Бесплатный токен: dadata.ru → Личный кабинет → API ключи.\n"
                       "Хранится в transport_settings, общий с «ЗАКАЗ ТРАНСПОРТА»."
                  ).pack(anchor="w", padx=12, pady=(6, 0))

        def ok():
            if save_token(conn, te.get()):
                messagebox.showinfo("Токен", "Сохранён. Повторите поиск.", parent=win)
                win.destroy()
        ttk.Button(win, text="Сохранить", command=ok).pack(pady=8)
        win.grab_set()

    bar = ttk.Frame(w, padding=10); bar.pack(fill="x")
    ttk.Button(bar, text="Найти", command=run).pack(side=tk.LEFT, padx=3)
    ttk.Button(bar, text="Выбрать", command=pick).pack(side=tk.LEFT, padx=3)
    ttk.Button(bar, text="Токен DaData", command=set_tok).pack(side=tk.LEFT, padx=12)
    ttk.Button(bar, text="Закрыть", command=w.destroy).pack(side=tk.RIGHT, padx=3)
    e.bind("<Return>", run)
    tv.bind("<Double-1>", pick)
    w.bind("<Escape>", lambda ev: w.destroy())
    w.grab_set()
