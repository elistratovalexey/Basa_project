# -*- coding: utf-8 -*-
"""Дополнительные поля карточки счёта: Дата счёта, Плательщик, Сумма без НДС."""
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


def _n(v):
    try:
        return float(str(v or 0).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def _fmt(v):
    return ("%.2f" % v).rstrip("0").rstrip(".") if v else ""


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
        print("[spec_fields] не найден db_manager в аргументах")
        return False
    conn = db.conn

    btn, anchor = None, None
    labels = {}
    for w in _all(win):
        if isinstance(w, (ttk.Label, tk.Label)):
            try:
                t = str(w.cget("text")).strip().rstrip(":").strip().lower()
                labels[t] = w
                if t == "поставщик":
                    anchor = w
            except Exception:
                pass
        if isinstance(w, (ttk.Button, tk.Button)):
            try:
                if str(w.cget("text")).strip() == "Сохранить":
                    btn = w
            except Exception:
                pass
    if btn is None:
        print("[spec_fields] не найдена кнопка Сохранить")
        return False
    if anchor is None:
        anchor = labels.get("наименование") or labels.get("сумма")

    def field_of(name):
        lw = labels.get(name)
        if lw is None:
            return None
        best = None
        for c in lw.master.winfo_children():
            if not isinstance(c, (ttk.Entry, tk.Entry, ttk.Combobox, ttk.Frame)):
                continue
            try:
                gi, gl = c.grid_info(), lw.grid_info()
                if not gi or not gl:
                    continue
                if str(gi.get("row")) == str(gl.get("row")) and int(gi.get("column", 0)) > int(gl.get("column", 0)):
                    if best is None or int(gi.get("column", 0)) < int(best.grid_info().get("column", 0)):
                        best = c
            except Exception:
                continue
        if isinstance(best, (ttk.Frame, tk.Frame)):
            for c in best.winfo_children():
                if isinstance(c, (ttk.Entry, tk.Entry, ttk.Combobox)):
                    return c
        return best

    e_total = field_of("сумма")

    try:
        from dialogs.spec_vat import vat_rate
        rate = vat_rate(conn)
    except Exception:
        rate = 22.0
    k = 1 + rate / 100.0

    # --- контейнер и менеджер геометрии берём от формы, а не от кнопок ---
    host = anchor.master if anchor is not None else btn.master
    mgr = "pack"
    base = 0
    if anchor is not None:
        try:
            mgr = anchor.winfo_manager() or "pack"
        except Exception:
            mgr = "pack"
    if mgr == "grid":
        rows = []
        for c in host.winfo_children():
            try:
                gi = c.grid_info()
                if gi:
                    rows.append(int(gi.get("row", 0)))
            except Exception:
                pass
        base = (max(rows) + 1) if rows else 0

    title = "Дата счёта · Плательщик · Сумма без НДС (НДС %g%%)" % rate
    box, placed = None, False
    # 1) контейнер кнопки «Сохранить» — там уже успешно встаёт «Отправить задачу»
    try:
        bhost = btn.master
        bmgr = btn.winfo_manager() or "pack"
        box = ttk.LabelFrame(bhost, text=title, padding=6)
        if bmgr == "grid":
            gi = btn.grid_info()
            box.grid(row=int(gi.get("row", 0)) + 1, column=0, columnspan=12,
                     sticky="ew", pady=(8, 0))
        else:
            box.pack(side=tk.BOTTOM, fill="x", pady=(8, 0))
        placed = True
        print("[spec_fields] блок размещён в контейнере кнопок (%s)" % bmgr)
    except Exception as e:
        print("[spec_fields] контейнер кнопок:", e)
        try:
            box.destroy()
        except Exception:
            pass
        box = None
    # 2) форма
    if not placed:
        try:
            box = ttk.LabelFrame(host, text=title, padding=6)
            if mgr == "grid":
                box.grid(row=base, column=0, columnspan=8, sticky="ew", pady=(8, 0))
            else:
                box.pack(fill="x", padx=10, pady=(8, 0))
            placed = True
            print("[spec_fields] блок размещён в форме (%s)" % mgr)
        except Exception as e:
            print("[spec_fields] форма:", e)
            try:
                box.destroy()
            except Exception:
                pass
            box = None
    # 3) окно
    if not placed:
        try:
            box = ttk.LabelFrame(win, text=title, padding=6)
            box.pack(side=tk.BOTTOM, fill="x", padx=10, pady=8)
            placed = True
            print("[spec_fields] блок размещён в окне")
        except Exception as e:
            print("[spec_fields] окно:", e)
            return False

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

    ttk.Label(box, text="Дата счёта:").grid(row=0, column=0, sticky="w", padx=(0, 5), pady=2)
    try:
        from dialogs.date_entry import DateEntry
        e_date = DateEntry(box, width=12)
    except Exception:
        e_date = ttk.Entry(box, width=14)
    _cur = _norm(data.get("invoice_date"))
    if not _cur and not spec_id:
        _cur = __import__("datetime").datetime.now().strftime(DFMT)
    e_date.delete(0, tk.END)
    e_date.insert(0, _cur)
    e_date.grid(row=0, column=1, sticky="w", pady=2)

    ttk.Label(box, text="Сумма без НДС:").grid(row=0, column=2, sticky="e", padx=(16, 5))
    e_novat = ttk.Entry(box, width=16)
    _nv = _n(data.get("total_no_vat"))
    if not _nv:
        _t = _n(data.get("total"))
        if _t:
            _nv = round(_t / k, 2)
    e_novat.insert(0, _fmt(_nv))
    e_novat.grid(row=0, column=3, sticky="w")

    ttk.Label(box, text="Плательщик:").grid(row=1, column=0, sticky="w", padx=(0, 5), pady=2)
    c_pay = ttk.Combobox(box, values=PAYERS, state="readonly", width=26)
    cur = ""
    if spec_id:
        try:
            cur = payer_get(conn, project, spec_id)
        except Exception:
            cur = ""
    c_pay.set(cur if cur in PAYERS else DEFAULT_PAYER)
    c_pay.grid(row=1, column=1, columnspan=3, sticky="w", pady=2)

    busy = {"on": False}

    def from_total(ev=None):
        if busy["on"] or e_total is None:
            return
        busy["on"] = True
        try:
            t = _n(e_total.get())
            e_novat.delete(0, tk.END)
            if t:
                e_novat.insert(0, _fmt(round(t / k, 2)))
        finally:
            busy["on"] = False

    def from_novat(ev=None):
        if busy["on"] or e_total is None:
            return
        busy["on"] = True
        try:
            nv = _n(e_novat.get())
            e_total.delete(0, tk.END)
            if nv:
                e_total.insert(0, _fmt(round(nv * k, 2)))
        finally:
            busy["on"] = False

    if e_total is not None:
        e_total.bind("<KeyRelease>", from_total, add="+")
        e_novat.bind("<KeyRelease>", from_novat, add="+")
        ttk.Button(box, text="← из суммы", width=11, command=from_total).grid(row=0, column=4, padx=(8, 0))
        ttk.Button(box, text="→ в сумму", width=11, command=from_novat).grid(row=0, column=5, padx=(4, 0))

    parent = win.master
    orig = str(btn.cget("command"))

    def new_save():
        inv = _norm(e_date.get())
        pay = c_pay.get().strip()
        nv = _n(e_novat.get())
        if orig:
            try:
                win.tk.call(orig)
            except Exception as e:
                print("[spec_fields] save:", e)
                return
        res = getattr(win, "result", None)
        if isinstance(res, dict):
            if inv:
                res["invoice_date"] = inv
            if nv:
                res["total_no_vat"] = nv
        try:
            saved = not win.winfo_exists()
        except Exception:
            saved = True
        if not saved:
            return
        if spec_id:
            def _apply(sid=spec_id, val=inv, p=project, pv=pay, n=nv):
                try:
                    if val:
                        conn.execute("UPDATE purchase_specifications SET invoice_date=? WHERE id=?", (val, sid))
                    if n:
                        conn.execute("UPDATE purchase_specifications SET total_no_vat=? WHERE id=?", (n, sid))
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
                        conn.execute("UPDATE purchase_specifications SET invoice_date=? WHERE id=?", (inv, sid))
                    if nv:
                        conn.execute("UPDATE purchase_specifications SET total_no_vat=? WHERE id=?", (nv, sid))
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
