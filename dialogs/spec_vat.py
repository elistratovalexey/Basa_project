# -*- coding: utf-8 -*-
"""НДС-колонки и сортировка для ЗАКУПОК РОССИЯ."""
import re
from datetime import datetime


def ensure(conn):
    for tab, col, typ in (("purchase_specifications", "invoice_date", "TEXT DEFAULT ''"),
                          ("purchase_specifications", "total_no_vat", "REAL DEFAULT 0"),
                          ("purchase_spec_items", "price_no_vat", "REAL DEFAULT 0"),
                          ("purchase_spec_items", "total_no_vat", "REAL DEFAULT 0")):
        try:
            have = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % tab)}
            if col not in have:
                conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tab, col, typ))
        except Exception:
            pass
    conn.execute("CREATE TABLE IF NOT EXISTS purchase_spec_ui "
                 "(id INTEGER PRIMARY KEY, sk TEXT DEFAULT '', sd INTEGER DEFAULT 0, "
                 "ik TEXT DEFAULT '', id_ INTEGER DEFAULT 0)")
    conn.execute("INSERT OR IGNORE INTO purchase_spec_ui (id) VALUES (1)")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(purchase_spec_ui)")}
    if "backfilled" not in cols:
        conn.execute("ALTER TABLE purchase_spec_ui ADD COLUMN backfilled INTEGER DEFAULT 0")
    done = conn.execute("SELECT backfilled FROM purchase_spec_ui WHERE id=1").fetchone()
    if not (done and done[0]):
        today = datetime.now().strftime("%d.%m.%Y")
        conn.execute("UPDATE purchase_specifications SET invoice_date=? "
                     "WHERE IFNULL(invoice_date,'')=''", (today,))
        conn.execute("UPDATE purchase_spec_ui SET backfilled=1 WHERE id=1")
    conn.commit()


def detect_vat(text):
    t = (text or "").lower()
    m = re.search(r"ндс\s*(\d{1,2})\s*%", t)
    rate = int(m.group(1)) if m else 22
    if "без ндс" in t or "ндс не облагается" in t or "без учета ндс" in t:
        return rate, "without"
    if "в т.ч. ндс" in t or "в том числе ндс" in t or "включая ндс" in t or "с ндс" in t:
        return rate, "with"
    return rate, "with"


def split_vat(amount, rate, mode):
    a = float(amount or 0)
    k = 1 + rate / 100.0
    if mode == "without":
        return round(a, 2), round(a * k, 2)
    return round(a / k, 2), round(a, 2)


def get_sort(conn):
    try:
        r = conn.execute("SELECT sk, sd, ik, id_ FROM purchase_spec_ui WHERE id=1").fetchone()
        return (r[0] or "", int(r[1] or 0), r[2] or "", int(r[3] or 0))
    except Exception:
        return ("", 0, "", 0)


def set_sort(conn, which, key, desc):
    col = ("sk", "sd") if which == "spec" else ("ik", "id_")
    conn.execute("UPDATE purchase_spec_ui SET %s=?, %s=? WHERE id=1" % col, (key, 1 if desc else 0))
    conn.commit()


def vat_rate(conn, default=22.0):
    """Ставка НДС: из настроек расчёта оснастки, иначе 22%."""
    try:
        r = conn.execute("SELECT vat FROM tooling_settings WHERE id=1").fetchone()
        if r and r[0]:
            return float(r[0])
    except Exception:
        pass
    return float(default)


def num(v):
    try:
        return float(str(v or 0).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return 0.0
