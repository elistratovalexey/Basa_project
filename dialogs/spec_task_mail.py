# -*- coding: utf-8 -*-
"""Отправка задачи по счёту на elistratov.task@mail.ru с расчётной датой получения."""
import re
import smtplib
import ssl
import threading
import webbrowser
import urllib.parse
import tkinter as tk
from tkinter import ttk, messagebox
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formatdate
from datetime import datetime, timedelta

TARGET = "elistratov.task@mail.ru"
DFMT = "%d.%m.%Y"
LABELS = {
    "поставщик": "supplier", "наименование": "name", "сумма": "total",
    "сумма без ндс": "total_no_vat", "валюта": "currency",
    "срок поставки": "delivery_term", "единица": "delivery_unit",
    "дата оплаты": "payment_date", "дата поставки": "delivery_date",
    "дата счёта": "invoice_date", "адрес доставки": "delivery_address",
    "примечание": "note",
}
HOSTS = {"mail.ru": "smtp.mail.ru", "bk.ru": "smtp.mail.ru", "inbox.ru": "smtp.mail.ru",
         "list.ru": "smtp.mail.ru", "internet.ru": "smtp.mail.ru",
         "yandex.ru": "smtp.yandex.ru", "ya.ru": "smtp.yandex.ru",
         "gmail.com": "smtp.gmail.com", "rambler.ru": "smtp.rambler.ru"}


def _all(w):
    out = []
    def walk(x):
        for c in x.winfo_children():
            out.append(c)
            walk(c)
    walk(w)
    return out


def _val(w):
    if isinstance(w, tk.Text):
        return w.get("1.0", tk.END).strip()
    if isinstance(w, (ttk.Frame, tk.Frame)):
        for c in w.winfo_children():
            if isinstance(c, (ttk.Combobox, ttk.Entry, tk.Entry)):
                return c.get().strip()
        return ""
    try:
        return w.get().strip()
    except Exception:
        return ""


def collect(win):
    """Значения формы: подпись слева -> виджет справа в той же строке сетки."""
    rows = {}
    for w in _all(win):
        try:
            gi = w.grid_info()
        except Exception:
            gi = {}
        if gi:
            rows.setdefault((str(w.master), str(gi.get("row"))), []).append((w, gi))
    data = {}
    for items in rows.values():
        labs = [(w, g) for w, g in items if isinstance(w, (ttk.Label, tk.Label))]
        flds = [(w, g) for w, g in items
                if isinstance(w, (ttk.Entry, tk.Entry, ttk.Combobox, tk.Text, ttk.Frame))]
        for lw, lg in labs:
            try:
                txt = str(lw.cget("text")).strip().rstrip(":").strip().lower()
            except Exception:
                continue
            field = LABELS.get(txt)
            if not field:
                continue
            best = None
            for fw, fg in flds:
                try:
                    if int(fg.get("column", 0)) > int(lg.get("column", 0)):
                        if best is None or int(fg.get("column", 0)) < int(best[1].get("column", 0)):
                            best = (fw, fg)
                except Exception:
                    continue
            if best:
                data[field] = _val(best[0])
    return data


def _parse(s):
    s = str(s or "").strip()
    for f in (DFMT, "%d.%m.%y", "%d-%m-%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    return None


def _num(v):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def receipt_date(db, data):
    """Расчётная дата получения: явная дата поставки, иначе оплата + срок."""
    if str(data.get("delivery_date") or "").strip():
        return data["delivery_date"], "дата поставки указана в счёте"
    base = data.get("payment_date") or data.get("invoice_date") or datetime.now().strftime(DFMT)
    n = int(_num(data.get("delivery_term")))
    unit = data.get("delivery_unit") or "Календарные дни"
    if n <= 0:
        return base, "срок поставки не задан — принята дата оплаты"
    country = "Россия"
    try:
        if hasattr(db, "get_supplier_country"):
            country = db.get_supplier_country(data.get("supplier") or "") or "Россия"
    except Exception:
        pass
    fn = getattr(db, "calc_date", None)
    if callable(fn):
        try:
            r = fn(base, n, unit, country)
            if r:
                return r, "%d %s от даты оплаты %s (календарь: %s)" % (n, unit.lower(), base, country)
        except Exception:
            pass
    d = _parse(base) or datetime.now()
    u = unit.lower()
    if "нед" in u:
        d += timedelta(days=7 * n)
    elif "мес" in u:
        y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
        day = min(d.day, [31, 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28,
                          31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
        d = d.replace(year=y, month=m, day=day)
    elif "раб" in u:
        added = 0
        while added < n:
            d += timedelta(days=1)
            if d.weekday() < 5:
                added += 1
    else:
        d += timedelta(days=n)
    return d.strftime(DFMT), "%d %s от даты оплаты %s" % (n, unit.lower(), base)


def money(v):
    return "{:,.2f}".format(_num(v)).replace(",", " ")


def build_body(data, items, project, recv, how, spec_id=None):
    cur = data.get("currency") or "RUB"
    L = ["ЗАДАЧА ПО СЧЁТУ", "=" * 60, ""]
    if spec_id:
        L.append("Счёт №: %s" % spec_id)
    L += ["Проект: %s" % (project or "—"),
          "Поставщик: %s" % (data.get("supplier") or "—"),
          "Наименование: %s" % (data.get("name") or "—")]
    if data.get("invoice_date"):
        L.append("Дата счёта: %s" % data["invoice_date"])
    if _num(data.get("total_no_vat")):
        L.append("Сумма без НДС: %s %s" % (money(data["total_no_vat"]), cur))
    L += ["Сумма с НДС: %s %s" % (money(data.get("total")), cur),
          "Срок поставки: %s %s" % (data.get("delivery_term") or "—", data.get("delivery_unit") or ""),
          "Дата оплаты: %s" % (data.get("payment_date") or "—"),
          "",
          ">>> РАСЧЁТНАЯ ДАТА ПОЛУЧЕНИЯ: %s <<<" % recv,
          "    (%s)" % how, ""]
    if data.get("delivery_address"):
        L.append("Адрес доставки: %s" % data["delivery_address"])
    if data.get("note"):
        L += ["", "Примечание:", data["note"]]
    if items:
        L += ["", "ПОЗИЦИИ СЧЁТА", "-" * 60]
        for i, it in enumerate(items, 1):
            d = dict(it)
            L.append("%d. %s — %s × %s = %s %s" % (
                i, d.get("name") or "", d.get("quantity") or 0,
                money(d.get("price")), money(d.get("total")), cur))
            if d.get("delivery_term"):
                L.append("   срок: %s %s" % (d["delivery_term"], d.get("delivery_unit") or ""))
    L += ["", "-" * 60,
          "Письмо сформировано программой «Управление проектами».",
          datetime.now().strftime("%d.%m.%Y %H:%M:%S")]
    return "\n".join(L)


def _settings():
    try:
        from mail_db import MailDatabase
        m = MailDatabase(log=lambda *a, **k: None)
        st = m.get_settings() or {}
        try:
            m.close()
        except Exception:
            pass
        return dict(st)
    except Exception:
        return {}


def _creds(st):
    email = ""
    for k in ("email", "login", "user", "smtp_user", "address", "mail"):
        v = st.get(k)
        if v and "@" in str(v):
            email = str(v).strip()
            break
    pwd = ""
    for k in ("password", "smtp_password", "pass", "app_password", "pwd"):
        if st.get(k):
            pwd = str(st[k])
            break
    host = str(st.get("smtp_host") or st.get("smtp_server") or "").strip()
    try:
        port = int(st.get("smtp_port") or 0)
    except Exception:
        port = 0
    if not host and email:
        host = HOSTS.get(email.split("@")[-1].lower(), "smtp." + email.split("@")[-1].lower())
    return email, pwd, host, port or 465


def send_mail(subject, body, parent=None):
    st = _settings()
    email, pwd, host, port = _creds(st)
    if not email or not pwd:
        raise RuntimeError("Не заданы почта/пароль. Откройте вкладку «Переписка» → настройки почты "
                           "(для mail.ru нужен пароль внешнего приложения).")
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = email
    msg["To"] = TARGET
    msg["Date"] = formatdate(localtime=True)
    ctx = ssl.create_default_context()
    if port == 587:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(email, pwd)
            s.sendmail(email, [TARGET], msg.as_string())
    else:
        with smtplib.SMTP_SSL(host, port, timeout=30, context=ctx) as s:
            s.login(email, pwd)
            s.sendmail(email, [TARGET], msg.as_string())
    return "%s:%s от %s" % (host, port, email)


def attach(win, args=(), kwargs=None):
    """Добавляет кнопку «Отправить задачу» рядом с «Сохранить»."""
    kwargs = kwargs or {}
    db, data, spec_id = None, {}, None
    for a in list(args) + list(kwargs.values()):
        if hasattr(a, "conn") and hasattr(a, "get_purchase_spec_items"):
            db = a
        elif hasattr(a, "conn") and db is None:
            db = a
        elif isinstance(a, dict):
            data = dict(a)
            spec_id = a.get("id")
    if db is None:
        return False
    host = None
    for w in _all(win):
        if isinstance(w, (ttk.Button, tk.Button)):
            try:
                if str(w.cget("text")).strip() == "Сохранить":
                    host = w.master
                    break
            except Exception:
                pass
    if host is None:
        return False

    def task():
        vals = dict(data)
        vals.update({k: v for k, v in collect(win).items() if v != ""})
        items = []
        if spec_id:
            try:
                items = list(db.get_purchase_spec_items(spec_id))
            except Exception:
                items = []
        project = ""
        try:
            pid = data.get("project_id")
            if pid:
                r = db.conn.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()
                project = r[0] if r else ""
        except Exception:
            pass
        recv, how = receipt_date(db, vals)
        subject = "Задача: %s — %s (получение %s)" % (
            vals.get("supplier") or "счёт", vals.get("name") or "", recv)
        body = build_body(vals, items, project, recv, how, spec_id)
        if not messagebox.askyesno(
                "Отправить задачу",
                "Кому: %s\n\nПоставщик: %s\nСумма: %s %s\nРасчётная дата получения: %s\n\nОтправить?"
                % (TARGET, vals.get("supplier") or "—", money(vals.get("total")),
                   vals.get("currency") or "RUB", recv), parent=win):
            return

        def work():
            try:
                info = send_mail(subject, body, win)
                win.after(0, lambda: messagebox.showinfo(
                    "Задача отправлена", "Письмо ушло на %s\n\n%s\n\nДата получения: %s"
                    % (TARGET, info, recv), parent=win))
            except Exception as e:
                def fail():
                    if messagebox.askyesno(
                            "Отправка не удалась",
                            "%s\n\nОткрыть почтовый клиент с этим письмом?" % e, parent=win):
                        url = "mailto:%s?subject=%s&body=%s" % (
                            TARGET, urllib.parse.quote(subject),
                            urllib.parse.quote(body[:1500]))
                        try:
                            webbrowser.open(url)
                        except Exception:
                            pass
                win.after(0, fail)
        threading.Thread(target=work, daemon=True).start()

    b = ttk.Button(host, text="Отправить задачу", command=task)
    try:
        b.pack(side=tk.LEFT, padx=5)
    except Exception:
        try:
            b.grid(row=0, column=90, padx=5, sticky="w")
        except Exception:
            return False
    return True
