# -*- coding: utf-8 -*-
"""Догоняющая миграция: колонки, на которые ссылается код, но которых нет в схеме."""

NEEDED = [
    ("warehouse_items", "barcode", "TEXT DEFAULT ''"),
    ("orders", "partial_received", "INTEGER DEFAULT 0"),
    ("projects", "legal_inn", "TEXT DEFAULT ''"),
    ("projects", "legal_entity", "TEXT DEFAULT ''"),
]


def ensure_columns(conn):
    """Добавляет недостающие колонки. Безопасно повторять."""
    added = []
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    except Exception:
        return added
    for tab, col, typ in NEEDED:
        if tab not in tables:
            continue
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % tab)}
            if col not in cols:
                conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tab, col, typ))
                added.append("%s.%s" % (tab, col))
        except Exception:
            pass
    if added:
        try:
            conn.commit()
        except Exception:
            pass
    return added
