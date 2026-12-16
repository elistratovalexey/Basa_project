# -*- coding: utf-8 -*-
"""База заказчиков: справочник + быстрый выбор."""
import tkinter as tk
from tkinter import ttk, messagebox

FIELDS = [("name", "Наименование", 240), ("short_name", "Краткое", 130),
          ("inn", "ИНН", 110), ("contact", "Контактное лицо", 160),
          ("phone", "Телефон", 120), ("email", "E-mail", 160),
          ("address", "Адрес", 220), ("note", "Примечание", 200)]


def ensure_customers(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        short_name TEXT DEFAULT '', inn TEXT DEFAULT '', contact TEXT DEFAULT '',
        phone TEXT DEFAULT '', email TEXT DEFAULT '', address TEXT DEFAULT '',
        note TEXT DEFAULT '')""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(customers)")}
    for k, _, _ in FIELDS:
        if k not in have and k != "name":
            conn.execute("ALTER TABLE customers ADD COLUMN %s TEXT DEFAULT ''" % k)
    if conn.execute("SELECT COUNT(*) c FROM customers").fetchone()["c"] == 0:
        names = set()
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
            for c in ("customer", "client", "customer_name", "client_name"):
                if c in cols:
                    for r in conn.execute("SELECT DISTINCT %s v FROM projects" % c):
                        v = (r["v"] or "").strip()
                        if v:
                            names.add(v)
        except Exception:
            pass
        for n in sorted(names):
            conn.execute("INSERT OR IGNORE INTO customers (name) VALUES (?)", (n,))
    conn.commit()


def customers(conn):
    ensure_customers(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY name")]


def add_customer(conn, vals):
    name = (vals.get("name") or "").strip()
    if not name:
        return None, "Укажите наименование заказчика"
    try:
        cur = conn.execute(
            "INSERT INTO customers (name,short_name,inn,contact,phone,email,address,note) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name, vals.get("short_name", ""), vals.get("inn", ""), vals.get("contact", ""),
             vals.get("phone", ""), vals.get("email", ""), vals.get("address", ""),
             vals.get("note", "")))
        conn.commit()
        return cur.lastrowid, ""
    except Exception as e:
        return None, "Заказчик с таким наименованием уже есть" if "UNIQUE" in str(e) else str(e)


def ask_new_customer(parent, conn, prefill=""):
    """Быстрое добавление: возвращает id или None."""
    win = tk.Toplevel(parent)
    win.title("Новый заказчик")
    win.geometry("470x330")
    win.transient(parent)
    f = ttk.Frame(win, padding=12)
    f.pack(fill="both", expand=True)
    ents = {}
    for i, (k, lab, _) in enumerate(FIELDS[:6]):
        ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3)
        e = ttk.Entry(f, width=34)
        e.grid(row=i, column=1, sticky="ew")
        ents[k] = e
    if prefill:
        ents["name"].insert(0, prefill)
    f.grid_columnconfigure(1, weight=1)
    res = {"id": None}

    def save():
        rid, err = add_customer(conn, {k: ents[k].get().strip() for k in ents})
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
    ents["name"].focus_set()
    win.grab_set()
    parent.wait_window(win)
    return res["id"]


class CustomersDialog(tk.Toplevel):
    def __init__(self, parent, conn, on_changed=None):
        super().__init__(parent)
        self.conn, self.on_changed = conn, on_changed
        self.title("База заказчиков")
        self.geometry("1150x620")
        self.transient(parent)
        self._id = None
        ensure_customers(conn)

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text="Добавить", command=self.new).pack(side=tk.LEFT, padx=3)
        ttk.Button(bar, text="Удалить", command=self.delete).pack(side=tk.LEFT, padx=3)
        ttk.Label(bar, text="Поиск:").pack(side=tk.LEFT, padx=(12, 4))
        self.e_find = ttk.Entry(bar, width=26)
        self.e_find.pack(side=tk.LEFT)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl = ttk.Label(bar, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.RIGHT)

        mid = ttk.LabelFrame(self, text="Заказчики", padding=6)
        mid.pack(fill="both", expand=True, padx=10, pady=4)
        cols = [k for k, _, _ in FIELDS]
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=12)
        for k, lab, w in FIELDS:
            self.tree.heading(k, text=lab)
            self.tree.column(k, width=w, anchor="w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        hs = ttk.Scrollbar(mid, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscroll=vs.set, xscroll=hs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        hs.pack(side=tk.BOTTOM, fill="x")
        self.tree.bind("<<TreeviewSelect>>", self.pick)
        self.tree.bind("<Double-1>", lambda e: self.new(edit=True))

        frm = ttk.LabelFrame(self, text="Карточка заказчика", padding=10)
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
        rows = customers(self.conn)
        n = 0
        for r in rows:
            if q and q not in " ".join(str(r.get(k) or "") for k, _, _ in FIELDS).lower():
                continue
            self.tree.insert("", tk.END, iid=str(r["id"]),
                             values=[r.get(k) or "" for k, _, _ in FIELDS])
            n += 1
        self.lbl.config(text="заказчиков: %d" % n)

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
            rid, err = add_customer(self.conn, vals)
            if rid is None:
                messagebox.showwarning("Внимание", err, parent=self)
                return
            self._id = rid
        else:
            if not vals["name"]:
                messagebox.showwarning("Внимание", "Укажите наименование", parent=self)
                return
            sets = ",".join(k + "=?" for k, _, _ in FIELDS)
            try:
                self.conn.execute("UPDATE customers SET %s WHERE id=?" % sets,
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
            messagebox.showwarning("Внимание", "Выберите заказчика!", parent=self)
            return
        used = 0
        try:
            used = self.conn.execute("SELECT COUNT(*) c FROM tooling_items WHERE customer_id=?",
                                     (int(s[0]),)).fetchone()["c"]
        except Exception:
            pass
        msg = "Удалить заказчика?"
        if used:
            msg += "\n\nОн указан в %d позициях расчёта — там поле станет пустым." % used
        if messagebox.askyesno("Удалить", msg, parent=self):
            self.conn.execute("DELETE FROM customers WHERE id=?", (int(s[0]),))
            try:
                self.conn.execute("UPDATE tooling_items SET customer_id=0 WHERE customer_id=?",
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
