# -*- coding: utf-8 -*-
"""Поиск юридического лица: справочник + DaData. Ошибки показываются, а не глотаются."""
import json
import threading
import urllib.error
import urllib.request
import tkinter as tk
from tkinter import ttk, messagebox

DADATA_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/party"


# ---------- токен: только главный поток ----------
def read_token(conn):
    tok = ""
    try:
        r = conn.execute("SELECT dadata_token FROM transport_settings WHERE id=1").fetchone()
        tok = (r[0] if r else "") or ""
    except Exception:
        tok = ""
    tok = tok.strip()
    if tok.lower().startswith("token "):
        tok = tok[6:].strip()
    return tok


def save_token(conn, tok):
    tok = (tok or "").strip()
    if tok.lower().startswith("token "):
        tok = tok[6:].strip()
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS transport_settings "
                     "(id INTEGER PRIMARY KEY, dadata_token TEXT DEFAULT '')")
        conn.execute("INSERT OR IGNORE INTO transport_settings (id) VALUES (1)")
        conn.execute("UPDATE transport_settings SET dadata_token=? WHERE id=1", (tok,))
        conn.commit()
        return True
    except Exception:
        return False


def inn_valid(inn):
    d = "".join(ch for ch in str(inn or "") if ch.isdigit())
    if len(d) == 10:
        w = (2, 4, 10, 3, 5, 9, 4, 6, 8)
        return sum(w[i] * int(d[i]) for i in range(9)) % 11 % 10 == int(d[9])
    if len(d) == 12:
        w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
        n1 = sum(w1[i] * int(d[i]) for i in range(10)) % 11 % 10
        n2 = sum(w2[i] * int(d[i]) for i in range(11)) % 11 % 10
        return n1 == int(d[10]) and n2 == int(d[11])
    return False


# ---------- локальный справочник: главный поток ----------
def local_search(conn, q, limit=15):
    out = []
    try:
        like = "%" + str(q).strip() + "%"
        for r in conn.execute(
                "SELECT name, inn, kpp, ogrn, legal_address FROM transport_orgs "
                "WHERE name LIKE ? OR inn LIKE ? ORDER BY name LIMIT ?", (like, like, limit)):
            out.append({"name": r[0] or "", "inn": r[1] or "", "kpp": r[2] or "",
                        "ogrn": r[3] or "", "address": r[4] or "", "status": "",
                        "src": "справочник"})
    except Exception:
        pass
    return out


# ---------- сеть: без обращения к БД, можно в потоке ----------
def suggest(query, token, count=15):
    """Возвращает (список, текст_ошибки)."""
    token = (token or "").strip()
    if not token:
        return [], "Токен DaData не задан — нажмите «Токен DaData»"
    body = json.dumps({"query": str(query), "count": int(count)}).encode("utf-8")
    req = urllib.request.Request(DADATA_URL, data=body, headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": "Token " + token})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace").strip()[:220]
        except Exception:
            pass
        msg = {400: "400: неверный запрос",
               401: "401: токен не принят",
               403: "403: доступ запрещён — нужен API-ключ (не Secret-ключ), "
                    "подтверждённая почта и активный тариф",
               405: "405: метод не поддерживается",
               429: "429: превышен лимит запросов"}.get(e.code, "HTTP %s" % e.code)
        return [], msg + (" · " + detail if detail else "")
    except Exception as e:
        return [], "сеть: %s: %s" % (type(e).__name__, e)
    out = []
    for s in data.get("suggestions") or []:
        d = s.get("data") or {}
        addr = ((d.get("address") or {}).get("unrestricted_value")
                or (d.get("address") or {}).get("value") or "")
        nm = ((d.get("name") or {}).get("short_with_opf") or s.get("value") or "")
        out.append({"name": nm, "inn": d.get("inn") or "", "kpp": d.get("kpp") or "",
                    "ogrn": d.get("ogrn") or "", "address": addr,
                    "status": ((d.get("state") or {}).get("status") or ""),
                    "src": "DaData"})
    return out, ""


def search(conn, q, limit=15):
    """Синхронный поиск (главный поток). Возвращает (строки, ошибки)."""
    q = str(q or "").strip()
    if len(q) < 2:
        return [], []
    rows = local_search(conn, q, limit)
    errs = []
    remote, err = suggest(q, read_token(conn), limit)
    if err:
        errs.append(err)
    seen = set()
    out = []
    for r in rows + remote:
        key = (r.get("inn") or "") + "|" + (r.get("name") or "").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out[:limit], errs


def search_bg(widget, conn, q, callback):
    """Локально — сразу, сеть — в потоке. callback(rows, errors) в главном потоке."""
    q = str(q or "").strip()
    if len(q) < 2:
        callback([], [])
        return
    local = local_search(conn, q)
    tok = read_token(conn)
    if local:
        callback(local, [])

    def work():
        rows, err = suggest(q, tok)

        def done():
            seen, out = set(), []
            for r in local + rows:
                key = (r.get("inn") or "") + "|" + (r.get("name") or "").lower()
                if key in seen:
                    continue
                seen.add(key)
                out.append(r)
            callback(out, [err] if err else [])
        try:
            widget.after(0, done)
        except Exception:
            pass
    threading.Thread(target=work, daemon=True).start()


def remember(conn, item):
    name = (item.get("name") or "").strip()
    if not name:
        return
    try:
        conn.execute("INSERT OR IGNORE INTO transport_orgs (name) VALUES (?)", (name,))
        conn.execute("UPDATE transport_orgs SET inn=?, kpp=?, ogrn=?, legal_address=? WHERE name=?",
                     (item.get("inn") or "", item.get("kpp") or "",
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
    def __init__(self, entry, conn, on_pick):
        self.e, self.conn, self.on_pick = entry, conn, on_pick
        self.win = self.lb = None
        self.rows = []
        self._job = None
        self._seq = 0
        entry.bind("<KeyRelease>", self._key, add="+")
        entry.bind("<Escape>", lambda e: self.hide(), add="+")

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = self.lb = None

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

        def cb(rows, errs):
            if seq != self._seq or not rows:
                return
            self.show(rows)
        search_bg(self.e, self.conn, q, cb)

    def show(self, rows):
        self.hide()
        self.rows = rows
        w = tk.Toplevel(self.e)
        w.wm_overrideredirect(True)
        w.attributes("-topmost", True)
        try:
            x = self.e.winfo_rootx()
            y = self.e.winfo_rooty() + self.e.winfo_height()
            wd = max(self.e.winfo_width(), 560)
            w.geometry("%dx%d+%d+%d" % (wd, min(26 * len(rows) + 6, 240), x, y))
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
        self.win, self.lb = w, lb


def token_dialog(parent, conn, after=None):
    win = tk.Toplevel(parent)
    win.title("Токен DaData")
    win.geometry("640x300")
    win.transient(parent)
    ttk.Label(win, text="API-ключ DaData (не Secret-ключ):").pack(anchor="w", padx=12, pady=(12, 2))
    te = ttk.Entry(win, width=72)
    te.pack(padx=12)
    cur = read_token(conn)
    te.insert(0, cur)
    ttk.Label(win, foreground="#666", justify="left", wraplength=600,
              text="dadata.ru → Личный кабинет → API ключи → «API-ключ».\n"
                   "Хранится в transport_settings — общий с «ЗАКАЗ ТРАНСПОРТА».\n"
                   "Для подсказок нужен подтверждённый e-mail и доступ к API подсказок."
              ).pack(anchor="w", padx=12, pady=(6, 0))
    lbl = ttk.Label(win, text="", justify="left", wraplength=600)
    lbl.pack(anchor="w", padx=12, pady=(8, 0))

    def test():
        tok = te.get().strip()
        save_token(conn, tok)
        lbl.config(text="проверяю…", foreground="#666")

        def work():
            rows, err = suggest("ВЕКТОР ГРУПП", tok, 3)

            def done():
                if err:
                    lbl.config(text="ОШИБКА: " + err, foreground="#b02a37")
                elif rows:
                    lbl.config(text="Связь есть. Пример: %s · ИНН %s"
                               % (rows[0]["name"], rows[0]["inn"]), foreground="#198754")
                else:
                    lbl.config(text="Запрос прошёл, но список пуст", foreground="#b8860b")
            try:
                win.after(0, done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def ok():
        save_token(conn, te.get())
        win.destroy()
        if after:
            after()
    b = ttk.Frame(win, padding=10); b.pack(fill="x")
    ttk.Button(b, text="Проверить связь", command=test).pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Сохранить", command=ok).pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Закрыть", command=win.destroy).pack(side=tk.RIGHT, padx=4)
    win.grab_set()


def open_finder(parent, conn, on_pick):
    w = tk.Toplevel(parent)
    w.title("Поиск юридического лица")
    w.geometry("980x560")
    w.transient(parent)
    top = ttk.Frame(w, padding=(10, 8)); top.pack(fill="x")
    ttk.Label(top, text="Название или ИНН:").pack(side=tk.LEFT)
    e = ttk.Entry(top, width=44); e.pack(side=tk.LEFT, padx=6)
    e.focus_set()
    lbl = ttk.Label(w, text="", foreground="#0a58ca", justify="left", wraplength=940)
    lbl.pack(anchor="w", padx=12)
    tv = ttk.Treeview(w, columns=("name", "inn", "kpp", "ogrn", "addr", "src"),
                      show="headings", height=15)
    for k, t, wd in (("name", "Наименование", 300), ("inn", "ИНН", 110), ("kpp", "КПП", 90),
                     ("ogrn", "ОГРН", 130), ("addr", "Адрес", 240), ("src", "Источник", 90)):
        tv.heading(k, text=t)
        tv.column(k, width=wd, anchor="w")
    tv.pack(fill="both", expand=True, padx=10, pady=(4, 0))
    rows = {"v": []}

    def run(ev=None):
        q = e.get().strip()
        if len(q) < 2:
            lbl.config(text="введите минимум 2 символа", foreground="#b8860b")
            return
        lbl.config(text="поиск…", foreground="#666")
        for i in tv.get_children():
            tv.delete(i)

        def cb(res, errs):
            rows["v"] = res
            for r in res:
                tv.insert("", tk.END, values=(r.get("name"), r.get("inn"), r.get("kpp"),
                                              r.get("ogrn"), r.get("address"), r.get("src")))
            if errs:
                lbl.config(text=" | ".join(errs) + ("  ·  показано из справочника: %d" % len(res)
                                                   if res else ""), foreground="#b02a37")
            elif res:
                lbl.config(text="найдено: %d" % len(res), foreground="#198754")
            else:
                lbl.config(text="ничего не найдено ни в справочнике, ни в DaData",
                           foreground="#b8860b")
        search_bg(w, conn, q, cb)

    def pick(ev=None):
        s = tv.selection()
        if not s:
            return
        r = rows["v"][tv.index(s[0])]
        remember(conn, r)
        w.destroy()
        on_pick(r)

    bar = ttk.Frame(w, padding=10); bar.pack(fill="x")
    ttk.Button(bar, text="Найти", command=run).pack(side=tk.LEFT, padx=3)
    ttk.Button(bar, text="Выбрать", command=pick).pack(side=tk.LEFT, padx=3)
    ttk.Button(bar, text="Токен DaData",
               command=lambda: token_dialog(w, conn, after=run)).pack(side=tk.LEFT, padx=12)
    ttk.Button(bar, text="Закрыть", command=w.destroy).pack(side=tk.RIGHT, padx=3)
    e.bind("<Return>", run)
    tv.bind("<Double-1>", pick)
    w.bind("<Escape>", lambda ev: w.destroy())
    tok = read_token(conn)
    lbl.config(text=("Токен задан (%d символов). Введите название и нажмите «Найти»." % len(tok))
               if tok else "Токен не задан — нажмите «Токен DaData».",
               foreground="#666" if tok else "#b8860b")
    w.grab_set()
