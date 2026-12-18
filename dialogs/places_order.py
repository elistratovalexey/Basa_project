# -*- coding: utf-8 -*-
"""Порядок мест заявки: кнопки ▲▼, Alt+↑/↓, перетаскивание мышью."""
import tkinter as tk
from tkinter import ttk, messagebox

NEED = {"weight", "length", "width", "height"}


def ensure_pos(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(transport_items)")}
    if "pos" not in cols:
        conn.execute("ALTER TABLE transport_items ADD COLUMN pos INTEGER DEFAULT 0")
        conn.commit()
    conn.execute("""UPDATE transport_items SET pos=id
                    WHERE IFNULL(pos,0)=0""")
    conn.commit()


def ordered_items(conn, oid):
    ensure_pos(conn)
    return [dict(r) for r in conn.execute(
        "SELECT * FROM transport_items WHERE order_id=? ORDER BY pos, id", (oid,))]


def _ids(tv):
    return [i for i in tv.get_children("") if str(i) != "__sum"]


def _rid(tv, iid):
    try:
        return int(iid)
    except Exception:
        for v in (tv.item(iid).get("values") or ()):
            try:
                return int(str(v).strip())
            except Exception:
                continue
    return None


def _save_order(conn, tv):
    for n, iid in enumerate(_ids(tv), start=1):
        rid = _rid(tv, iid)
        if rid:
            conn.execute("UPDATE transport_items SET pos=? WHERE id=?", (n, rid))
    conn.commit()


def move(conn, tv, delta):
    sel = tv.selection()
    if not sel:
        return False
    iid = sel[0]
    items = _ids(tv)
    if iid not in items:
        return False
    i = items.index(iid)
    j = i + delta
    if j < 0 or j >= len(items):
        return False
    tv.move(iid, "", j)
    _save_order(conn, tv)
    tv.selection_set(iid)
    tv.see(iid)
    return True


def find_trees(win):
    out = []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, ttk.Treeview):
                try:
                    cols = {str(x) for x in c["columns"]}
                except Exception:
                    cols = set()
                if NEED <= cols:
                    out.append(c)
            walk(c)
    walk(win)
    return out


def _panel(win, tv):
    host = None

    def walk(w):
        nonlocal host
        for c in w.winfo_children():
            if isinstance(c, ttk.Button):
                try:
                    t = str(c.cget("text"))
                except Exception:
                    t = ""
                if "место" in t.lower() and host is None:
                    host = w
            walk(c)
    walk(win)
    return host if host is not None else tv.master


def install(win, owner):
    """Навешивает управление порядком на все таблицы мест внутри окна."""
    conn = getattr(owner, "conn", None) or getattr(getattr(owner, "db", None), "conn", None)
    if conn is None:
        return 0
    ensure_pos(conn)
    n = 0
    for tv in find_trees(win):
        if getattr(tv, "_order_ready", False):
            continue
        tv._order_ready = True
        host = _panel(win, tv)
        bf = ttk.Frame(host)
        try:
            bf.pack(side=tk.LEFT, padx=(6, 0))
        except Exception:
            try:
                bf.grid(row=0, column=90, padx=6, sticky="w")
            except Exception:
                bf = host
        ttk.Button(bf, text="▲", width=3,
                   command=lambda t=tv: move(conn, t, -1)).pack(side=tk.LEFT, padx=1)
        ttk.Button(bf, text="▼", width=3,
                   command=lambda t=tv: move(conn, t, 1)).pack(side=tk.LEFT, padx=1)

        for seq, d in (("<Alt-Up>", -1), ("<Alt-Down>", 1),
                       ("<Control-Up>", -1), ("<Control-Down>", 1)):
            tv.bind(seq, lambda e, t=tv, dd=d: (move(conn, t, dd), "break")[1], add="+")

        st = {"iid": None, "y": 0, "moved": False}

        def press(e, t=tv):
            st["iid"] = t.identify_row(e.y)
            st["y"] = e.y
            st["moved"] = False

        def motion(e, t=tv):
            if not st["iid"]:
                return
            if abs(e.y - st["y"]) > 6:
                st["moved"] = True
                tgt = t.identify_row(e.y)
                if tgt and tgt != st["iid"] and str(tgt) != "__sum":
                    items = _ids(t)
                    if st["iid"] in items and tgt in items:
                        t.move(st["iid"], "", items.index(tgt))
                        t.selection_set(st["iid"])

        def release(e, t=tv):
            if st["iid"] and st["moved"]:
                _save_order(conn, t)
                t.selection_set(st["iid"])
            st["iid"] = None
            st["moved"] = False

        tv.bind("<ButtonPress-1>", press, add="+")
        tv.bind("<B1-Motion>", motion, add="+")
        tv.bind("<ButtonRelease-1>", release, add="+")
        n += 1
    return n
