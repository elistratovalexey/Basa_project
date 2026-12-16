# -*- coding: utf-8 -*-
"""База менеджеров: справочник, быстрый выбор, контроль использования."""
import tkinter as tk
from tkinter import ttk, messagebox

FIELDS = [("name", "ФИО", 240), ("short_name", "Кратко", 120),
          ("position", "Должность", 165), ("phone", "Телефон", 125),
          ("email", "E-mail", 175), ("note", "Примечание", 240)]


def ensure_managers(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS managers (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        short_name TEXT DEFAULT '', position TEXT DEFAULT '',
        phone TEXT DEFAULT '', email TEXT DEFAULT '', note TEXT DEFAULT '')""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(managers)")}
    for k, _, _ in FIELDS:
        if k not in have and k != "name":
            conn.execute("ALTER TABLE managers ADD COLUMN %s TEXT DEFAULT ''" % k)
    if conn.execute("SELECT COUNT(*) c FROM managers").fetchone()["c"] == 0:
        names = set()
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
            for c in ("manager", "manager_name", "responsible"):
                if c in cols:
                    for r in conn.execute("SELECT DISTINCT %s v FROM projects" % c):
                        v = (r["v"] or "").strip()
                        if v:
                            names.add(v)
        except Exception:
            pass
        try:
            t = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "responsibles" in t:
                for r in conn.execute("SELECT name v FROM responsibles"):
                    v = (r["v"] or "").strip()
                    if v:
                        names.add(v)
        except Exception:
            pass
        for n in sorted(names):
            conn.execute("INSERT OR IGNORE INTO managers (name) VALUES (?)", (n,))
    conn.commit()


def managers(conn):
    ensure_managers(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM managers ORDER BY name")]


def add_manager(conn, vals):
    name = (vals.get("name") or "").strip()
    if not name:
        return None, "Укажите ФИО менеджера"
    try:
        cur = conn.execute(
            "INSERT INTO managers (name,short_name,position,phone,email,note) VALUES (?,?,?,?,?,?)",
            (name, vals.get("short_name", ""), vals.get("position", ""),
             vals.get("phone", ""), vals.get("email", ""), vals.get("note", "")))
        conn.commit()
        return cur.lastrowid, ""
    except Exception as e:
        return None, "Менеджер с таким ФИО уже есть" if "UNIQUE" in str(e) else str(e)


def ask_new_manager(parent, conn, prefill=""):
    win = tk.Toplevel(parent)
    win.title("Новый менеджер")
    win.geometry("480x340")
    win.transient(parent)
    f = ttk.Frame(win, padding=12)
    f.pack(fill="both", expand=True)
    ents = {}
    for i, (k, lab, _) in enumerate(FIELDS):
        ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3)
        e = ttk.Entry(f, width=34)
        e.grid(row=i, column=1, sticky="ew")
        ents[k] = e
    if prefill:
        ents["name"].insert(0, prefill)
    f.grid_columnconfigure(1, weight=1)
    res = {"id": None}

    def save():
        rid, err = add_manager(conn, {k: ents[k].get().strip() for k in ents})
        if rid is None:
            messagebox.showwarning("Внимание", err, parent=win)
            return
        res["id"] = rid
        win.destroy()

    b = ttk.Frame(win, padding=(12, 0, 12, 12))
    b.pack(fill="x")
    ttk.Button(b, text="Сохранить", command=save).pack(side=tk.LEFT, padx=4)
    ttk.Button(b, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=4)
    win.bind("<Escape>", lambda e: win.destroy())
    win.bind("<Return>", lambda e: save())
    ents["name"].focus_set()
    win.grab_set()
    parent.wait_window(win)
    return res["id"]


class ManagersDialog(tk.Toplevel):
    def __init__(self, parent, conn, on_changed=None):
        super().__init__(parent)
        self.conn, self.on_changed = conn, on_changed
        self.title("База менеджеров")
        self.geometry("1120x620")
        self.transient(parent)
        self._id = None
        ensure_managers(conn)

        st = ttk.Style(self)
        st.configure("Mgr.Treeview", rowheight=26)
        st.configure("Mgr.Treeview.Heading", padding=(4, 9, 4, 9), font=("Arial", 9, "bold"))

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=self.new).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=28)
        self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        mid = ttk.LabelFrame(self, text="Менеджеры (двойной клик — правка)", padding=6)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(mid, columns=[k for k, _, _ in FIELDS], show="headings",
                                 height=12, style="Mgr.Treeview")
        for k, lab, w in FIELDS:
            self.tree.heading(k, text=lab)
            self.tree.column(k, width=w, anchor="w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(mid, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        mid.grid_rowconfigure(0, weight=1)
        mid.grid_columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Double-1>", lambda e: self.new(edit=True))

        frm = ttk.LabelFrame(self, text="Карточка менеджера", padding=10)
        frm.pack(fill="x", padx=10, pady=4)
        self.ents = {}
        for i, (k, lab, _) in enumerate(FIELDS):
            r, c = divmod(i, 2)
            ttk.Label(frm, text=lab + ":").grid(row=r, column=c * 2, sticky="w", pady=3, padx=(0, 4))
            e = ttk.Entry(frm, width=38)
            e.grid(row=r, column=c * 2 + 1, sticky="ew", padx=(0, 14))
            self.ents[k] = e
        frm.grid_columnconfigure(1, weight=1)
        frm.grid_columnconfigure(3, weight=1)

        bot = ttk.Frame(self, padding=(10, 4, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="Сохранить карточку", command=self.save).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Очистить поля", command=self.new).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.close).pack(side=tk.RIGHT, padx=4)
        self.bind("<Escape>", lambda e: self.close())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        q = (self.e_find.get() or "").strip().lower()
        n = 0
        for r in managers(self.conn):
            if q and q not in " ".join(str(r.get(k) or "") for k, _, _ in FIELDS).lower():
                continue
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=[r.get(k) or "" for k, _, _ in FIELDS])
            n += 1
        self.lbl.config(text="менеджеров: %d" % n, foreground="#0a58ca")

    def pick(self, e=None):
        s = self.tree.selection()
        if not s:
            return
        self._id = int(s[0])
        vals = self.tree.item(s[0])["values"]
        for (k, _, _), v in zip(FIELDS, vals):
            self.ents[k].delete(0, tk.END)
            self.ents[k].insert(0, str(v))

    def new(self, edit=False):
        if edit and self._id is None:
            return
        if not edit:
            self._id = None
            for k in self.ents:
                self.ents[k].delete(0, tk.END)
        self.ents["name"].focus_set()

    def save(self):
        vals = {k: self.ents[k].get().strip() for k in self.ents}
        if self._id is None:
            rid, err = add_manager(self.conn, vals)
            if rid is None:
                messagebox.showwarning("Внимание", err, parent=self)
                return
            self._id = rid
        else:
            if not vals["name"]:
                messagebox.showwarning("Внимание", "Укажите ФИО", parent=self)
                return
            try:
                self.conn.execute("UPDATE managers SET %s WHERE id=?" %
                                  ",".join(k + "=?" for k, _, _ in FIELDS),
                                  [vals[k] for k, _, _ in FIELDS] + [self._id])
                self.conn.commit()
            except Exception as e:
                messagebox.showerror("Ошибка", str(e), parent=self)
                return
        self.reload()
        if self.tree.exists(str(self._id)):
            self.tree.selection_set(str(self._id))
        self.lbl.config(text="сохранено", foreground="#198754")

    def delete(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите менеджера!", parent=self)
            return
        used = 0
        try:
            used = self.conn.execute("SELECT COUNT(*) c FROM tooling_items WHERE manager_id=?",
                                     (int(s[0]),)).fetchone()["c"]
        except Exception:
            pass
        msg = "Удалить менеджера?"
        if used:
            msg += "\n\nОн указан в %d позициях расчёта — там поле станет пустым." % used
        if messagebox.askyesno("Удалить", msg, parent=self):
            self.conn.execute("DELETE FROM managers WHERE id=?", (int(s[0]),))
            try:
                self.conn.execute("UPDATE tooling_items SET manager_id=0 WHERE manager_id=?",
                                  (int(s[0]),))
            except Exception:
                pass
            self.conn.commit()
            self._id = None
            self.new()
            self.reload()

    def close(self):
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass
        self.destroy()
