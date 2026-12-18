# -*- coding: utf-8 -*-
"""Плательщик для ЗАКУПОК РОССИИ: два допустимых значения."""
import tkinter as tk
from tkinter import ttk

PAYERS = ['ООО "ПК "АМИС"', 'ООО "ВЕКТОР ГРУПП"']
DEFAULT = PAYERS[1]


def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pru_payer (
        project TEXT NOT NULL, num TEXT NOT NULL, payer TEXT DEFAULT '',
        PRIMARY KEY (project, num))""")
    conn.commit()


def get(conn, project, num):
    try:
        r = conn.execute("SELECT payer FROM pru_payer WHERE project=? AND num=?",
                         (str(project or ""), str(num))).fetchone()
        return (r["payer"] or "") if r else ""
    except Exception:
        return ""


def put(conn, project, num, payer):
    ensure(conn)
    conn.execute("INSERT OR REPLACE INTO pru_payer (project,num,payer) VALUES (?,?,?)",
                 (str(project or ""), str(num), payer))
    conn.commit()


def install(tab, tree, get_project, get_num, reload_fn=None):
    """Колонка Плательщик первой + выпадающий список по двойному клику."""
    conn = tab.db_manager.conn
    ensure(conn)
    try:
        cols = list(tree["columns"])
    except Exception:
        return
    if "payer" not in cols:
        tree["columns"] = cols + ["payer"]
        tree.heading("payer", text="Плательщик")
        tree.column("payer", width=190, anchor="w", stretch=False)
    tree["displaycolumns"] = ["payer"] + [c for c in cols if c != "payer"]

    orig_insert = tree.insert

    def ins(parent, index, iid=None, **kw):
        vals = list(kw.get("values") or ())
        res = orig_insert(parent, index, iid=iid, **kw)
        try:
            num = get_num(vals, res)
            if num is not None:
                p = get(conn, get_project(), num)
                tree.set(res, "payer", p or DEFAULT)
        except Exception:
            pass
        return res
    tree.insert = ins

    def edit_iid(iid):
        vals = tree.item(iid).get("values") or ()
        num = get_num(vals, iid)
        if num is None:
            return
        box = None
        try:
            tree.see(iid)
            box = tree.bbox(iid, "#1")
        except Exception:
            pass
        cur = tree.set(iid, "payer") or DEFAULT
        if box:
            x, y, w, h = box
            fr = ttk.Frame(tree)
            fr.place(x=x, y=y, width=max(w, 190), height=h)
            cb = ttk.Combobox(fr, values=PAYERS, state="readonly")
            cb.set(cur if cur in PAYERS else DEFAULT)
            cb.pack(fill="both", expand=True)
            cb.focus_set()

            def ok(ev=None):
                v = cb.get()
                put(conn, get_project(), num, v)
                fr.destroy()
                tree.set(iid, "payer", v)
                if reload_fn:
                    try:
                        reload_fn()
                    except Exception:
                        pass
            cb.bind("<<ComboboxSelected>>", ok)
            cb.bind("<Return>", ok)
            cb.bind("<Escape>", lambda e: fr.destroy())
            cb.bind("<FocusOut>", lambda e: fr.destroy())
        else:
            win = tk.Toplevel(tab)
            win.title("Плательщик")
            win.geometry("360x110")
            win.transient(tab)
            cb = ttk.Combobox(win, values=PAYERS, state="readonly", width=34)
            cb.set(cur if cur in PAYERS else DEFAULT)
            cb.pack(padx=12, pady=12)

            def ok2():
                put(conn, get_project(), num, cb.get())
                win.destroy()
                tree.set(iid, "payer", cb.get())
            ttk.Button(win, text="Сохранить", command=ok2).pack()
            win.grab_set()

    tab._pru_edit_payer = edit_iid
    old = tree.bind("<Double-1>")
    old_fn = getattr(tab, "_pru_old_dbl", None)

    def dbl(e):
        try:
            if tree.identify_region(e.x, e.y) != "cell":
                return
            iid = tree.identify_row(e.y)
            col = tree.identify_column(e.x)
            disp = list(tree["displaycolumns"])
            if disp == ["#all"]:
                disp = list(tree["columns"])
            key = disp[int(col[1:]) - 1]
            if key == "payer" and iid:
                edit_iid(iid)
                return "break"
        except Exception:
            pass
        if old_fn:
            try:
                return old_fn(e)
            except Exception:
                return
        return
    tree.bind("<Double-1>", dbl)


def add_button(tab, tree):
    host = None
    for name in ("btn_frame", "bf", "bar", "toolbar", "btns", "top_bar", "bf1"):
        w = getattr(tab, name, None)
        if w is not None and hasattr(w, "winfo_class"):
            host = w
            break
    if host is None:
        host = tree.master
    b = ttk.Button(host, text="Плательщик",
                   command=lambda: (tree.selection() and
                                    tab._pru_edit_payer(tree.selection()[0])))
    try:
        b.pack(side=tk.LEFT, padx=3)
    except Exception:
        try:
            b.grid(row=0, column=99, padx=3, sticky="w")
        except Exception:
            pass
    return b
