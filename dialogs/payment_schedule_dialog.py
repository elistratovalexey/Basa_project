import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime


def _term_words(n, unit):
    """Единица срока в нужной форме: 60 рабочих дней, 1 рабочий день, 2 рабочих дня."""
    u = str(unit or "").strip().lower()
    if "раб" in u:
        forms = ("рабочий день", "рабочих дня", "рабочих дней")
    elif "календ" in u or u in ("дни", "дней", "дн", "дн.", "день"):
        forms = ("календарный день", "календарных дня", "календарных дней")
    elif "нед" in u or u in ("week", "weeks", "hafta"):
        forms = ("неделя", "недели", "недель")
    elif "мес" in u or u in ("month", "months", "ay"):
        forms = ("месяц", "месяца", "месяцев")
    else:
        return str(unit or "").strip()
    try:
        v = abs(int(float(str(n).replace(",", "."))))
    except (TypeError, ValueError):
        return forms[2]
    d, r = v % 100, v % 10
    if 11 <= d <= 19:
        return forms[2]
    if r == 1:
        return forms[0]
    if 2 <= r <= 4:
        return forms[1]
    return forms[2]

class PaymentScheduleDialog(tk.Toplevel):
    def __init__(self, parent, db_manager, spec_id, total_amount):
        super().__init__(parent)
        self.title(f"Оплаты по спецификации #{spec_id}")
        self.geometry("800x600")
        
        try:
            from dialogs.window_geometry import restore_geometry, track_geometry
            restore_geometry(self, "payment_schedule_dialog", "800x600")
            track_geometry(self, "payment_schedule_dialog")
        except Exception:
            pass
            
        self.resizable(True, True)
        self.db_manager = db_manager
        self.spec_id = spec_id
        self.total_amount = float(total_amount) if total_amount else 0
        self.current_payment_id = None
        
        self.create_ui()
        self.load_payments()
        self.transient(parent)
        
        def _safe_grab():
            try:
                if self.winfo_exists() and self.winfo_viewable():
                    self.grab_set()
                else:
                    self.after(100, _safe_grab)
            except tk.TclError:
                self.after(100, _safe_grab)
        self.after(50, _safe_grab)

    def create_ui(self):
        table_frame = ttk.LabelFrame(self, text="Список оплат", padding=8)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        cols = ("id", "number", "date", "amount", "currency", "percent", "paid")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=12)
        for col, title, width, anc in [("id", "ID", 50, "center"), ("number", "№ платежа", 80, "center"),
            ("date", "Дата", 110, "center"), ("amount", "Сумма", 120, "e"), ("currency", "Валюта", 70, "center"),
            ("percent", "% от суммы", 90, "center"), ("paid", "Оплачен", 70, "center")]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor=anc)
            
        sb = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.tag_configure("unpaid", background="#fff8e1")
        self.tree.bind("<Double-1>", lambda e: self.edit_payment())
        
        btn_frame = ttk.Frame(table_frame)
        btn_frame.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(btn_frame, text="Добавить", command=self.add_payment).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Редактировать", command=self.edit_payment).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Удалить", command=self.delete_payment).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="в ЗРС", command=self.to_zrs).pack(side=tk.LEFT, padx=5)
        
        form_frame = ttk.LabelFrame(self, text="Редактирование платежа", padding=8)
        form_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Label(form_frame, text="№:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.entry_number = ttk.Entry(form_frame, width=20)
        self.entry_number.grid(row=0, column=1, sticky="w", padx=(0, 15))
        ttk.Label(form_frame, text="Дата:").grid(row=0, column=2, sticky="w", padx=(0, 5))
        self.entry_date = ttk.Entry(form_frame, width=12)
        self.entry_date.grid(row=0, column=3, sticky="w", padx=(0, 15))
        ttk.Button(form_frame, text="📅", width=3, command=self.select_date).grid(row=0, column=4, padx=(0, 15))
        ttk.Label(form_frame, text="Сумма:").grid(row=0, column=5, sticky="w", padx=(0, 5))
        self.entry_amount = ttk.Entry(form_frame, width=15)
        self.entry_amount.grid(row=0, column=6, sticky="w", padx=(0, 15))
        self.entry_amount.bind("<KeyRelease>", self.calculate_percent)
        ttk.Label(form_frame, text="Валюта:").grid(row=0, column=7, sticky="w", padx=(0, 5))
        self.combo_currency = ttk.Combobox(form_frame, values=["RUB", "USD", "EUR", "CNY"], state="readonly", width=10)
        self.combo_currency.grid(row=0, column=8, sticky="w", padx=(0, 15))
        self.combo_currency.set("RUB")
        ttk.Label(form_frame, text="%:").grid(row=0, column=9, sticky="w", padx=(0, 5))
        self.entry_percent = ttk.Entry(form_frame, width=10)
        self.entry_percent.grid(row=0, column=10, sticky="w")
        self.paid_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form_frame, text="Оплачен", variable=self.paid_var).grid(row=1, column=0, columnspan=3, sticky="w", padx=(0, 15), pady=(8, 0))
        
        btn_frame2 = ttk.Frame(form_frame)
        btn_frame2.grid(row=1, column=3, columnspan=8, pady=(8, 0))
        ttk.Button(btn_frame2, text="Сохранить", command=self.save_payment).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame2, text="Очистить форму", command=self.clear_form).pack(side=tk.LEFT, padx=5)
        
        total_frame = ttk.Frame(self)
        total_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        self.lbl_total_amount = ttk.Label(total_frame, text=f"Общая сумма: {self.total_amount:.2f}", font=("Arial", 10, "bold"))
        self.lbl_total_amount.pack(side=tk.LEFT, padx=10)
        self.lbl_paid = ttk.Label(total_frame, text="Оплачено: 0.00", font=("Arial", 10, "bold"), foreground="blue")
        self.lbl_paid.pack(side=tk.LEFT, padx=20)
        self.lbl_remaining = ttk.Label(total_frame, text=f"Осталось: {self.total_amount:.2f}", font=("Arial", 10, "bold"), foreground="red")
        self.lbl_remaining.pack(side=tk.LEFT, padx=20)
        self.lbl_percent = ttk.Label(total_frame, text="0%", font=("Arial", 10, "bold"))
        self.lbl_percent.pack(side=tk.LEFT, padx=10)
        self.lbl_planned = ttk.Label(total_frame, text="Не оплачено (план): 0.00",
                                     font=("Arial", 10), foreground="#b8860b")
        self.lbl_planned.pack(side=tk.LEFT, padx=10)
        ttk.Button(self, text="Закрыть", command=self.destroy).pack(pady=(0, 10))

    def load_payments(self):
        for item in self.tree.get_children(): self.tree.delete(item)
        c = self.db_manager.conn.cursor()
        c.execute('''SELECT id, number, date, amount, currency, percent, paid FROM purchase_payments WHERE spec_id=? ORDER BY date''', (self.spec_id,))
        total_paid = 0
        total_planned = 0
        for row in c.fetchall():
            pay_id, number, date, amount, currency, percent, paid = row
            amount = float(amount) if amount else 0
            percent = float(percent) if percent else 0
            if paid:
                total_paid += amount
            else:
                total_planned += amount
            self.tree.insert("", tk.END, values=(pay_id, number or "", date or "", f"{amount:.2f}", currency or "RUB", f"{percent:.1f}%", "✓" if paid else ""),
                             tags=() if paid else ("unpaid",))
        self.update_totals(total_paid, total_planned)

    def update_totals(self, total_paid, total_planned=0):
        remaining = self.total_amount - total_paid
        percent_paid = (total_paid / self.total_amount * 100) if self.total_amount > 0 else 0
        self.lbl_paid.config(text=f"Оплачено: {total_paid:.2f}")
        self.lbl_remaining.config(text=f"Осталось: {remaining:.2f}")
        self.lbl_percent.config(text=f"{percent_paid:.1f}%")
        if remaining <= 0:
            self.lbl_remaining.config(foreground="green", text="Оплачено полностью ✓")
            self.lbl_percent.config(foreground="green")
        else:
            self.lbl_remaining.config(foreground="red")
            self.lbl_percent.config(foreground="black")
        if hasattr(self, "lbl_planned"):
            self.lbl_planned.config(text=f"Не оплачено (план): {total_planned:.2f}")

    def on_select(self, event):
        selected = self.tree.selection()
        if not selected: return
        values = self.tree.item(selected[0])['values']
        self.current_payment_id = values[0]
        self.entry_number.delete(0, tk.END); self.entry_number.insert(0, str(values[1]))
        self.entry_date.delete(0, tk.END); self.entry_date.insert(0, values[2])
        self.entry_amount.delete(0, tk.END); self.entry_amount.insert(0, values[3])
        self.combo_currency.set(values[4])
        self.entry_percent.delete(0, tk.END); self.entry_percent.insert(0, values[5].replace('%', ''))
        self.paid_var.set(values[6] == "✓")

    def calculate_percent(self, event=None):
        try:
            amount = float(self.entry_amount.get().replace(',', '.'))
            percent = (amount / self.total_amount * 100) if self.total_amount > 0 else 0
            self.entry_percent.delete(0, tk.END)
            self.entry_percent.insert(0, f"{percent:.1f}")
        except: pass

    def select_date(self):
        try:
            from dialogs.calendar_dialog import CalendarDialog
            dialog = CalendarDialog(self, self.entry_date.get() or None)
            self.wait_window(dialog)
            if dialog.result:
                self.entry_date.delete(0, tk.END)
                self.entry_date.insert(0, dialog.result)
        except ImportError:
            self.entry_date.delete(0, tk.END)
            self.entry_date.insert(0, datetime.now().strftime("%d.%m.%Y"))

    def add_payment(self):
        self.current_payment_id = None
        self.entry_number.delete(0, tk.END)
        self.entry_date.delete(0, tk.END); self.entry_date.insert(0, datetime.now().strftime("%d.%m.%Y"))
        self.entry_amount.delete(0, tk.END)
        self.entry_percent.delete(0, tk.END)
        self.combo_currency.set("RUB")
        self.paid_var.set(False)

    def edit_payment(self):
        if self.current_payment_id is None:
            messagebox.showwarning("Внимание", "Выберите платёж в таблице!")
            return
        self.save_payment()

    def delete_payment(self):
        if self.current_payment_id is None:
            messagebox.showwarning("Внимание", "Выберите платёж в таблице!")
            return
        if messagebox.askyesno("Подтверждение", "Удалить этот платёж?"):
            self.db_manager.conn.execute("DELETE FROM purchase_payments WHERE id=?", (self.current_payment_id,))
            self.db_manager.conn.commit()
            self.current_payment_id = None
            self.clear_form()
            self.load_payments()
            messagebox.showinfo("Успех", "Платёж удалён")

    def save_payment(self):
        try:
            number = int(self.entry_number.get().strip()) if self.entry_number.get().strip() else 0
            date = self.entry_date.get().strip()
            amount = float(self.entry_amount.get().replace(',', '.'))
            currency = self.combo_currency.get() or "RUB"
            percent = float(self.entry_percent.get().replace(',', '.')) if self.entry_percent.get() else 0
            paid = 1 if self.paid_var.get() else 0
        except ValueError:
            messagebox.showwarning("Ошибка", "Некорректные данные!")
            return
        if amount <= 0:
            messagebox.showwarning("Ошибка", "Сумма должна быть больше 0!")
            return
        
        try:
            if self.current_payment_id is None:
                self.db_manager.conn.execute('''INSERT INTO purchase_payments (spec_id, number, date, amount, currency, percent, paid) VALUES (?, ?, ?, ?, ?, ?, ?)''', 
                    (self.spec_id, number, date, amount, currency, percent, paid))
                msg = "Платёж добавлен"
            else:
                self.db_manager.conn.execute('''UPDATE purchase_payments SET number=?, date=?, amount=?, currency=?, percent=?, paid=? WHERE id=?''', 
                    (number, date, amount, currency, percent, paid, self.current_payment_id))
                msg = "Платёж обновлён"
            self.db_manager.conn.commit()
            self.load_payments()
            self.clear_form()
            messagebox.showinfo("Успех", msg)
        except Exception as e:
            messagebox.showerror("Ошибка БД", f"Не удалось сохранить платёж:\n{e}")

    def clear_form(self):
        self.current_payment_id = None
        self.entry_number.delete(0, tk.END)
        self.entry_date.delete(0, tk.END)
        self.entry_amount.delete(0, tk.END)
        self.entry_percent.delete(0, tk.END)
        self.combo_currency.set("RUB")
        self.paid_var.set(False)

    def to_zrs(self):
        """Создать ЗРС по выбранному платежу и данным счёта из ЗАКУПОК РОССИЯ."""
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Внимание", "Выберите платёж в таблице!", parent=self)
            return
        vals = self.tree.item(sel[0])["values"]
        number = str(vals[1] or "")
        pay_date = str(vals[2] or "")
        try:
            amount = float(str(vals[3]).replace(",", "."))
        except (TypeError, ValueError):
            amount = 0.0
        currency = str(vals[4] or "RUB")
        percent = str(vals[5] or "").replace("%", "").strip()
        if amount <= 0:
            messagebox.showwarning("Внимание", "Сумма платежа должна быть больше 0", parent=self)
            return
        c = self.db_manager.conn
        row = c.execute("SELECT * FROM purchase_specifications WHERE id=?", (self.spec_id,)).fetchone()
        if not row:
            messagebox.showerror("ЗРС", "Счёт #%s не найден" % self.spec_id, parent=self)
            return
        sp = dict(row)
        project = ""
        try:
            r = c.execute("SELECT name FROM projects WHERE id=?", (sp.get("project_id"),)).fetchone()
            project = r[0] if r else ""
        except Exception:
            pass
        names = []
        it_term, it_unit = "", ""
        try:
            for it in c.execute("SELECT name, delivery_term, delivery_unit "
                                "FROM purchase_spec_items WHERE spec_id=? ORDER BY id", (self.spec_id,)):
                d = dict(it)
                if d.get("name"):
                    names.append(str(d["name"]).strip())
                if not it_term and d.get("delivery_term"):
                    it_term = str(d["delivery_term"])
                    it_unit = str(d.get("delivery_unit") or "")
        except Exception:
            pass
        subject = "; ".join(names) if names else (sp.get("name") or "товары по счёту")
        pay_title = str(sp.get("name") or "").strip() or subject
        if len(subject) > 300:
            subject = subject[:297] + "..."
        term = str(sp.get("delivery_term") or "").strip()
        unit = str(sp.get("delivery_unit") or "").strip()
        if not term:
            term, unit = it_term, it_unit
        term_text = (term + " " + _term_words(term, unit)).strip() if term else "—"
        ship = str(sp.get("delivery_date") or "")
        if not ship:
            try:
                pr = c.execute("SELECT * FROM projects WHERE id=?", (sp.get("project_id"),)).fetchone()
                if pr:
                    pd = dict(pr)
                    base = pd.get("del_base_date") or pd.get("contract_date") or ""
                    fn = getattr(self.db_manager, "calc_date", None)
                    if callable(fn) and base and pd.get("del_term"):
                        ship = fn(base, pd.get("del_term"),
                                  pd.get("del_unit") or "Календарные дни") or ""
            except Exception:
                pass
        cur = "руб." if currency.upper() == "RUB" else currency

        def money(v):
            return "{:,.2f}".format(float(v)).replace(",", " ").replace(".", ",") + " " + cur

        situation = ("необходимо произвести оплату в размере %s%% от суммы счета в размере %s "
                     "за %s по проекту %s. Общая сумма счета %s."
                     % (percent or "0", money(amount), subject, project or "—",
                        money(self.total_amount)))
        details = ("Для реализации проекта %s необходимо закупить %s "
                   "Срок поставки до %s. Срок отгрузки по проекту %s"
                   % (project or "—", subject, term_text, ship or "—"))
        try:
            from dialogs.zrs_dialog import ensure as zensure, pdate as zpdate, ZrsDialog
        except ImportError as e:
            messagebox.showerror("ЗРС", "Модуль ЗРС недоступен:\n%s" % e, parent=self)
            return
        zensure(c)
        num = c.execute("SELECT IFNULL(MAX(num),0)+1 n FROM zrs_requests").fetchone()[0]
        c.execute("""INSERT INTO zrs_requests
            (num, req_date, project_name, author, to_whom, responsible, counterparty,
             payment_name, amount, pay_date, comment, situation, details, decision,
             approved, approved_by, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (num, datetime.now().strftime("%d-%m-%y"), project, "Елистратов А.И",
                   "руководителя проектов\nруководителю отдела Кудрявицкому А.Е.",
                   "Елистратов", sp.get("supplier") or "", pay_title[:120], amount,
                   zpdate(pay_date), "Счёт #%s, платёж №%s" % (self.spec_id, number),
                   situation, details, "Предлагаю оплатить", "На согласовании", "",
                   datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
        c.commit()
        rid = c.execute("SELECT id FROM zrs_requests WHERE num=? ORDER BY id DESC LIMIT 1",
                        (num,)).fetchone()[0]
        if messagebox.askyesno("ЗРС создана",
                               "ЗРС №%s создана.\n\nКонтрагент: %s\nСумма: %s\nПроект: %s\n\n"
                               "Открыть окно ЗРС?" % (num, sp.get("supplier") or "—",
                                                      money(amount), project or "—"), parent=self):
            try:
                dlg = ZrsDialog(self, self.db_manager, project, None)
                dlg._id = rid
                dlg.reload()
                if dlg.tree.exists(str(rid)):
                    dlg.tree.selection_set(str(rid))
                    dlg.tree.see(str(rid))
            except Exception as e:
                messagebox.showerror("ЗРС", str(e), parent=self)
