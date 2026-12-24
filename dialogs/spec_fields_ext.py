# -*- coding: utf-8 -*-
"""Дополнительные поля карточки счёта: Дата счёта и Плательщик."""
import tkinter as tk
from tkinter import ttk

DFMT = "%d.%m.%Y"


def _norm(v):
    from datetime import datetime as _dt
    t = str(v or "").strip()
    if not t:
        return ""
    for f in (DFMT, "%d-%m-%y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return _dt.strptime(t, f).strftime(DFMT)
        except ValueError:
            pass
    return t


def _all(w):
    out = []
    def walk(x):
        for c in x.winfo_children():
            out.append(c)
            walk(c)
    walk(w)
    return out


def attach(win, args=(), kwargs=None):
    kwargs = kwargs or {}
    db, data, spec_id = None, {}, None
    for a in list(args) + list(kwargs.values()):
        if hasattr(a, "conn") and db is None:
            db = a
        elif isinstance(a, dict):
            data = dict(a)
            spec_id = a.get("id")
    if db is None:
        return False
    conn = db.conn

    form, btn = None, None
    for w in _all(win):
        if isinstance(w, (ttk.Label, tk.Label)):
            try:
                if str(w.cget("text")).strip().rstrip(":").strip().lower() == "поставщик":
                    form = w.master
            except Exception:
                pass
        if isinstance(w, (ttk.Button, tk.Button)):
            try:
                if str(w.cget("text")).strip() == "Сохранить":
                    btn = w
            except Exception:
                pass
    if form is None or btn is None:
        return False

    rows = []
    for c in form.winfo_children():
        try:
            gi = c.grid_info()
            if gi:
                rows.append(int(gi.get("row", 0)))
        except Exception:
            pass
    base = (max(rows) + 1) if rows else 0

    project = ""
    try:
        pid = data.get("project_id")
        if pid:
            r = conn.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()
            project = r[0] if r else ""
    except Exception:
        pass

    try:
        from dialogs.pru_inline import PAYERS, DEFAULT_PAYER, payer_get, payer_set
    except Exception:
        PAYERS = ['ООО "ПК "АМИС"', 'ООО "ВЕКТОР ГРУПП"']
        DEFAULT_PAYER = PAYERS[1]
        payer_get = lambda c, p, s: ""
        payer_set = lambda c, p, s, v: None

    ttk.Label(form, text="Дата счёта:").grid(row=base, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
    try:
        from dialogs.date_entry import DateEntry
        e_date = DateEntry(form, width=12)
    except Exception:
        e_date = ttk.Entry(form, width=14)
    e_date.delete(0, tk.END)
    _cur = _norm(data.get("invoice_date"))
    if not _cur and not spec_id:
        _cur = __import__("datetime").datetime.now().strftime(DFMT)
    e_date.insert(0, _cur)
    e_date.grid(row=base, column=1, sticky="w", pady=(6, 0))

    ttk.Label(form, text="Плательщик:").grid(row=base + 1, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
    c_pay = ttk.Combobox(form, values=PAYERS, state="readonly", width=26)
    cur = ""
    if spec_id:
        try:
            cur = payer_get(conn, project, spec_id)
        except Exception:
            cur = ""
    c_pay.set(cur if cur in PAYERS else DEFAULT_PAYER)
    c_pay.grid(row=base + 1, column=1, columnspan=3, sticky="w", pady=(6, 0))

    parent = win.master
    orig = str(btn.cget("command"))

    def new_save():
        inv = _norm(e_date.get())
        pay = c_pay.get().strip()
        if orig:
            try:
                win.tk.call(orig)
            except Exception as e:
                print("[spec_fields] save:", e)
                return
        res = getattr(win, "result", None)
        if isinstance(res, dict) and inv:
            res["invoice_date"] = inv
        try:
            saved = not win.winfo_exists()
        except Exception:
            saved = True
        if not saved:
            return
        if spec_id:
            def _apply(sid=spec_id, val=inv, p=project, pv=pay):
                try:
                    if val:
                        conn.execute("UPDATE purchase_specifications SET invoice_date=? WHERE id=?",
                                     (val, sid))
                        print("[spec_fields] дата счёта #%s = %s" % (sid, val))
                    payer_set(conn, p, sid, pv)
                    conn.commit()
                except Exception as e:
                    print("[spec_fields]", e)
            _apply()
            try:
                parent.after(450, _apply)
            except Exception:
                pass
        else:
            def apply_latest():
                try:
                    r = conn.execute("SELECT id, project_id FROM purchase_specifications "
                                     "ORDER BY id DESC LIMIT 1").fetchone()
                    if not r:
                        return
                    sid, pid = r[0], r[1]
                    if inv:
                        conn.execute("UPDATE purchase_specifications SET invoice_date=? WHERE id=?",
                                     (inv, sid))
                    pr = conn.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()
                    payer_set(conn, pr[0] if pr else "", sid, pay)
                    conn.commit()
                except Exception as e:
                    print("[spec_fields latest]", e)
            try:
                parent.after(500, apply_latest)
            except Exception:
                apply_latest()

    btn.configure(command=new_save)
    return True
