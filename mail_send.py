# -*- coding: utf-8 -*-
"""Отправка писем по SMTP (Mail.ru) + отчёт по работе План-Факта + адресная книга.

Адрес получателя по умолчанию — в настройках облака (cloud_config.json → report_email).
Логин/пароль приложения — из настроек почты (mail_db, пароль хранится локально).
Адресная книга — в mail.db (синхронизируется между устройствами).
"""
import re
import smtplib
import ssl
import threading
import tkinter as tk
from email.message import EmailMessage
from email.utils import formataddr, formatdate
from tkinter import ttk, messagebox


class MailSendError(Exception):
    pass


RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


# ======================================================================
def _mdb(app=None):
    mdb = getattr(app, "mail_db", None) if app is not None else None
    if mdb is None:
        from mail_db import MailDatabase
        mdb = MailDatabase()
    return mdb


def get_report_email():
    try:
        from cloud_sync import load_config
        return (load_config().get("report_email") or "").strip()
    except Exception:
        return ""


def set_report_email(addr):
    addr = (addr or "").strip()
    try:
        from cloud_sync import load_config
        cfg = load_config()
        cfg["report_email"] = addr
        try:
            from cloud_sync import save_config
            save_config(cfg=cfg)
            return True
        except Exception:
            pass
        import json
        import os
        try:
            from paths import DATA_DIR
            base = DATA_DIR
        except Exception:
            base = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(base, "cloud_config.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def extract_emails(text):
    """Из строк вида «Иванов Иван <a@b.ru>, c@d.ru» достаёт адреса."""
    return [m.group(0).lower() for m in RE_EMAIL.finditer(text or "")]


def display_name(row):
    name = f'{row["last_name"] or ""} {row["first_name"] or ""}'.strip()
    return f'{name} <{row["email"]}>' if name else row["email"]


def book_values(app=None):
    """Список строк для выпадающего списка «Кому»."""
    try:
        mdb = _mdb(app)
        if not hasattr(mdb, "get_address_book"):
            return []
        return [display_name(r) for r in mdb.get_address_book()]
    except Exception:
        return []


def remember_addresses(emails, app=None):
    """Новые адреса — в книгу; Фамилия/Имя разбираются из локальной части."""
    added = []
    try:
        mdb = _mdb(app)
        if not hasattr(mdb, "add_address"):
            return added
        for em in emails:
            em = (em or "").strip().lower()
            if not em or mdb.address_exists(em):
                continue
            local = em.split("@")[0]
            parts = [p for p in re.split(r"[._\-]+", local) if p and not p.isdigit()]
            last = parts[0].capitalize() if parts else ""
            first = parts[1].capitalize() if len(parts) > 1 else ""
            if mdb.add_address(last, first, em, "", "добавлено автоматически"):
                added.append(em)
    except Exception as e:
        print(f"[mail_send] адресная книга: {e}")
    return added



# ======================================================================
def sender_display(row):
    name = f'{row.get("last_name") or ""} {row.get("first_name") or ""}'.strip()
    title = (row.get("title") or "").strip()
    label = name or title or row["email"]
    if title and name:
        label = f"{name} ({title})"
    return f'{label} <{row["email"]}>'


def sender_values(app=None):
    try:
        mdb = _mdb(app)
        if not hasattr(mdb, "get_sender_accounts"):
            return []
        return [sender_display(dict(r)) for r in mdb.get_sender_accounts()]
    except Exception:
        return []


def resolve_sender(text, app=None):
    """Из строки «Имя <email>» достаёт аккаунт отправителя."""
    emails = extract_emails(text)
    mdb = _mdb(app)
    if emails and hasattr(mdb, "get_sender_by_email"):
        acc = mdb.get_sender_by_email(emails[0])
        if acc:
            return acc
    if hasattr(mdb, "get_default_sender"):
        acc = mdb.get_default_sender()
        if acc:
            return acc
    return None


def default_sender_display(app=None):
    try:
        mdb = _mdb(app)
        if hasattr(mdb, "get_default_sender"):
            acc = mdb.get_default_sender()
            if acc:
                return sender_display(acc)
    except Exception:
        pass
    vals = sender_values(app)
    return vals[0] if vals else ""

def _sender_cfg(app=None):
    mdb = _mdb(app)
    st = mdb.get_settings()
    if not st.get("email") or not st.get("password"):
        raise MailSendError("Не заданы e-mail или пароль приложения.\n"
                            "Откройте «Переписка → Настройка почты».\n"
                            "Для Mail.ru нужен ПАРОЛЬ ДЛЯ ВНЕШНИХ ПРИЛОЖЕНИЙ.")
    return st


def send_mail(to_addrs, subject, body, app=None, log=print, sender=None):
    to_list = extract_emails(to_addrs if isinstance(to_addrs, str) else ", ".join(to_addrs))
    if not to_list:
        raise MailSendError("Не указан адрес получателя.\n"
                            "Выберите из «Адресной книги» или введите e-mail.")
    acc = sender if isinstance(sender, dict) else resolve_sender(sender, app)
    if acc:
        user = (acc.get("login") or acc["email"]).strip()
        pwd = acc.get("password") or ""
        from_email = acc["email"]
        disp = f'{acc.get("last_name") or ""} {acc.get("first_name") or ""}'.strip()
        host = acc.get("smtp_host") or "smtp.mail.ru"
        port = int(acc.get("smtp_port") or 465)
        use_ssl = bool(acc.get("smtp_ssl", 1))
        if not pwd:
            raise MailSendError(f"Для отправителя {from_email} не задан пароль приложения.\n"
                                "Откройте «База отправителей» и заполните его.")
    else:
        st = _sender_cfg(app)
        user = st["email"].strip()
        pwd = st["password"]
        from_email = st["email"].strip()
        disp = ""
        host = st.get("smtp_host") or "smtp.mail.ru"
        port = int(st.get("smtp_port") or 465)
        use_ssl = True

    msg = EmailMessage()
    msg["From"] = formataddr((disp, from_email)) if disp else from_email
    msg["To"] = ", ".join(to_list)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body)

    try:
        if port == 587 or not use_ssl:
            with smtplib.SMTP(host, port, timeout=60) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(user, pwd)
                s.send_message(msg)
        else:
            with smtplib.SMTP_SSL(host, port, timeout=60,
                                  context=ssl.create_default_context()) as s:
                s.login(user, pwd)
                s.send_message(msg)
        log(f"[mail_send] отправлено: {', '.join(to_list)}")
        return True
    except smtplib.SMTPAuthenticationError:
        raise MailSendError("SMTP: вход не выполнен.\n"
                            "Проверьте пароль для внешних приложений в «Настройке почты».")
    except Exception as e:
        raise MailSendError(f"SMTP {host}:{port} — {type(e).__name__}: {e}")


# ======================================================================
def build_work_report(db, project, row, metrics=None):
    row = dict(row)
    mm = metrics or {}
    name = row.get("name") or ""
    sp = row.get("start_plan") or "—"
    ep = row.get("end_plan") or "—"
    subject = f"{project} · {name} · план {sp} — {ep}"

    def g(k, d="—"):
        v = row.get(k)
        return d if v in (None, "") else v

    def money(v):
        try:
            return f"{float(v):,.2f}".replace(",", " ")
        except (TypeError, ValueError):
            return "—"

    link = "—"
    if row.get("link_order_batch"):
        link = f'Заказ №{row["link_order_batch"]}'
    elif row.get("link_spec_id"):
        link = f'Счёт #{row["link_spec_id"]} (ЗАКУПКИ РОССИЯ)'

    dur = f'{float(row.get("duration_qty") or 0):g} {row.get("duration_unit") or ""}'.strip()
    lines = [
        f"Проект: {project}",
        f"Работа №{row.get('number')}: {name}",
        "",
        "=== Сроки ===",
        f"Начало план:       {sp}",
        f"Начало факт:       {g('start_fact')}",
        f"Выполнение:        {dur or '—'}",
        f"Окончание план:    {ep}",
        f"Окончание факт:    {g('end_fact')}",
        f"Дата напоминания:  {g('remind_date')}",
        "",
        "=== Состояние ===",
        f"Подпроект:         {g('subproject')}",
        f"Тип работ:         {g('work_type')}",
        f"Ответственный:     {g('responsible')}",
        f"Статус:            {g('status')}",
        f"Выполнение, %:     {row.get('progress') or 0}",
        f"Веха:              {'да' if row.get('is_milestone') else 'нет'}",
        f"Заблокирована:     {'да' if row.get('is_blocked') else 'нет'}",
        f"Причина задержки:  {g('delay_reason')}",
        "",
        "=== Контроль ===",
        f"Отклонение, дн:    {mm.get('delta') if mm.get('delta') is not None else '—'}",
        f"Прогноз окончания: {mm.get('forecast') or '—'}",
        f"Резерв, дн:        {mm.get('slack') if mm.get('slack') is not None else '—'}",
        f"Критическая:       {'да' if mm.get('critical') else 'нет'}",
        f"Сдвиг от базы, дн: {mm.get('base_shift') if mm.get('base_shift') is not None else '—'}",
        f"Зависит от:        {mm.get('depends') or '—'}",
        "",
        "=== Прочее ===",
        f"Стоимость (вес):   {money(row.get('cost_weight'))} ₽",
        f"Связь:             {link}",
        f"Даты из заказа:    {'да' if row.get('auto_dates') else 'нет'}",
        f"Уведомлять за, дн: {row.get('notify_days') or 3}",
        "",
        "Комментарии:",
        (row.get("comment") or "—"),
        "",
        "---",
        "Письмо сформировано программой «Управление проектами».",
    ]
    return subject, "\n".join(lines)


# ======================================================================
class ReportMailDialog(tk.Toplevel):
    """Предпросмотр и отправка письма: «Кому» — список из адресной книги."""

    def __init__(self, parent, app, subject, body, to_default=""):
        super().__init__(parent)
        self.app = app
        self.title("Отправить письмо по работе")
        self.geometry("900x660")
        self.transient(parent)
        self._busy = False

        f = ttk.Frame(self, padding=10)
        f.pack(fill="x")
        ttk.Label(f, text="От кого:").grid(row=0, column=0, sticky="w")
        self.c_from = ttk.Combobox(f, width=58)
        self.c_from.grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Button(f, text="База отправителей", command=self.open_senders).grid(
            row=0, column=2, sticky="w", padx=6)
        ttk.Label(f, text="Кому:").grid(row=1, column=0, sticky="w")
        self.c_to = ttk.Combobox(f, width=58)
        self.c_to.grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(f, text="Адресная книга", command=self.open_book).grid(
            row=1, column=2, sticky="w", padx=6)
        ttk.Label(f, text="Тема:").grid(row=2, column=0, sticky="w")
        self.e_subj = ttk.Entry(f, width=70)
        self.e_subj.grid(row=2, column=1, columnspan=2, sticky="ew", pady=3)
        self.e_subj.insert(0, subject)
        f.grid_columnconfigure(1, weight=1)

        ttk.Label(self, padding=(10, 0), foreground="gray", justify="left",
                  text="Выберите получателя из списка или впишите e-mail вручную "
                       "(несколько — через запятую).\n"
                       "Новые адреса сохраняются в адресную книгу автоматически."
                  ).pack(fill="x")

        bf = ttk.LabelFrame(self, text="Текст письма", padding=6)
        bf.pack(fill="both", expand=True, padx=10, pady=6)
        self.txt = tk.Text(bf, wrap=tk.WORD, font=("Consolas", 10))
        vs = ttk.Scrollbar(bf, orient=tk.VERTICAL, command=self.txt.yview)
        self.txt.configure(yscroll=vs.set)
        self.txt.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")
        self.txt.insert("1.0", body)

        bot = ttk.Frame(self, padding=(10, 0, 10, 10))
        bot.pack(fill="x")
        self.btn = ttk.Button(bot, text="Отправить", command=self.send)
        self.btn.pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=4)
        self.lbl = ttk.Label(bot, text="", foreground="#0066cc")
        self.lbl.pack(side=tk.LEFT, padx=12)
        self.bind("<Escape>", lambda e: self.destroy())

        self.refresh_senders()
        self.refresh_book()
        if to_default:
            self.c_to.set(self._match_default(to_default))
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _match_default(self, addr):
        """Подставляет «Фамилия Имя <email>», если адрес есть в книге."""
        addr = (addr or "").strip().lower()
        try:
            mdb = _mdb(self.app)
            if hasattr(mdb, "get_address_book"):
                for r in mdb.get_address_book():
                    if (r["email"] or "").lower() == addr:
                        return display_name(r)
        except Exception:
            pass
        return addr

    def refresh_senders(self):
        vals = sender_values(self.app)
        cur = self.c_from.get()
        self.c_from["values"] = vals
        if cur and cur in vals:
            self.c_from.set(cur)
        else:
            self.c_from.set(default_sender_display(self.app))

    def open_senders(self):
        try:
            from dialogs.sender_accounts_dialog import SenderAccountsDialog
        except ImportError as e:
            messagebox.showerror("База отправителей", f"Модуль недоступен:\n{e}", parent=self)
            return
        dlg = SenderAccountsDialog(self, _mdb(self.app), on_changed=self.refresh_senders)
        self.wait_window(dlg)
        self.refresh_senders()

    def refresh_book(self):
        vals = book_values(self.app)
        cur = self.c_to.get()
        self.c_to["values"] = vals
        if cur:
            self.c_to.set(cur)
        elif vals:
            self.c_to.set(vals[0])

    def open_book(self):
        try:
            from dialogs.address_book_dialog import AddressBookDialog
        except ImportError as e:
            messagebox.showerror("Адресная книга",
                                 f"Модуль недоступен:\n{e}", parent=self)
            return
        dlg = AddressBookDialog(self, _mdb(self.app), on_changed=self.refresh_book)
        self.wait_window(dlg)
        self.refresh_book()

    def send(self):
        if self._busy:
            return
        raw = self.c_to.get().strip()
        emails = extract_emails(raw)
        if not emails:
            messagebox.showwarning("Внимание",
                                   "Выберите получателя из списка или введите e-mail!",
                                   parent=self)
            return
        subj = self.e_subj.get().strip()
        body = self.txt.get("1.0", tk.END).rstrip()
        self._busy = True
        self.btn.config(state="disabled")
        self.lbl.config(foreground="#0066cc", text="Отправка…")
        set_report_email(emails[0])
        try:
            acc = resolve_sender(self.c_from.get(), self.app)
            if acc:
                _mdb(self.app).set_default_sender(acc["id"])
        except Exception:
            pass

        def work():
            try:
                acc = resolve_sender(self.c_from.get(), self.app)
                send_mail(raw, subj, body, app=self.app, log=print, sender=acc)
                added = remember_addresses(emails, app=self.app)
                self.after(0, lambda: self._done(added))
            except Exception as e:
                m = f"{type(e).__name__}: {e}"
                self.after(0, lambda x=m: self._fail(x))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, added):
        self._busy = False
        self.btn.config(state="normal")
        self.refresh_book()
        self.lbl.config(foreground="#198754", text="✓ Письмо отправлено")
        try:
            if hasattr(self.app, "log_action"):
                self.app.log_action(f"План-Факт: письмо отправлено на {self.c_to.get().strip()}")
        except Exception:
            pass
        msg = "Письмо отправлено."
        if added:
            msg += ("\n\nВ адресную книгу добавлены:\n" + "\n".join(added) +
                    "\n\nОткройте «Адресная книга» и уточните Фамилию и Имя.")
        messagebox.showinfo("Почта", msg, parent=self)
        self.destroy()

    def _fail(self, err):
        self._busy = False
        self.btn.config(state="normal")
        self.lbl.config(foreground="#b02a37", text="Ошибка отправки")
        messagebox.showerror("Почта", err, parent=self)