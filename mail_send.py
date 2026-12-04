# -*- coding: utf-8 -*-
"""Отправка писем по SMTP (Mail.ru) + формирование отчёта по работе План-Факта.

Адрес получателя хранится в настройках облака (cloud_config.json → report_email).
Логин/пароль приложения берутся из настроек почты (mail_db, пароль локально).
"""
import smtplib
import ssl
import threading
import tkinter as tk
from email.message import EmailMessage
from email.utils import formatdate
from tkinter import ttk, messagebox


class MailSendError(Exception):
    pass


# ======================================================================
def get_report_email():
    """Адрес получателя отчётов из настроек облака."""
    try:
        from cloud_sync import load_config
        return (load_config().get("report_email") or "").strip()
    except Exception:
        return ""


def set_report_email(addr):
    """Сохраняет адрес получателя в настройки облака."""
    addr = (addr or "").strip()
    try:
        from cloud_sync import load_config
        cfg = load_config()
        cfg["report_email"] = addr
        try:
            from cloud_sync import save_config
            save_config(cfg)
            return True
        except Exception:
            pass
        # запасной путь — прямая запись в cloud_config.json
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


def _sender_cfg(app=None):
    """Логин/пароль SMTP — из настроек почты (mail_db)."""
    mdb = getattr(app, "mail_db", None) if app is not None else None
    if mdb is None:
        try:
            from mail_db import MailDatabase
            mdb = MailDatabase()
        except Exception as e:
            raise MailSendError(f"База настроек почты недоступна: {e}")
    st = mdb.get_settings()
    if not st.get("email") or not st.get("password"):
        raise MailSendError("Не заданы e-mail или пароль приложения.\n"
                            "Откройте «Переписка → Настройка почты».\n"
                            "Для Mail.ru нужен ПАРОЛЬ ДЛЯ ВНЕШНИХ ПРИЛОЖЕНИЙ.")
    return st


def send_mail(to_addrs, subject, body, app=None, log=print):
    """Отправка через smtp.mail.ru:465 (SSL). to_addrs — строка или список."""
    if isinstance(to_addrs, str):
        to_list = [a.strip() for a in to_addrs.replace(";", ",").split(",") if a.strip()]
    else:
        to_list = [str(a).strip() for a in to_addrs if str(a).strip()]
    if not to_list:
        raise MailSendError("Не указан адрес получателя.\n"
                            "Задайте его в «Облако → Подключение → E-mail для отчётов».")
    st = _sender_cfg(app)
    user = st["email"].strip()
    pwd = st["password"]

    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = ", ".join(to_list)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body)

    host = st.get("smtp_host") or "smtp.mail.ru"
    port = int(st.get("smtp_port") or 465)
    try:
        if port == 587:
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
    """Тема и тело письма по строке План-Факта."""
    row = dict(row)
    mm = metrics or {}
    name = row.get("name") or ""
    sp = row.get("start_plan") or "—"
    ep = row.get("end_plan") or "—"
    subject = f"{project} · {name} · план {sp} — {ep}"

    def g(k, d="—"):
        v = row.get(k)
        return d if v in (None, "", 0) and k not in ("progress",) else v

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
    """Предпросмотр и отправка письма по работе План-Факта."""

    def __init__(self, parent, app, subject, body, to_default=""):
        super().__init__(parent)
        self.app = app
        self.title("Отправить письмо по работе")
        self.geometry("860x640")
        self.transient(parent)
        self._busy = False

        f = ttk.Frame(self, padding=10)
        f.pack(fill="x")
        ttk.Label(f, text="Кому:").grid(row=0, column=0, sticky="w")
        self.e_to = ttk.Entry(f, width=70)
        self.e_to.grid(row=0, column=1, sticky="ew", pady=3)
        self.e_to.insert(0, to_default)
        ttk.Label(f, text="Тема:").grid(row=1, column=0, sticky="w")
        self.e_subj = ttk.Entry(f, width=70)
        self.e_subj.grid(row=1, column=1, sticky="ew", pady=3)
        self.e_subj.insert(0, subject)
        f.grid_columnconfigure(1, weight=1)

        ttk.Label(self, padding=(10, 0), foreground="gray",
                  text="Адрес по умолчанию задаётся в «Облако → Подключение → E-mail для отчётов». "
                       "Несколько адресов — через запятую."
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
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def send(self):
        if self._busy:
            return
        to = self.e_to.get().strip()
        subj = self.e_subj.get().strip()
        body = self.txt.get("1.0", tk.END).rstrip()
        if not to:
            messagebox.showwarning("Внимание", "Укажите адрес получателя!", parent=self)
            return
        self._busy = True
        self.btn.config(state="disabled")
        self.lbl.config(foreground="#0066cc", text="Отправка…")
        set_report_email(to.split(",")[0].strip())

        def work():
            try:
                send_mail(to, subj, body, app=self.app, log=print)
                self.after(0, self._done)
            except Exception as e:
                m = f"{type(e).__name__}: {e}"
                self.after(0, lambda x=m: self._fail(x))
        threading.Thread(target=work, daemon=True).start()

    def _done(self):
        self._busy = False
        self.btn.config(state="normal")
        self.lbl.config(foreground="#198754", text="✓ Письмо отправлено")
        try:
            if hasattr(self.app, "log_action"):
                self.app.log_action(f"План-Факт: письмо отправлено на {self.e_to.get().strip()}")
        except Exception:
            pass
        messagebox.showinfo("Почта", "Письмо отправлено.", parent=self)
        self.destroy()

    def _fail(self, err):
        self._busy = False
        self.btn.config(state="normal")
        self.lbl.config(foreground="#b02a37", text="Ошибка отправки")
        messagebox.showerror("Почта", err, parent=self)