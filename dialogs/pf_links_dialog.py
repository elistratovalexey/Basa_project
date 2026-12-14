# -*- coding: utf-8 -*-
"""Зависимости работ План-Факта: FS/SS/FF/SF + задержка."""
import tkinter as tk
from tkinter import ttk, messagebox

TYPES = {"FS — окончание → начало (обычная)": "FS", "SS — начало → начало": "SS",
         "FF — окончание → окончание": "FF", "SF — начало → окончание": "SF"}
NL = chr(10)


class PfLinksDialog(tk.Toplevel):
    def __init__(self, parent, db, pid, proj="", preselect=None, on_changed=None):
        super().__init__(parent)
        self.db, self.pid, self.on_changed = db, int(pid), on_changed
        self.title("Зависимости сроков · " + str(proj))
        self.geometry("1040x620")
        self.transient(parent)
        c = self.db.conn
        c.execute("""CREATE TABLE IF NOT EXISTS plan_fact_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
            work_id INTEGER NOT NULL, depends_on INTEGER NOT NULL,
            link_type TEXT DEFAULT 'FS', lag_days INTEGER DEFAULT 0)""")
        cols = {r[1] for r in c.execute("PRAGMA table_info(plan_fact_links)")}
        if "lag_days" not in cols:
            c.execute("ALTER TABLE plan_fact_links ADD COLUMN lag_days INTEGER DEFAULT 0")
        if "link_type" not in cols:
            c.execute("ALTER TABLE plan_fact_links ADD COLUMN link_type TEXT DEFAULT 'FS'")
        c.commit()
        self._load()

        t = ttk.LabelFrame(self, text="Новая зависимость", padding=10)
        t.pack(fill="x", padx=10, pady=8)
        ttk.Label(t, text="Работа (которая зависит):").grid(row=0, column=0, sticky="w")
        self.c_work = ttk.Combobox(t, width=46, state="readonly", values=list(self._works))
        self.c_work.grid(row=0, column=1, columnspan=3, sticky="ew", pady=3)
        ttk.Label(t, text="Зависит от (предшественник):").grid(row=1, column=0, sticky="w")
        self.c_pred = ttk.Combobox(t, width=46, state="readonly", values=list(self._works))
        self.c_pred.grid(row=1, column=1, columnspan=3, sticky="ew", pady=3)
        ttk.Label(t, text="Тип связи:").grid(row=2, column=0, sticky="w")
        self.c_type = ttk.Combobox(t, width=34, state="readonly", values=list(TYPES))
        self.c_type.set("FS — окончание → начало (обычная)")
        self.c_type.grid(row=2, column=1, sticky="w", pady=3)
        ttk.Label(t, text="Задержка, дн:").grid(row=2, column=2, sticky="e", padx=(12, 4))
        self.e_lag = ttk.Entry(t, width=8)
        self.e_lag.grid(row=2, column=3, sticky="w")
        self.e_lag.insert(0, "0")
        t.grid_columnconfigure(1, weight=1)
        b = ttk.Frame(t)
        b.grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Button(b, text="Добавить", command=self.add).pack(side=tk.LEFT, padx=3)
        ttk.Button(b, text="Удалить выбранную", command=self.remove).pack(side=tk.LEFT, padx=3)
        ttk.Button(b, text="Пересчитать график", command=self.recalc).pack(side=tk.LEFT, padx=3)

        m = ttk.LabelFrame(self, text="Установленные зависимости", padding=6)
        m.pack(fill="both", expand=True, padx=10, pady=4)
        self.tree = ttk.Treeview(m, columns=("w", "t", "p", "l", "e"), show="headings", height=12)
        for cc, tt, ww in (("w", "Работа", 280), ("t", "Тип", 60), ("p", "Зависит от", 280),
                           ("l", "Задержка", 80), ("e", "Что означает", 270)):
            self.tree.heading(cc, text=tt)
            self.tree.column(cc, width=ww, anchor="center" if cc in ("t", "l") else "w")
        vs = ttk.Scrollbar(m, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=vs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        ttk.Label(self, padding=(10, 0, 10, 4), foreground="gray", justify="left",
                  text="FS: работа не начнётся, пока не закончен предшественник (+ задержка)." + NL +
                       "После добавления нажмите «Пересчитать график».").pack(fill="x")
        bot = ttk.Frame(self, padding=(10, 0, 10, 10))
        bot.pack(fill="x")
        self.lbl = ttk.Label(bot, text="", foreground="#0a58ca")
        self.lbl.pack(side=tk.LEFT)
        ttk.Button(bot, text="Закрыть", command=self.close).pack(side=tk.RIGHT)
        self.bind("<Escape>", lambda e: self.close())
        if preselect and preselect in self._by_id:
            self.c_work.set(self._lab(self._by_id[preselect]))
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _lab(self, r):
        return "№" + str(r["number"]) + " · " + str(r["name"])

    def _load(self):
        self._works, self._by_id = {}, {}
        for r in self.db.conn.execute("SELECT id,number,name FROM plan_fact WHERE project_id=? "
                                      "ORDER BY number", (self.pid,)):
            d = dict(r)
            self._works[self._lab(d)] = d["id"]
            self._by_id[d["id"]] = d

    def _links(self):
        return [dict(r) for r in self.db.conn.execute(
            "SELECT * FROM plan_fact_links WHERE project_id=? ORDER BY id", (self.pid,))]

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        n = 0
        for l in self._links():
            w, p = self._by_id.get(l["work_id"]), self._by_id.get(l["depends_on"])
            if not w or not p:
                continue
            t = (l.get("link_type") or "FS").upper()
            lag = int(l.get("lag_days") or 0)
            e = {"FS": "начало №%s ≥ окончание №%s" % (w["number"], p["number"]),
                 "SS": "начало №%s ≥ начало №%s" % (w["number"], p["number"]),
                 "FF": "окончание №%s ≥ окончание №%s" % (w["number"], p["number"]),
                 "SF": "окончание №%s ≥ начало №%s" % (w["number"], p["number"])}.get(t, t)
            if lag:
                e += " + %s дн" % lag
            self.tree.insert("", tk.END, iid=str(l["id"]),
                             values=(self._lab(w), t, self._lab(p), lag, e))
            n += 1
        self.lbl.config(text="зависимостей: %s" % n, foreground="#0a58ca")

    def _cycle(self, wid, pid_):
        adj = {}
        for l in self._links():
            adj.setdefault(l["depends_on"], []).append(l["work_id"])
        adj.setdefault(pid_, []).append(wid)
        seen, st = set(), [wid]
        while st:
            cur = st.pop()
            if cur == pid_:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            st.extend(adj.get(cur, []))
        return False

    def add(self):
        wl, pl = self.c_work.get(), self.c_pred.get()
        if not wl or not pl:
            messagebox.showwarning("Внимание", "Выберите обе работы!", parent=self)
            return
        wid, pid_ = self._works[wl], self._works[pl]
        if wid == pid_:
            messagebox.showwarning("Внимание", "Работа не может зависеть от себя", parent=self)
            return
        if self._cycle(wid, pid_):
            messagebox.showerror("Цикл", "Связь создаёт замкнутый цикл.", parent=self)
            return
        t = TYPES.get(self.c_type.get(), "FS")
        try:
            lag = int(self.e_lag.get() or 0)
        except ValueError:
            lag = 0
        c = self.db.conn
        d = c.execute("SELECT id FROM plan_fact_links WHERE project_id=? AND work_id=? AND depends_on=?",
                      (self.pid, wid, pid_)).fetchone()
        if d:
            c.execute("UPDATE plan_fact_links SET link_type=?,lag_days=? WHERE id=?", (t, lag, d["id"]))
        else:
            c.execute("INSERT INTO plan_fact_links (project_id,work_id,depends_on,link_type,lag_days) "
                      "VALUES (?,?,?,?,?)", (self.pid, wid, pid_, t, lag))
        c.commit()
        self.reload()
        self.lbl.config(text="добавлено: " + wl + " ← " + pl, foreground="#198754")

    def remove(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите зависимость!", parent=self)
            return
        for i in s:
            self.db.conn.execute("DELETE FROM plan_fact_links WHERE id=?", (int(i),))
        self.db.conn.commit()
        self.reload()

    def recalc(self):
        fn = getattr(self.db, "pf_recalc_schedule", None)
        if not callable(fn):
            messagebox.showinfo("Пересчёт", "Нажмите «Пересчитать» на вкладке.", parent=self)
            return
        try:
            fn(self.pid)
            self.db.conn.commit()
        except Exception as e:
            messagebox.showerror("Пересчёт", str(e), parent=self)
            return
        self._load()
        self.reload()
        self.lbl.config(text="график пересчитан", foreground="#198754")
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass

    def close(self):
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass
        self.destroy()
# PF_LINKS_END