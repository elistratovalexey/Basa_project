# -*- coding: utf-8 -*-
"""Автоподстановка телефона по контакту: работает с любой раскладкой карточки."""
import tkinter as tk
from tkinter import ttk


def lookup(conn, org, contact):
    """Телефон: справочник организации -> любой контакт с ФИО -> история заявок."""
    contact = str(contact or "").strip()
    if not contact:
        return ""
    try:
        r = conn.execute(
            "SELECT c.phone FROM transport_contacts c JOIN transport_orgs o ON o.id=c.org_id "
            "WHERE o.name=? AND c.name=? AND IFNULL(c.phone,'')<>'' LIMIT 1",
            (org, contact)).fetchone()
        if r:
            return str(r[0]).strip()
    except Exception:
        pass
    try:
        r = conn.execute("SELECT phone FROM transport_contacts WHERE name=? "
                         "AND IFNULL(phone,'')<>'' ORDER BY id DESC LIMIT 1", (contact,)).fetchone()
        if r:
            return str(r[0]).strip()
    except Exception:
        pass
    for side in ("from", "to"):
        try:
            r = conn.execute(
                "SELECT %s_phone FROM transport_orders WHERE %s_contact=? "
                "AND IFNULL(%s_phone,'')<>'' ORDER BY id DESC LIMIT 1" % (side, side, side),
                (contact,)).fetchone()
            if r:
                return str(r[0]).strip()
        except Exception:
            pass
    return ""


def _labelled(win):
    """Виджеты, стоящие справа от подписей в одной сетке."""
    rows = {}

    def walk(w):
        for c in w.winfo_children():
            try:
                gi = c.grid_info()
            except Exception:
                gi = {}
            if gi:
                key = (str(w), str(gi.get("row")))
                rows.setdefault(key, []).append((c, gi))
            walk(c)
    walk(win)
    out = []
    for key, items in rows.items():
        labs = [(c, g) for c, g in items if isinstance(c, (ttk.Label, tk.Label))]
        flds = [(c, g) for c, g in items
                if isinstance(c, (ttk.Entry, tk.Entry, ttk.Combobox, ttk.Frame))]
        for lc, lg in labs:
            try:
                txt = str(lc.cget("text")).lower()
            except Exception:
                continue
            best = None
            for fc, fg in flds:
                try:
                    if int(fg.get("column", 0)) > int(lg.get("column", 0)):
                        if best is None or int(fg.get("column", 0)) < int(best[1].get("column", 0)):
                            best = (fc, fg)
                except Exception:
                    continue
            if best:
                out.append((txt, best[0], lc.master))
    return out


def _combo_of(w):
    if isinstance(w, ttk.Combobox):
        return w
    if isinstance(w, (ttk.Frame, tk.Frame)):
        for c in w.winfo_children():
            if isinstance(c, ttk.Combobox):
                return c
    return None


def _entry_of(w):
    if isinstance(w, (ttk.Entry, tk.Entry)):
        return w
    if isinstance(w, (ttk.Frame, tk.Frame)):
        for c in w.winfo_children():
            if isinstance(c, (ttk.Entry, tk.Entry)):
                return c
    return None


def install(win, owner):
    conn = getattr(owner, "conn", None) or getattr(getattr(owner, "db", None), "conn", None)
    if conn is None:
        return 0
    groups = {}
    for txt, w, master in _labelled(win):
        g = groups.setdefault(str(master), {})
        if "организация" in txt:
            g["org"] = _combo_of(w)
        elif "контакт" in txt:
            g["contact"] = _combo_of(w)
        elif "телефон" in txt:
            g["phone"] = _entry_of(w)
        elif "адрес" in txt:
            g["addr"] = _combo_of(w)
    n = 0
    for key, g in groups.items():
        cb, ph = g.get("contact"), g.get("phone")
        if cb is None or ph is None or getattr(cb, "_phone_hooked", False):
            continue
        cb._phone_hooked = True
        org_cb = g.get("org")

        def fill(e=None, c=cb, p=ph, o=org_cb):
            try:
                name = c.get()
                org = o.get() if o is not None else ""
                val = lookup(conn, org, name)
                if val:
                    p.delete(0, tk.END)
                    p.insert(0, val)
            except Exception:
                pass
        cb.bind("<<ComboboxSelected>>", fill, add="+")
        cb.bind("<FocusOut>", fill, add="+")
        cb.bind("<Return>", fill, add="+")
        if org_cb is not None and not getattr(org_cb, "_org_hooked", False):
            org_cb._org_hooked = True

            def on_org(e=None, o=org_cb, c=cb, p=ph, a=g.get("addr")):
                try:
                    org = o.get()
                    r = conn.execute("SELECT id FROM transport_orgs WHERE name=?", (org,)).fetchone()
                    if not r:
                        return
                    oid = r[0]
                    addrs = [x[0] for x in conn.execute(
                        "SELECT address FROM transport_addresses WHERE org_id=? ORDER BY address", (oid,))]
                    cs = list(conn.execute(
                        "SELECT name, phone FROM transport_contacts WHERE org_id=? ORDER BY name", (oid,)))
                    if a is not None:
                        a["values"] = addrs
                        if addrs:
                            a.set(addrs[0])
                    c["values"] = [x[0] for x in cs]
                    if cs:
                        c.set(cs[0][0])
                        val = str(cs[0][1] or "").strip() or lookup(conn, org, cs[0][0])
                        if val:
                            p.delete(0, tk.END)
                            p.insert(0, val)
                except Exception:
                    pass
            org_cb.bind("<<ComboboxSelected>>", on_org, add="+")
        n += 1
    return n


def hook(owner):
    """Подключает автоподстановку ко всем открывающимся окнам."""
    def on_map(event):
        w = event.widget
        if not isinstance(w, (tk.Toplevel, tk.Tk)):
            return
        try:
            w.after(180, lambda: install(w, owner))
        except Exception:
            pass
    try:
        owner.bind_class("Toplevel", "<Map>", on_map, add="+")
    except Exception:
        pass
    try:
        owner.after(250, lambda: install(owner, owner))
    except Exception:
        pass
