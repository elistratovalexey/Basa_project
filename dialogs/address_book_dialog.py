# -*- coding: utf-8 -*-
"""Адресная книга: Фамилия, Имя, e-mail, должность, примечание."""
import tkinter as tk
from tkinter import ttk, messagebox


class AddressBookDialog(tk.Toplevel):
    def __init__(self, parent, mail_db, on_changed=None):
        super().__init__(parent)
        self.db = mail_db
        self.on_changed = on_changed
        self.title("Адресная книга")
        self.geometry("900x560")
        self.transient(parent)

        if not hasattr(self.db, "get_address_book"):
            ttk.Label(self, foreground="#b02a37", padding=20,
                      text="В mail_db.py нет методов адресной книги.\n"
                           "Примените патч «Адресная книга» к mail_db.py.").pack()
            return

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Поиск:").pack(side=tk.LEFT)
        self.e_find = ttk.Entry(top, width=30)
        self.e_find.pack(side=tk.LEFT, padx=6)
        self.e_find.bind("<KeyRelease>", lambda e: self.reload())
        self.lbl_count = ttk.Label(top, text="", foreground="gray")
        self.lbl_count.pack(side=tk.LEFT, padx=12)

        mid = ttk.Frame(self, padding=(10, 0))
        mid.pack(fill="both", expand=True)
        cols = ("last", "first", "email", "pos", "note")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=13)
        for c, t, w in (("last", "Фамилия", 150), ("first", "Имя", 130),
                        ("email", "E-mail", 230), ("pos", "Должность", 150),
                        ("note", "Примечание", 180)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=vs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.pick)

        f = ttk.Frame(self, padding=(10, 6))
        f.pack(fill="x")
        ttk.Label(f, text="Фамилия:").grid(row=0, column=0, sticky="w", pady=3)
        self.e_last = ttk.Entry(f, width=22)
        self.e_last.grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(f, text="Имя:").grid(row=0, column=2, sticky="w", padx=(12, 0))
        self.e_first = ttk.Entry(f, width=22)
        self.e_first.grid(row=0, column=3, sticky="w", padx=6)
        ttk.Label(f, text="E-mail:").grid(row=1, column=0, sticky="w", pady=3)
        self.e_email = ttk.Entry(f, width=32)
        self.e_email.grid(row=1, column=1, columnspan=2, sticky="ew", padx=6)
        ttk.Label(f, text="Должность:").grid(row=1, column=3, sticky="w")
        self.e_pos = ttk.Entry(f, width=22)
        self.e_pos.grid(row=1, column=4, sticky="w", padx=6)
        ttk.Label(f, text="Примечание:").grid(row=2, column=0, sticky="w", pady=3)
        self.e_note = ttk.Entry(f, width=60)
        self.e_note.grid(row=2, column=1, columnspan=4, sticky="ew", padx=6)
        f.grid_columnconfigure(1, weight=1)

        bf = ttk.Frame(self, padding=(10, 0, 10, 10))
        bf.pack(fill="x")
        for t, c in (("Добавить", self.add), ("Сохранить изменения", self.save),
                     ("Удалить", self.delete), ("Закрыть", self.destroy)):
            ttk.Button(bf, text=t, command=c).pack(side=tk.LEFT, padx=4)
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
        find = self.e_find.get().strip().lower()
        n = 0
        for r in self.db.get_address_book():
            hay = f'{r["last_name"]} {r["first_name"]} {r["email"]} {r["position"]}'.lower()
            if find and find not in hay:
                continue
            self.tree.insert("", tk.END, iid=str(r["id"]), values=(
                r["last_name"] or "", r["first_name"] or "", r["email"],
                r["position"] or "", r["note"] or ""))
            n += 1
        self.lbl_count.config(text=f"записей: {n}")
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass

    def pick(self, e=None):
        s = self.tree.selection()
        if not s:
            return
        v = self.tree.item(s[0])["values"]
        for entry, val in ((self.e_last, v[0]), (self.e_first, v[1]), (self.e_email, v[2]),
                           (self.e_pos, v[3]), (self.e_note, v[4])):
            entry.delete(0, tk.END)
            entry.insert(0, val or "")

    def add(self):
        if self.db.add_address(self.e_last.get(), self.e_first.get(), self.e_email.get(),
                               self.e_pos.get(), self.e_note.get()):
            for e in (self.e_last, self.e_first, self.e_email, self.e_pos, self.e_note):
                e.delete(0, tk.END)
            self.reload()
        else:
            messagebox.showwarning("Внимание", "Пустой/некорректный e-mail или адрес уже есть",
                                   parent=self)

    def save(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите запись!", parent=self)
            return
        if self.db.update_address(int(s[0]), self.e_last.get(), self.e_first.get(),
                                  self.e_email.get(), self.e_pos.get(), self.e_note.get()):
            self.reload()
        else:
            messagebox.showwarning("Внимание", "E-mail занят или некорректен", parent=self)

    def delete(self):
        s = self.tree.selection()
        if s and messagebox.askyesno("Подтверждение", "Удалить адрес?", parent=self):
            self.db.delete_address(int(s[0]))
            self.reload()