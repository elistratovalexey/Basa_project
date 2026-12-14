# -*- coding: utf-8 -*-
"""Вложения сущности: счёт, фото приёмки, паспорт — файлы в папке проекта + ссылки."""
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

KINDS = ("Счёт", "Фото приёмки", "Паспорт", "КП", "Чертёж",
         "Накладная", "Упаковочный лист", "Прочее")


class ItemFilesDialog(tk.Toplevel):
    def __init__(self, parent, db, entity, entity_id, title="", project_name=""):
        super().__init__(parent)
        self.db, self.entity, self.entity_id = db, entity, int(entity_id)
        self.project = project_name or ""
        self.title(f"Вложения · {title or entity + ' #' + str(entity_id)}")
        self.geometry("940x560")
        self.transient(parent)

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Тип:").pack(side=tk.LEFT)
        self.c_kind = ttk.Combobox(top, width=20, state="readonly", values=KINDS)
        self.c_kind.set("Счёт")
        self.c_kind.pack(side=tk.LEFT, padx=6)
        ttk.Button(top, text="Добавить файл…", command=self.add_file).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="Добавить ссылку…", command=self.add_url).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="Открыть папку", command=self.open_dir).pack(side=tk.LEFT, padx=4)
        self.lbl = ttk.Label(top, text="", foreground="gray")
        self.lbl.pack(side=tk.RIGHT)

        f = ttk.Frame(self, padding=(10, 0))
        f.pack(fill="both", expand=True)
        cols = ("kind", "title", "size", "added", "where", "note")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", height=16)
        for c, t, w in (("kind", "Тип", 120), ("title", "Название", 280),
                        ("size", "Размер", 80), ("added", "Добавлено", 130),
                        ("where", "Где", 100), ("note", "Примечание", 160)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c in ("title", "note", "kind") else "center")
        vs = ttk.Scrollbar(f, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=vs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        self.tree.bind("<Double-1>", lambda e: self.open_selected())

        bot = ttk.Frame(self, padding=(10, 6, 10, 10))
        bot.pack(fill="x")
        ttk.Button(bot, text="Открыть", command=self.open_selected).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Сохранить как…", command=self.save_as).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Удалить запись", command=self.remove).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT, padx=4)
        ttk.Label(self, padding=(10, 0, 10, 8), foreground="gray",
                  text="Файлы копируются в папку данных проекта (files/<проект>/<сущность>/<id>) "
                       "и попадают в резервные копии. Ссылки хранятся как есть."
                  ).pack(fill="x")
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        rows = self.db.get_item_files(self.entity, self.entity_id)
        for r in rows:
            size = f'{(r["size"] or 0) / 1024:.0f} КБ' if r["size"] else "—"
            where = "файл" if r["path"] else "ссылка"
            self.tree.insert("", tk.END, iid=str(r["id"]), values=(
                r["kind"], r["title"], size, r["added_at"], where, r["note"] or ""))
        self.lbl.config(text=f"вложений: {len(rows)}")

    def _sel(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите вложение!", parent=self)
            return None
        return next((dict(r) for r in self.db.get_item_files(self.entity, self.entity_id)
                     if r["id"] == int(s[0])), None)

    def add_file(self):
        paths = filedialog.askopenfilenames(
            parent=self, title="Выберите файлы",
            filetypes=[("Все поддерживаемые", "*.pdf *.jpg *.jpeg *.png *.tif *.tiff "
                                            "*.xlsx *.xls *.docx *.doc *.zip"),
                       ("Все файлы", "*.*")])
        if not paths:
            return
        ok = 0
        for p in paths:
            good, info = self.db.add_item_file(self.entity, self.entity_id, self.c_kind.get(),
                                               src_path=p, project_name=self.project)
            if good:
                ok += 1
            else:
                messagebox.showwarning("Внимание", f"{os.path.basename(p)}: {info}", parent=self)
        self.reload()
        self.lbl.config(text=f"добавлено: {ok}")

    def add_url(self):
        win = tk.Toplevel(self); win.title("Ссылка на документ"); win.geometry("560x180")
        win.transient(self)
        ttk.Label(win, text="Ссылка (URL или сетевой путь):").pack(padx=10, pady=(12, 2), anchor="w")
        e_url = ttk.Entry(win, width=70); e_url.pack(padx=10)
        ttk.Label(win, text="Название:").pack(padx=10, pady=(8, 2), anchor="w")
        e_title = ttk.Entry(win, width=70); e_title.pack(padx=10)

        def do():
            good, info = self.db.add_item_file(self.entity, self.entity_id, self.c_kind.get(),
                                               url=e_url.get(), title=e_title.get(),
                                               project_name=self.project)
            if good:
                win.destroy(); self.reload()
            else:
                messagebox.showwarning("Внимание", info, parent=win)
        bf = ttk.Frame(win); bf.pack(pady=10)
        ttk.Button(bf, text="Добавить", command=do).pack(side=tk.LEFT, padx=5)
        ttk.Button(bf, text="Отмена", command=win.destroy).pack(side=tk.LEFT, padx=5)
        win.grab_set()

    def open_selected(self):
        r = self._sel()
        if not r:
            return
        target = r["path"] or r["url"]
        if not target:
            return
        try:
            from utils import open_path
            open_path(target)
        except Exception:
            import webbrowser
            try:
                webbrowser.open(target)
            except Exception as e:
                messagebox.showerror("Ошибка", str(e), parent=self)

    def save_as(self):
        r = self._sel()
        if not r or not r["path"]:
            messagebox.showinfo("Файл", "Это ссылка — сохраните её из браузера.", parent=self)
            return
        dst = filedialog.asksaveasfilename(parent=self, initialfile=os.path.basename(r["path"]))
        if dst:
            import shutil
            shutil.copy2(r["path"], dst)
            messagebox.showinfo("Готово", f"Сохранено:\n{dst}", parent=self)

    def remove(self):
        r = self._sel()
        if not r:
            return
        ans = messagebox.askyesnocancel(
            "Удалить", "Удалить запись из списка.\n\n"
                       "«Да» — удалить и файл с диска\n"
                       "«Нет» — только запись (файл останется)", parent=self)
        if ans is None:
            return
        self.db.delete_item_file(r["id"], remove_file=bool(ans))
        self.reload()

    def open_dir(self):
        d = self.db.entity_dir(self.project, self.entity, self.entity_id)
        try:
            from utils import open_path
            open_path(d)
        except Exception as e:
            messagebox.showinfo("Папка", d, parent=self)