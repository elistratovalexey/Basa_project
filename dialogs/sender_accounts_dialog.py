# -*- coding: utf-8 -*-
"""База отправителей: учётные записи SMTP для отправки писем."""
import smtplib
import ssl
import threading
import tkinter as tk
from tkinter import ttk, messagebox


class SenderAccountsDialog(tk.Toplevel):
    def __init__(self, parent, mail_db, on_changed=None):
        super().__init__(parent)
        self.db = mail_db
        self.on_changed = on_changed
        self.title("База электронных почт (отправители)")
        self.geometry("980x640")
        self.transient(parent)

        if not hasattr(self.db, "get_sender_accounts"):
            ttk.Label(self, foreground="#b02a37", padding=20,
                      text="В mail_db.py нет методов базы отправителей.\n"
                           "Примените патч «База отправителей».").pack()
            return

        mid = ttk.Frame(self, padding=(10, 8))
        mid.pack(fill="both", expand=True)
        cols = ("title", "name", "email", "smtp", "dflt", "store")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=10)
        for c, t, w in (("title", "Название", 180), ("name", "Имя отправителя", 180),
                        ("email", "E-mail", 220), ("smtp", "SMTP", 170),
                        ("dflt", "Основной", 75), ("store", "Пароль", 110)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="center" if c in ("dflt", "store") else "w")
        vs = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=vs.set)
        self.tree.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.pick)

        f = ttk.LabelFrame(self, text="Учётная запись", padding=10)
        f.pack(fill="x", padx=10, pady=6)
        self.e = {}
        rows = [("title", "Название:", 0, 0, 30),
                ("last_name", "Фамилия:", 0, 2, 18),
                ("first_name", "Имя:", 0, 4, 18),
                ("email", "E-mail:", 1, 0, 30),
                ("login", "Логин (пусто = e-mail):", 1, 2, 24),
                ("password", "Пароль приложения:", 2, 0, 30),
                ("smtp_host", "SMTP сервер:", 2, 2, 20),
                ("smtp_port", "Порт:", 2, 4, 8)]
        for key, label, r, c, w in rows:
            ttk.Label(f, text=label).grid(row=r, column=c, sticky="w", pady=3, padx=(0, 4))
            ent = ttk.Entry(f, width=w, show="•" if key == "password" else "")
            ent.grid(row=r, column=c + 1, sticky="ew", padx=(0, 12))
            self.e[key] = ent
        self.e["smtp_host"].insert(0, "smtp.mail.ru")
        self.e["smtp_port"].insert(0, "465")

        self.v_ssl = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="SSL (порт 465)", variable=self.v_ssl).grid(
            row=3, column=0, columnspan=2, sticky="w")
        self.v_local = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Хранить пароль только на этом ПК (не в облаке)",
                        variable=self.v_local).grid(row=3, column=2, columnspan=4, sticky="w")
        self.v_default = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Сделать основным отправителем",
                        variable=self.v_default).grid(row=4, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Примечание:").grid(row=5, column=0, sticky="w", pady=3)
        self.e_note = ttk.Entry(f, width=60)
        self.e_note.grid(row=5, column=1, columnspan=5, sticky="ew")
        for c in (1, 3, 5):
            f.grid_columnconfigure(c, weight=1)

        ttk.Label(self, padding=(10, 0), foreground="gray", justify="left",
                  text="Mail.ru: Настройки аккаунта → Пароли для внешних приложений "
                       "(обычный пароль при 2FA не подойдёт).\n"
                       "Порт 465 — SSL, порт 587 — STARTTLS (галочку SSL снимите)."
                  ).pack(fill="x")

        bf = ttk.Frame(self, padding=(10, 6, 10, 10))
        bf.pack(fill="x")
        for t, c in (("Добавить", self.add), ("Сохранить изменения", self.save),
                     ("Удалить", self.delete), ("Сделать основным", self.make_default),
                     ("Проверить SMTP", self.test), ("Закрыть", self.destroy)):
            ttk.Button(bf, text=t, command=c).pack(side=tk.LEFT, padx=3)
        self.lbl = ttk.Label(self, padding=(10, 0, 10, 8), text="", foreground="#0066cc")
        self.lbl.pack(fill="x")
        self.bind("<Escape>", lambda e: self.destroy())
        self.reload()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ==================================================================
    def reload(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in self.db.get_sender_accounts():
            name = f'{r["last_name"] or ""} {r["first_name"] or ""}'.strip()
            self.tree.insert("", tk.END, iid=str(r["id"]), values=(
                r["title"] or "", name, r["email"],
                f'{r["smtp_host"]}:{r["smtp_port"]}',
                "✓" if r["is_default"] else "",
                "локально" if r["local_only"] else "в облаке"))
        if self.on_changed:
            try:
                self.on_changed()
            except Exception:
                pass

    def pick(self, e=None):
        s = self.tree.selection()
        if not s:
            return
        aid = int(s[0])
        row = next((dict(r) for r in self.db.get_sender_accounts() if r["id"] == aid), None)
        if not row:
            return
        for k, ent in self.e.items():
            ent.delete(0, tk.END)
            val = row.get(k, "")
            ent.insert(0, str(val) if val not in (None, "") else "")
        self.e["password"].delete(0, tk.END)
        self.e["password"].insert(0, self.db.get_sender_password(row["email"]))
        self.e_note.delete(0, tk.END)
        self.e_note.insert(0, row["note"] or "")
        self.v_ssl.set(bool(row["smtp_ssl"]))
        self.v_local.set(bool(row["local_only"]))
        self.v_default.set(bool(row["is_default"]))

    def _collect(self):
        d = {k: ent.get().strip() for k, ent in self.e.items()}
        d["note"] = self.e_note.get().strip()
        d["smtp_ssl"] = 1 if self.v_ssl.get() else 0
        d["local_only"] = 1 if self.v_local.get() else 0
        d["is_default"] = 1 if self.v_default.get() else 0
        try:
            d["smtp_port"] = int(d.get("smtp_port") or 465)
        except ValueError:
            d["smtp_port"] = 465
        return d

    def add(self):
        ok, err = self.db.add_sender_account(self._collect())
        if ok:
            self.reload()
            self.lbl.config(foreground="#198754", text="✓ Отправитель добавлен")
        else:
            messagebox.showwarning("Внимание", err, parent=self)

    def save(self):
        s = self.tree.selection()
        if not s:
            messagebox.showwarning("Внимание", "Выберите запись!", parent=self)
            return
        ok, err = self.db.update_sender_account(int(s[0]), self._collect())
        if ok:
            self.reload()
            self.lbl.config(foreground="#198754", text="✓ Изменения сохранены")
        else:
            messagebox.showwarning("Внимание", err, parent=self)

    def delete(self):
        s = self.tree.selection()
        if s and messagebox.askyesno("Подтверждение", "Удалить отправителя?", parent=self):
            self.db.delete_sender_account(int(s[0]))
            self.reload()

    def make_default(self):
        s = self.tree.selection()
        if s:
            self.db.set_default_sender(int(s[0]))
            self.reload()

    def test(self):
        d = self._collect()
        if not d.get("email") or not d.get("password"):
            messagebox.showwarning("Внимание", "Укажите e-mail и пароль приложения", parent=self)
            return
        self.lbl.config(foreground="#0066cc", text="Проверка SMTP…")

        def work():
            try:
                host = d["smtp_host"] or "smtp.mail.ru"
                port = int(d["smtp_port"] or 465)
                user = d.get("login") or d["email"]
                if port == 587 or not d["smtp_ssl"]:
                    with smtplib.SMTP(host, port, timeout=40) as s:
                        s.starttls(context=ssl.create_default_context())
                        s.login(user, d["password"])
                else:
                    with smtplib.SMTP_SSL(host, port, timeout=40,
                                          context=ssl.create_default_context()) as s:
                        s.login(user, d["password"])
                self.after(0, lambda: self.lbl.config(
                    foreground="#198754", text=f"✓ SMTP {host}:{port} — вход выполнен"))
            except Exception as e:
                m = f"{type(e).__name__}: {e}"
                self.after(0, lambda x=m: self.lbl.config(foreground="#b02a37", text=x[:160]))
        threading.Thread(target=work, daemon=True).start()