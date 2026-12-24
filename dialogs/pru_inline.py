# -*- coding: utf-8 -*-
"""ЗАКУПКИ РОССИЯ: Плательщик + правка всех полей прямо в таблицах."""
import tkinter as tk
from tkinter import ttk, messagebox

PAYERS = ['ООО "ПК "АМИС"', 'ООО "ВЕКТОР ГРУПП"']
DEFAULT_PAYER = PAYERS[1]
UNITS = ["Календарные дни", "Рабочие дни", "Недели", "Месяцы"]
IUNITS = ["шт.", "комп.", "уп.", "м.", "кг.", "л."]
CURS = ["RUB", "USD", "EUR", "CNY", "TRY"]

SPEC_MAP = {"supplier": "supplier", "description": "name", "total_no_vat": "total_no_vat", "total": "total",
            "currency": "currency", "delivery_term": "delivery_term",
            "delivery_unit": "delivery_unit", "payment_date": "payment_date",
            "delivery_date": "delivery_date", "invoice_date": "invoice_date", "paid": "fully_paid",
            "received": "received", "delivery_address": "delivery_address", "note": "note"}
ITEM_MAP = {"name": "name", "quantity": "quantity", "price_no_vat": "price_no_vat", "price": "price", "total_no_vat": "total_no_vat", "total": "total",
            "delivery_term": "delivery_term", "delivery_unit": "delivery_unit"}
NUMS = {"total", "total_no_vat", "quantity", "price", "price_no_vat", "delivery_term"}

DATEK = {"invoice_date", "payment_date", "delivery_date"}


def _norm_date(v):
    """Любой формат -> ДД.ММ.ГГГГ (как хранится в этой вкладке)."""
    from datetime import datetime as _dt
    t = str(v or "").strip()
    if not t:
        return ""
    for f in ("%d.%m.%Y", "%d-%m-%y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return _dt.strptime(t, f).strftime("%d.%m.%Y")
        except ValueError:
            pass
    return t


def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pru_payer (
        project TEXT NOT NULL, num TEXT NOT NULL, payer TEXT DEFAULT '',
        PRIMARY KEY (project, num))""")
    conn.commit()


def payer_get(conn, proj, sid):
    ensure(conn)
    r = conn.execute("SELECT payer FROM pru_payer WHERE project=? AND num=?",
                     (str(proj or ""), str(sid))).fetchone()
    return (r[0] if r else "") or DEFAULT_PAYER


def payer_set(conn, proj, sid, val):
    ensure(conn)
    conn.execute("INSERT OR REPLACE INTO pru_payer (project,num,payer) VALUES (?,?,?)",
                 (str(proj or ""), str(sid), val))
    conn.commit()


def _suppliers(db):
    out = []
    for m in ("get_suppliers", "get_all_suppliers"):
        fn = getattr(db, m, None)
        if callable(fn):
            try:
                for r in fn():
                    d = dict(r)
                    v = d.get("name") or d.get("supplier") or ""
                    if v:
                        out.append(str(v))
                if out:
                    return sorted(set(out))
            except Exception:
                pass
    for t in ("suppliers", "purchase_suppliers"):
        try:
            out += [r[0] for r in db.conn.execute("SELECT name FROM %s ORDER BY name" % t) if r[0]]
        except Exception:
            pass
    try:
        out += [r[0] for r in db.conn.execute(
            "SELECT DISTINCT supplier FROM purchase_specifications WHERE IFNULL(supplier,'')<>''")]
    except Exception:
        pass
    return sorted(set(out))


def _addresses(db):
    for t in ("delivery_addresses", "purchase_delivery_addresses"):
        try:
            return [r[0] for r in db.conn.execute("SELECT address FROM %s ORDER BY address" % t) if r[0]]
        except Exception:
            pass
    return []


def install(tab):
    db = tab.db_manager
    conn = db.conn
    ensure(conn)
    proj = lambda: getattr(tab.app, "current_project", "") or ""
    ed = {"w": None}

    def kill():
        if ed["w"] is not None:
            try:
                ed["w"].destroy()
            except Exception:
                pass
            ed["w"] = None

    def make(tree, table, mapping, id_index, reload_fn, extra=None):
        def handler(e):
            if tree.identify_region(e.x, e.y) != "cell":
                return
            iid = tree.identify_row(e.y)
            col = tree.identify_column(e.x)
            if not iid or not col:
                return
            if "total_row" in (tree.item(iid).get("tags") or ()):
                return
            disp = list(tree["displaycolumns"])
            if disp == ["#all"]:
                disp = list(tree["columns"])
            key = disp[int(col[1:]) - 1]
            if key == "id" or key == "number":
                return
            box = tree.bbox(iid, col)
            if not box:
                return
            x, y, w, h = box
            kill()
            vals = list(tree.item(iid)["values"])
            rid = vals[id_index]
            cur = vals[disp.index(key)]

            def commit(v):
                kill()
                if key == "payer":
                    payer_set(conn, proj(), rid, v)
                else:
                    f = mapping.get(key)
                    if not f:
                        return
                    if key in ("paid", "received"):
                        v = 1 if str(v).strip() in ("✓", "1", "True", "да") else 0
                    elif f in NUMS:
                        try:
                            v = float(str(v).replace(" ", "").replace(",", "."))
                        except ValueError:
                            v = 0
                    elif f in DATEK:
                        v = _norm_date(v)
                    conn.execute("UPDATE %s SET %s=? WHERE id=?" % (table, f), (v, rid))
                    conn.commit()
                    if table == "purchase_spec_items" and f in ("quantity", "price"):
                        r = conn.execute("SELECT quantity,price FROM purchase_spec_items WHERE id=?",
                                         (rid,)).fetchone()
                        if r:
                            conn.execute("UPDATE purchase_spec_items SET total=? WHERE id=?",
                                         (round((r[0] or 0) * (r[1] or 0), 2), rid))
                            conn.commit()
                if extra:
                    try:
                        extra()
                    except Exception:
                        pass
                try:
                    reload_fn()
                except Exception:
                    pass
                if tree.exists(str(iid)):
                    tree.selection_set(str(iid))

            opts = None
            if key == "payer":
                opts = PAYERS
            elif key in ("paid", "received"):
                opts = ["✓", ""]
            elif key == "currency":
                opts = CURS
            elif key == "delivery_unit":
                opts = UNITS if table == "purchase_specifications" else IUNITS
            elif key == "supplier":
                opts = _suppliers(db)
            elif key == "delivery_address":
                opts = _addresses(db)
            if opts is not None:
                fr = ttk.Frame(tree)
                fr.place(x=x, y=y, width=max(w, 180), height=h)
                cb = ttk.Combobox(fr, values=opts,
                                  state="readonly" if key in ("payer", "paid", "received", "currency") else "normal")
                cb.set(str(cur))
                cb.pack(side=tk.LEFT, fill="both", expand=True)
                ttk.Button(fr, text="✓", width=2, command=lambda: commit(cb.get())).pack(side=tk.RIGHT)
                cb.focus_set()
                cb.bind("<Return>", lambda ev: commit(cb.get()))
                cb.bind("<<ComboboxSelected>>", lambda ev: commit(cb.get()))
                cb.bind("<Escape>", lambda ev: kill())
                ed["w"] = fr
                return
            if key in DATEK:
                try:
                    from dialogs.date_entry import DateEntry
                    ent = DateEntry(tree, width=10)
                except Exception:
                    ent = ttk.Entry(tree)
                ent.delete(0, tk.END)
                ent.insert(0, _norm_date(cur))
                ent.place(x=x, y=y, width=w + 34, height=h)
                ent.focus_set()
                ent.bind("<Return>", lambda ev: commit(ent.get()))
                ent.bind("<Tab>", lambda ev: commit(ent.get()))
                ent.bind("<Escape>", lambda ev: kill())
                if hasattr(ent, "entry"):
                    _orig_set = ent.set

                    def _set_commit(v, w=ent, f=_orig_set):
                        f(v)
                        commit(w.get())
                    ent.set = _set_commit
                else:
                    ent.bind("<FocusOut>", lambda ev: commit(ent.get()))
                ed["w"] = ent
                return
            ent = ttk.Entry(tree)
            ent.insert(0, str(cur))
            ent.select_range(0, tk.END)
            ent.place(x=x, y=y, width=w, height=h)
            ent.focus_set()
            ent.bind("<Return>", lambda ev: commit(ent.get()))
            ent.bind("<Tab>", lambda ev: commit(ent.get()))
            ent.bind("<Escape>", lambda ev: kill())
            ent.bind("<FocusOut>", lambda ev: commit(ent.get()))
            ed["w"] = ent
        tree.bind("<Double-1>", handler)

    make(tab.spec_tree, "purchase_specifications", SPEC_MAP, 2, tab.load_specs)
    make(tab.items_tree, "purchase_spec_items", ITEM_MAP, 0, tab.load_purchase_spec_items)

    host = None
    for f in tab.spec_tree.master.winfo_children():
        if isinstance(f, ttk.Frame):
            for b in f.winfo_children():
                if isinstance(b, ttk.Button) and str(b.cget("text")) == "Редактировать":
                    host = f
                    break
        if host:
            break
    if host is not None:
        ttk.Button(host, text="Оплаты",
                   command=lambda: tab.on_double_click_spec(None)).pack(side=tk.LEFT, padx=5)
