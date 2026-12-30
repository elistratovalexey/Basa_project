# -*- coding: utf-8 -*-
"""Договор АМИС: ядро расчёта, хранение листов, расходы из Заказов/Закупок, курс ЦБ, Excel."""
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

DFMT = "%d.%m.%Y"
COST_SHEETS = ["Оснастку", "МК", "Система безопастности", "Монтаж", "Обучение",
               "ПНР", "Программа", "Ввод в эксплуатацию", "КД"]
ROLES = ["Слесарь", "Сваршик", "Токарь", "Электронщик", "Инженер-технолог", "Конструктор"]
DEF_NORMS = {
    "city": "Новочеркасск", "per_diem": 700.0, "hotel": 5000.0, "flight": 0.0, "taxi": 2500.0,
    "salary_month": {"Слесарь": 120000, "Токарь": 120000, "Инженер-технолог": 150000,
                     "Электронщик": 150000, "Сваршик": 130000, "Конструктор": 130000},
    "work_days_year": 247, "unforeseen_pct": 40.0, "sales_pct": 60.0, "vat": 22.0,
    "day_rates": {"Слесарь": 8845, "Токарь": 8845, "Сваршик": 9583,
                  "Конструктор": 9583, "Инженер-технолог": 11057,
                  "Электронщик": 11057},
    "norm_day_price": 6581.0, "amis_share": 50.0, "delivery": 400000.0, "orders_coef": 1.8,
    "finance_with_vat": 1,
    "sell_source": "contract",
}


def num(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


def money(v):
    return "{:,.2f}".format(num(v)).replace(",", " ").replace(".", ",") + " ₽"


def pdate(v):
    if not v:
        return ""
    if isinstance(v, datetime):
        return v.strftime(DFMT)
    t = str(v).strip()
    for f in (DFMT, "%d.%m.%y", "%d-%m-%y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(t, f).strftime(DFMT)
        except ValueError:
            pass
    return t


def dord(v):
    try:
        return datetime.strptime(pdate(v), DFMT).toordinal()
    except Exception:
        return 99999999


def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS amis_contracts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_name TEXT UNIQUE NOT NULL,
        rate REAL DEFAULT 0, rate_date TEXT DEFAULT '', first_payment TEXT DEFAULT '',
        norms TEXT DEFAULT '', updated_at TEXT DEFAULT '')""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(amis_contracts)")}
    for c in ("doc_num", "doc_date", "doc_path", "doc_params"):
        if c not in have:
            conn.execute("ALTER TABLE amis_contracts ADD COLUMN %s TEXT DEFAULT ''" % c)
    conn.execute("""CREATE TABLE IF NOT EXISTS amis_contract_sheets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, contract_id INTEGER NOT NULL,
        name TEXT NOT NULL, pos INTEGER DEFAULT 0, kind TEXT DEFAULT 'cost',
        enabled INTEGER DEFAULT 1, data TEXT DEFAULT '')""")
    conn.commit()


def contracts(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM amis_contracts ORDER BY project_name")]


def new_contract(conn, project):
    ensure(conn)
    cur = conn.execute("INSERT OR IGNORE INTO amis_contracts (project_name, norms, updated_at) "
                       "VALUES (?,?,?)", (project, json.dumps(DEF_NORMS, ensure_ascii=False),
                                          datetime.now().strftime("%d.%m.%Y %H:%M:%S")))
    conn.commit()
    r = conn.execute("SELECT id FROM amis_contracts WHERE project_name=?", (project,)).fetchone()
    cid = r[0]
    if not conn.execute("SELECT id FROM amis_contract_sheets WHERE contract_id=?", (cid,)).fetchone():
        add_sheet(conn, cid, "Входящие данные", "input", {"rows": []})
        add_sheet(conn, cid, "Расчет", "calc", {})
        for i, n in enumerate(COST_SHEETS):
            add_sheet(conn, cid, n, "cost", {"rows": [], "staff": [], "trip": {}})
        add_sheet(conn, cid, "Нормы", "norms", {})
        add_sheet(conn, cid, "Договор", "doc", {})
    return cid


def sheets(conn, cid):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM amis_contract_sheets WHERE contract_id=? ORDER BY pos, id", (cid,))]


def add_sheet(conn, cid, name, kind="cost", data=None):
    pos = conn.execute("SELECT IFNULL(MAX(pos),-1)+1 p FROM amis_contract_sheets "
                       "WHERE contract_id=?", (cid,)).fetchone()[0]
    conn.execute("INSERT INTO amis_contract_sheets (contract_id,name,pos,kind,enabled,data) "
                 "VALUES (?,?,?,?,1,?)", (cid, name, pos, kind,
                                          json.dumps(data or {}, ensure_ascii=False)))
    conn.commit()


def del_sheet(conn, sid):
    conn.execute("DELETE FROM amis_contract_sheets WHERE id=?", (sid,))
    conn.commit()


def save_sheet(conn, sid, data=None, enabled=None, name=None):
    if data is not None:
        conn.execute("UPDATE amis_contract_sheets SET data=? WHERE id=?",
                     (json.dumps(data, ensure_ascii=False), sid))
    if enabled is not None:
        conn.execute("UPDATE amis_contract_sheets SET enabled=? WHERE id=?",
                     (1 if enabled else 0, sid))
    if name:
        conn.execute("UPDATE amis_contract_sheets SET name=? WHERE id=?", (name, sid))
    conn.commit()


def sheet_data(sh):
    try:
        return json.loads(sh.get("data") or "{}")
    except Exception:
        return {}


def norms(conn, cid):
    r = conn.execute("SELECT norms FROM amis_contracts WHERE id=?", (cid,)).fetchone()
    d = dict(DEF_NORMS)
    try:
        d.update(json.loads((r[0] if r else "") or "{}"))
    except Exception:
        pass
    d.setdefault("salary_month", DEF_NORMS["salary_month"])
    try:
        d = norms_roles(conn, d)
    except Exception:
        pass
    return d


def save_norms(conn, cid, d):
    conn.execute("UPDATE amis_contracts SET norms=?, updated_at=? WHERE id=?",
                 (json.dumps(d, ensure_ascii=False),
                  datetime.now().strftime("%d.%m.%Y %H:%M:%S"), cid))
    conn.commit()


def day_rate(role, nm):
    """Ставка ₽/сутки: устойчиво к написанию категории, всегда ненулевая."""
    r = _lookup(nm.get("day_rates"), role)
    if r > 0:
        return r
    m = _lookup(nm.get("salary_month"), role)
    days = num(nm.get("work_days_year"), 247) or 247
    if m > 0:
        return m * 12.0 / days
    r = _lookup(DEF_NORMS.get("day_rates"), role)
    if r > 0:
        return r
    m = _lookup(DEF_NORMS.get("salary_month"), role)
    if m > 0:
        return m * 12.0 / days
    return num(nm.get("norm_day_price"), 6581) or 6581.0


def staff_cost(data, nm):
    total = 0.0
    rows = []
    for s in data.get("staff") or []:
        role = s.get("role") or "Слесарь"
        cnt, days = num(s.get("count")), num(s.get("days"))
        r = num(s.get("rate")) or day_rate(role, nm)
        v = cnt * days * r
        total += v
        rows.append((role, cnt, days, r, v))
    return total, rows


def trip_cost(data, nm):
    """Командировки по всем группам ролей."""
    c = trip_calc(data, nm)
    rows = []
    for role, d, p, rate, tr, sal, tot in c["detail"]:
        rows.append(("%s · командировка" % role, d, p,
                     c["rates"]["per_diem"] + c["rates"]["hotel"], tr))
        rows.append(("%s · ЗП" % role, d, p, rate, sal))
    return c["total"], rows


def sheet_total(data, nm):
    rows = [(r.get("name") or "", num(r.get("qty"), 1), num(r.get("price")),
             num(r.get("qty"), 1) * num(r.get("price")))
            for r in (data.get("rows") or [])]
    base = sum(r[3] for r in rows)
    st, srows = staff_cost(data, nm)
    tp, trows = trip_cost(data, nm)
    sub = base + st + tp
    pct = num(data.get("unforeseen_pct"), num(nm.get("unforeseen_pct"), 40))
    unf = sub * pct / 100.0
    total = sub + unf
    _tc = trip_calc(data, nm)
    tsum, tsal = _tc["travel"], _tc["salary"]
    return {"rows": rows, "base": base, "staff": st, "staff_rows": srows,
            "trip": tp, "trip_rows": trows, "trip_travel": tsum, "trip_salary": tsal,
            "unforeseen": unf, "pct": pct, "total": total}


def iterate_sales(S, C, D, p, tol=0.01, max_iter=500):
    """R = p*M, M = S - C - D - R. Итерации + точное решение."""
    base = S - C - D
    M, R, n = base, 0.0, 0
    for n in range(1, max_iter + 1):
        R = p * M
        newM = base - R
        if abs(newM - M) < tol:
            M = newM
            break
        M = newM
    exact = base / (1.0 + p) if (1.0 + p) else base
    return {"margin": M, "sales_cost": R, "iters": n, "exact_margin": exact,
            "exact_sales": p * exact}


def first_payment(db, project):
    try:
        pid = db.get_project_id(project)
        if not pid:
            return ""
        rows = [dict(r) for r in db.get_payments(pid)]
        paid = [r for r in rows if r.get("paid")]
        use = paid or rows
        use = [r for r in use if pdate(r.get("date"))]
        if not use:
            return ""
        return pdate(min(use, key=lambda r: dord(r.get("date"))).get("date"))
    except Exception:
        return ""


def cbr_rates(date_str=""):
    url = "https://www.cbr.ru/scripts/XML_daily.asp"
    d = pdate(date_str)
    if d:
        url += "?date_req=" + d.replace(".", "/")
    with urllib.request.urlopen(url, timeout=20) as resp:
        root = ET.fromstring(resp.read().decode("windows-1251"))
    out = {"RUB": 1.0}
    for v in root.findall("Valute"):
        code = v.findtext("CharCode")
        val = num(v.findtext("Value"))
        nom = num(v.findtext("Nominal"), 1) or 1
        out[code] = val / nom
    return out


def fix_rate(conn, db, cid, project, log=None):
    d = first_payment(db, project)
    if not d:
        d = datetime.now().strftime(DFMT)
    rates = cbr_rates(d)
    try:
        db.save_rates(rates, d)
    except Exception:
        pass
    conn.execute("UPDATE amis_contracts SET rate=?, rate_date=?, first_payment=? WHERE id=?",
                 (rates.get("EUR", 0.0), d, d, cid))
    conn.commit()
    if log:
        log("Курс ЦБ на %s: EUR %.4f" % (d, rates.get("EUR", 0.0)))
    return d, rates.get("EUR", 0.0)


def project_costs(db, conn, project, date_str="", vat=0.0):
    """Расходы: Заказы → ВЕКТОР (× коэф), Закупки Россия → по плательщику."""
    out = {"vector_orders": 0.0, "vector_specs": 0.0, "amis_specs": 0.0, "rows": []}
    try:
        pid = db.get_project_id(project)
    except Exception:
        pid = None
    coef = 1.8
    try:
        coef = db.get_orders_cost_coef(project)
    except Exception:
        pass

    def rub(v, cur):
        try:
            return v * db.get_rate(cur, date_str)
        except Exception:
            return v
    c = conn.cursor()
    for o in c.execute("SELECT article,name,quantity,price,currency FROM orders "
                       "WHERE project_name=?", (project,)):
        d = dict(o)
        base = num(d.get("quantity")) * num(d.get("price"))
        v = rub(base * coef, d.get("currency"))
        out["vector_orders"] += v
        out["rows"].append(("ВЕКТОР", "Заказ", (d.get("article") or d.get("name") or ""), v))
    try:
        from dialogs.pru_inline import payer_get
    except Exception:
        payer_get = lambda *a: ""
    spec_cols = {r[1] for r in c.execute("PRAGMA table_info(purchase_specifications)")}
    has_nv = "total_no_vat" in spec_cols
    sel = ("SELECT id,supplier,name,total," + ("total_no_vat," if has_nv else "") +
           "quantity,price,currency,note FROM purchase_specifications WHERE project_id=?")
    for s in c.execute(sel, (pid,)):
        d = dict(s)
        gross = num(d.get("total")) or num(d.get("quantity")) * num(d.get("price"))
        if gross <= 0:
            continue
        # total хранится С НДС: берём total_no_vat, иначе снимаем НДС делением
        net = num(d.get("total_no_vat"))
        if net <= 0:
            net = gross / (1.0 + num(vat))
        rv = rub(net, d.get("currency"))
        try:
            payer = payer_get(conn, project, d.get("id")) or ""
        except Exception:
            payer = ""
        blob = (payer + " " + str(d.get("name") or "") + " " + str(d.get("note") or "")).upper()
        owner = "АМИС" if "АМИС" in blob else "ВЕКТОР"
        out["amis_specs" if owner == "АМИС" else "vector_specs"] += rv
        out["rows"].append((owner, "Закупка РФ", "%s · %s" % (d.get("supplier") or "", d.get("name") or ""), rv))
    return out


def calc(conn, db, cid):
    r = conn.execute("SELECT * FROM amis_contracts WHERE id=?", (cid,)).fetchone()
    if not r:
        return {}
    ct = dict(r)
    project = ct["project_name"]
    nm = norms(conn, cid)
    shs = sheets(conn, cid)
    rate = num(ct.get("rate")) or 87.6
    vat = num(nm.get("vat"), 22) / 100.0
    inp = next((s for s in shs if s["kind"] == "input"), None)
    idata = sheet_data(inp) if inp else {}
    sell = 0.0
    sell_rows = []
    for row in idata.get("rows") or []:
        q = num(row.get("qty"), 1)
        pr = num(row.get("price_rub"))
        pe = num(row.get("price_eur"))
        v = q * (pr if pr > 0 else pe * rate)
        sell += v
        sell_rows.append((row.get("owner") or "Вектор", row.get("name") or "", q, pr, pe, v))
    sell_src = "input"
    mode = str(nm.get("sell_source") or "contract")
    if mode != "input":
        fs, frows = finance_sums(conn, db, project, ct.get("rate_date") or "",
                                 vat=vat, with_vat=num(nm.get("finance_with_vat"), 1) > 0)
        order = [mode] + [m for m in ("contract", "payments", "spec", "paid") if m != mode]
        for m in order:
            if fs.get(m):
                target = fs[m]
                sell_src = m
                base = sum(r[5] for r in sell_rows)
                if sell_rows and base > 0:
                    kk = target / base
                    sell_rows = [(o, n, q, pr, pe, v * kk)
                                 for (o, n, q, pr, pe, v) in sell_rows]
                elif sell_rows:
                    each = target / len(sell_rows)
                    sell_rows = [(o, n, q, pr, pe, each)
                                 for (o, n, q, pr, pe, v) in sell_rows]
                else:
                    sell_rows = frows[m]
                sell = sum(r[5] for r in sell_rows)
                break
    costs = []
    amis_sheets = 0.0
    for s in shs:
        if s["kind"] != "cost" or not s["enabled"]:
            continue
        t = sheet_total(sheet_data(s), nm)
        amis_sheets += t["total"]
        costs.append((s["name"], t))
    pc = project_costs(db, conn, project, ct.get("rate_date") or "", vat=vat)
    C = amis_sheets + pc["vector_orders"] + pc["vector_specs"] + pc["amis_specs"]
    D = num(nm.get("delivery"))
    p = num(nm.get("sales_pct"), 60) / 100.0
    it = iterate_sales(sell, C, D, p)
    M = it["margin"]
    share = num(nm.get("amis_share"), 50) / 100.0
    vec_cost = pc["vector_orders"] + pc["vector_specs"]
    ami_cost = pc["amis_specs"] + amis_sheets

    def _grp(o):
        t = str(o or "").lower()
        return "amis" if ("амис" in t or "amis" in t) else "vector"

    gsum = {"vector": 0.0, "amis": 0.0}
    gcnt = {"vector": 0, "amis": 0}
    for r in sell_rows:
        g = _grp(r[0])
        gsum[g] += r[5]
        gcnt[g] += 1
    alloc = []
    for own, name, q, pr, pe, v in sell_rows:
        g = _grp(own)
        pool = vec_cost if g == "vector" else ami_cost
        if gsum[g] > 0:
            c2 = pool * v / gsum[g]
        elif gcnt[g]:
            c2 = pool / gcnt[g]
        else:
            c2 = 0.0
        alloc.append({"owner": own, "name": name, "qty": q, "sale": v,
                      "cost": c2, "margin": v - c2, "group": g})
    ca = contract_amount(ami_cost, M, share, vat)
    return {"contract": ct, "project": project, "norms": nm, "rate": rate, "vat": vat,
            "sell": sell, "sell_rows": sell_rows, "cost_sheets": costs,
            "amis_sheets": amis_sheets, "proj": pc, "cost": C, "delivery": D,
            "sales_pct": p, "it": it, "margin": M, "sales_cost": it["sales_cost"],
            "margin_vat": M * (1 + vat), "sell_vat": sell * (1 + vat),
            "amis_margin": M * (1 + vat) * share, "vector_margin": M * (1 + vat) * (1 - share),
            "alloc": alloc, "vector_cost": vec_cost, "amis_cost": ami_cost,
            "sell_source": sell_src,
            "sell_source_label": SELL_LABEL.get(sell_src, sell_src),
            "contract_sum": ca["total"], "contract_net": ca["net"],
            "contract_vat": ca["vat"],
            "amis_contract_net": ca["net"], "amis_contract_total": ca["total"]}


# ================= Excel =================
def export_xlsx(conn, db, cid, path):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill
    res = calc(conn, db, cid)
    nm = res["norms"]
    wb = openpyxl.Workbook()
    bold = Font(bold=True)
    ws = wb.active
    ws.title = "Входящие данные"
    ws.append(["Курс", res["rate"], "дата", res["contract"].get("rate_date") or ""])
    ws.append(["Чье", "Необходимое оборудование", "кол-во, ед.", "цена без НДС ₽",
               "сумма без НДС ₽", "цена без НДС €", "сумма без НДС €", "итого ₽"])
    for c in ws[2]:
        c.font = bold
    for owner, name, q, pr, pe, v in res["sell_rows"]:
        ws.append([owner, name, q, pr, q * pr, pe, q * pe, round(v, 2)])
    ws.append(["", "Итого, без НДС:", "", "", "", "", "", round(res["sell"], 2)])
    ws.append(["", "НДС %g%%:" % (res["vat"] * 100), "", "", "", "", "",
               round(res["sell_vat"], 2)])
    for col, w in (("A", 14), ("B", 52), ("C", 12), ("D", 18), ("E", 18), ("F", 16), ("G", 16), ("H", 18)):
        ws.column_dimensions[col].width = w

    cs = wb.create_sheet("Расчет")
    cs.append(["№", "Наименование", "кол-во", "Чья с/с", "Себестоимость без НДС",
               "Себестоимость с НДС", "Продажа без НДС", "Продажа с НДС",
               "Маржа без НДС", "Маржа с НДС"])
    for c in cs[1]:
        c.font = bold
    k = 1 + res["vat"]
    for i, a in enumerate(res.get("alloc") or [], 1):
        cs.append([i, a["name"], a["qty"], a["owner"],
                   round(a["cost"], 2), round(a["cost"] * k, 2),
                   round(a["sale"], 2), round(a["sale"] * k, 2),
                   round(a["margin"], 2), round(a["margin"] * k, 2)])
    cs.append(["", "Расходы на продажу %g%% от маржи" % (res["sales_pct"] * 100), 1, "Вектор",
               round(res["sales_cost"], 2), round(res["sales_cost"] * k, 2), "", "",
               round(-res["sales_cost"], 2), round(-res["sales_cost"] * k, 2)])
    cs.append(["", "Доставка", 1, "Вектор", round(res["delivery"], 2),
               round(res["delivery"] * k, 2), "", "", round(-res["delivery"], 2),
               round(-res["delivery"] * k, 2)])
    cs.append(["", "ИТОГО", "", "", round(res["cost"], 2), round(res["cost"] * k, 2),
               round(res["sell"], 2), round(res["sell_vat"], 2),
               round(res["margin"], 2), round(res["margin_vat"], 2)])
    for c in cs[cs.max_row]:
        c.font = bold
    cs.append([])
    cs.append(["", "Себестоимость АМИС (листы)", round(res["amis_sheets"], 2)])
    cs.append(["", "Заказы ВЕКТОР × коэф", round(res["proj"]["vector_orders"], 2)])
    cs.append(["", "Закупки РФ ВЕКТОР", round(res["proj"]["vector_specs"], 2)])
    cs.append(["", "Закупки РФ АМИС", round(res["proj"]["amis_specs"], 2)])
    cs.append(["", "Сумма договора АМИС без НДС", round(res["contract_net"], 2)])
    cs.append(["", "Сумма договора АМИС с НДС", round(res["contract_sum"], 2)])
    cs.append(["", "Маржа АМИС", round(res["amis_margin"], 2)])
    cs.append(["", "Маржа Вектор", round(res["vector_margin"], 2)])
    cs.append(["", "Итераций расчёта", res["it"]["iters"],
               "точная маржа", round(res["it"]["exact_margin"], 2)])
    for col, w in (("A", 6), ("B", 52), ("C", 10), ("D", 12), ("E", 20), ("F", 20),
                   ("G", 20), ("H", 20), ("I", 20), ("J", 20)):
        cs.column_dimensions[col].width = w

    for sh in sheets(conn, cid):
        if sh["kind"] != "cost":
            continue
        d = sheet_data(sh)
        t = sheet_total(d, nm)
        s = wb.create_sheet(sh["name"][:31])
        s.append(["Включать в расчёт", "да" if sh["enabled"] else "нет"])
        s.append(["Наименование", "Кол-во", "Цена в руб (без НДС)", "Сумма"])
        for c in s[2]:
            c.font = bold
        for n_, q, pr, v in t["rows"]:
            s.append([n_, q, pr, round(v, 2)])
        if t["staff"]:
            s.append(["Расходы на персонал", 1, round(t["staff"], 2), round(t["staff"], 2)])
        if t["trip"]:
            s.append(["Командировки", 1, round(t["trip"], 2), round(t["trip"], 2)])
        s.append(["Непредвиденные расходы %g%%" % t["pct"], 1, round(t["unforeseen"], 2),
                  round(t["unforeseen"], 2)])
        s.append(["Итого:", "", round(t["total"], 2), ""])
        for c in s[s.max_row]:
            c.font = bold
        s.append([])
        s.append(["Персонал", "Кол-во", "Дней", "ЗП/день", "Сумма"])
        for r in t["staff_rows"]:
            s.append(list(r))
        s.append(["Командировки", "Дней", "Человек", "Ставка", "Сумма"])
        for r in t["trip_rows"]:
            s.append(list(r))
        for col, w in (("A", 56), ("B", 12), ("C", 20), ("D", 18), ("E", 18)):
            s.column_dimensions[col].width = w

    ns = wb.create_sheet("Нормы")
    ns.append(["Параметр", "Значение"])
    for c in ns[1]:
        c.font = bold
    for kk in ("city", "per_diem", "hotel", "flight", "taxi", "work_days_year",
               "unforeseen_pct", "sales_pct", "vat", "norm_day_price", "amis_share",
               "delivery", "orders_coef"):
        ns.append([kk, nm.get(kk)])
    ns.append([])
    ns.append(["Категория", "ЗП в месяц", "ЗП в сутки с налогами"])
    for role, v in (nm.get("salary_month") or {}).items():
        ns.append([role, v, round(day_rate(role, nm), 2)])
    ns.column_dimensions["A"].width = 34
    ns.column_dimensions["B"].width = 20
    ns.column_dimensions["C"].width = 24
    wb.save(path)
    return path


def _rows_of(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


def import_xlsx(conn, db, path, project):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    cid = new_contract(conn, project)
    nm = norms(conn, cid)
    conn.execute("DELETE FROM amis_contract_sheets WHERE contract_id=?", (cid,))
    conn.commit()
    names = wb.sheetnames
    inp = next((n for n in names if "входн" in n.lower()), None)
    rows = []
    if inp:
        data = _rows_of(wb[inp])
        for r in data:
            cells = [("" if c is None else c) for c in r]
            if len(cells) < 5:
                continue
            own = str(cells[0] or "").strip()
            name = str(cells[1] or "").strip()
            if not name or own.lower().startswith("курс") or "итого" in name.lower() or "ндс" in name.lower():
                if own.lower().startswith("курс"):
                    nm["rate_hint"] = num(cells[1])
                continue
            q = num(cells[2], 1)
            pr = num(cells[3])
            pe = num(cells[7]) if len(cells) > 7 else 0.0
            if pr or pe:
                rows.append({"owner": own or "Вектор", "name": name, "qty": q,
                             "price_rub": pr, "price_eur": pe})
    add_sheet(conn, cid, "Входящие данные", "input", {"rows": rows})
    add_sheet(conn, cid, "Расчет", "calc", {})
    calc_ws = next((n for n in names if n.lower().startswith("расчет")), None)
    if calc_ws:
        for r in _rows_of(wb[calc_ws]):
            j = " ".join(str(c or "") for c in r).lower()
            m = re.search(r"расходы на продажу\s*(\d+[.,]?\d*)\s*%", j)
            if m:
                nm["sales_pct"] = num(m.group(1))
            if "доставка" in j:
                for c in reversed(r):
                    if num(c) > 0:
                        nm["delivery"] = num(c)
                        break
            m2 = re.search(r"ндс\s*(\d+[.,]?\d*)\s*%", j)
            if m2:
                nm["vat"] = num(m2.group(1))
    SKIP = ("расходы на персонал", "непредвиденные", "итого", "наценка", "командировк",
            "кол-во", "зп", "тип сотрудника", "-зп", "категор")
    for n in names:
        low = n.lower()
        if low.startswith(("входящие", "расчет", "нормы")) or "http" in low:
            continue
        data = _rows_of(wb[n])
        srows, staff, trip = [], [], {}
        roles_idx = None
        for i, r in enumerate(data):
            cells = [("" if c is None else c) for c in r]
            j = " ".join(str(c) for c in cells).lower()
            if roles_idx is None and sum(1 for c in cells if str(c).strip() in ROLES) >= 2:
                roles_idx = i
                continue
            if roles_idx is not None and i == roles_idx + 1:
                counts = [num(c) for c in cells]
                continue
            if roles_idx is not None and i == roles_idx + 2:
                for k, role in enumerate([str(c).strip() for c in data[roles_idx]]):
                    if role in ROLES and k < len(counts) and counts[k] > 0:
                        dd = num(cells[k]) if k < len(cells) else 0
                        if dd > 0:
                            staff.append({"role": role, "count": counts[k], "days": dd})
                roles_idx = -1
                continue
            if j.startswith("кол-во дней"):
                trip["days"] = num(cells[1])
            elif j.startswith("кол-во человек"):
                trip["people"] = num(cells[1])
            elif "командировочные" in j and num(cells[1]):
                trip["per_diem"] = num(cells[1])
            elif "гостиница" in j and num(cells[1]):
                trip["hotel"] = num(cells[1])
            elif "такси" in j and num(cells[1]):
                trip["taxi"] = num(cells[1])
            if not cells or not str(cells[0]).strip():
                continue
            name = str(cells[0]).strip()
            if any(t in name.lower() for t in SKIP):
                continue
            price = num(cells[2]) if len(cells) > 2 else 0
            if price <= 0:
                continue
            srows.append({"name": name, "qty": num(cells[1], 1) or 1, "price": price})
        add_sheet(conn, cid, n, "cost", {"rows": srows, "staff": staff, "trip": trip})
    ns = next((n for n in names if n.lower().startswith("нормы")), None)
    if ns:
        for r in _rows_of(wb[ns]):
            cells = [("" if c is None else c) for c in r]
            key = str(cells[0] or "").strip()
            if key in ROLES and len(cells) > 1 and num(cells[1]):
                nm.setdefault("salary_month", {})[key] = num(cells[1])
            elif "командировочные" in key.lower():
                nm["per_diem"] = num(cells[1]) or nm["per_diem"]
            elif "гостиница" in key.lower():
                nm["hotel"] = num(cells[1]) or nm["hotel"]
            elif "такси" in key.lower():
                nm["taxi"] = num(cells[1]) or nm["taxi"]
            elif "непредвиденные" in key.lower():
                for c in cells[1:]:
                    if num(c):
                        nm["unforeseen_pct"] = num(c) * (100 if num(c) < 1 else 1)
                        break
            elif "рабочих дней" in key.lower():
                for c in cells[1:]:
                    if num(c) > 100:
                        nm["work_days_year"] = num(c)
                        break
    add_sheet(conn, cid, "Нормы", "norms", {})
    save_norms(conn, cid, nm)
    return cid


def doc_params(conn, cid):
    """Параметры договора: значения по умолчанию + сохранённые."""
    try:
        from dialogs.amis_contract_doc import DEFAULT_DOC
    except ImportError:
        from amis_contract_doc import DEFAULT_DOC
    d = dict(DEFAULT_DOC)
    r = conn.execute("SELECT doc_num, doc_date, doc_params FROM amis_contracts WHERE id=?",
                     (cid,)).fetchone()
    if r:
        d["num"] = r[0] or ""
        d["date"] = r[1] or ""
        try:
            d.update(json.loads(r[2] or "{}"))
        except Exception:
            pass
    try:
        proj = doc_project(cid, conn)
        ent, addr = project_entity(conn, proj)
        if ent and not str(d.get("object") or "").strip():
            d["object"] = ent
        if addr and not str(d.get("address") or "").strip():
            d["address"] = addr
    except Exception:
        pass
    try:
        from dialogs.amis_contract_doc import apply_signer as _as
        d = _as(d)
    except Exception:
        pass
    return d


def save_doc(conn, cid, num, date, path, params=None):
    conn.execute("UPDATE amis_contracts SET doc_num=?, doc_date=?, doc_path=?, doc_params=?, "
                 "updated_at=? WHERE id=?",
                 (num, date, path, json.dumps(params or {}, ensure_ascii=False),
                  datetime.now().strftime("%d.%m.%Y %H:%M:%S"), cid))
    conn.commit()


def ensure_doc_sheet(conn, cid):
    r = conn.execute("SELECT id FROM amis_contract_sheets WHERE contract_id=? AND kind='doc'",
                     (cid,)).fetchone()
    if not r:
        add_sheet(conn, cid, "Договор", "doc", {})


SELL_SOURCES = [("contract", "Договор (Финансы)"),
                ("payments", "Платежи — все"),
                ("paid", "Оплачено клиентом"),
                ("spec", "Спецификация (план продажи)"),
                ("input", "Лист «Входящие данные»")]
SELL_LABEL = dict(SELL_SOURCES)


def finance_sums(conn, db, project, rate_date="", vat=0.0, with_vat=True):
    """Суммы продажи из «Финансов», приведённые к БЕЗ НДС.

    Договор и платежи в «Финансах» хранятся с НДС — делим на (1 + НДС).
    Спецификация (план продажи) уже без НДС — не трогаем.
    """
    out = {"contract": 0.0, "payments": 0.0, "paid": 0.0, "spec": 0.0}
    rows = {k: [] for k in out}
    try:
        pid = db.get_project_id(project)
    except Exception:
        pid = None
    if not pid:
        return out, rows

    _k = (1.0 + num(vat)) if with_vat else 1.0
    if _k <= 0:
        _k = 1.0

    def rub(v, cur, gross=False):
        try:
            x = float(v or 0) * db.get_rate(cur, rate_date)
        except Exception:
            x = float(v or 0)
        return x / _k if gross else x

    def cols(t):
        try:
            return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)}
        except Exception:
            return set()

    pc = cols("projects")
    if "contract_amount" in pc:
        r = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        d = dict(r) if r else {}
        amt = num(d.get("contract_amount"))
        cur = d.get("contract_currency") or "RUB"
        if amt > 0:
            v = rub(amt, cur, gross=True)
            out["contract"] = v
            rows["contract"].append(("Договор", "Сумма договора (Финансы)", 1, v, 0.0, v))

    payc = cols("payments")
    if "amount" in payc:
        for p in conn.execute("SELECT * FROM payments WHERE project_id=? ORDER BY number", (pid,)):
            d = dict(p)
            a = num(d.get("amount"))
            if a <= 0:
                continue
            v = rub(a, d.get("currency"), gross=True)
            out["payments"] += v
            rows["payments"].append(("Финансы", "Платёж №%s от %s" % (
                d.get("number"), pdate(d.get("date"))), 1, v, 0.0, v))
            if d.get("paid"):
                out["paid"] += v
                rows["paid"].append(("Финансы", "Оплачен №%s от %s" % (
                    d.get("number"), pdate(d.get("date"))), 1, v, 0.0, v))

    sc = cols("specifications")
    if "price" in sc:
        for sp in conn.execute("SELECT * FROM specifications WHERE project_id=? ORDER BY number", (pid,)):
            d = dict(sp)
            q = num(d.get("quantity"), 1) or 1
            base = q * num(d.get("price"))
            if base <= 0:
                continue
            v = rub(base, d.get("currency"))
            out["spec"] += v
            rows["spec"].append(("Спецификация", d.get("name") or ("№%s" % d.get("number")),
                                 q, v, 0.0, v))
    return out, rows


def money_eur(v):
    """Сумма в евро."""
    return "{:,.2f}".format(num(v)).replace(",", " ").replace(".", ",") + " €"


COST_SEED = ["Конструкторские работы", "Металл(с резкой и гибкой)", "Покраска/покрытие",
             "Расходы на персонал", "Закупки", "Система крепежа гофры", "Барьеры+Замок",
             "Расходники", "Фрезы", "Забор", "Расходные материалы", "Обучение",
             "Написание 1 программы", "Кронштейны", "Интеграция"]


def _cost_ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS amis_cost_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        pos INTEGER DEFAULT 0)""")
    if not conn.execute("SELECT id FROM amis_cost_items LIMIT 1").fetchone():
        for i, n in enumerate(COST_SEED):
            conn.execute("INSERT OR IGNORE INTO amis_cost_items (name, pos) VALUES (?,?)", (n, i))
    conn.commit()


def cost_names(conn):
    _cost_ensure(conn)
    return [r[0] for r in conn.execute("SELECT name FROM amis_cost_items ORDER BY pos, name")]


def cost_add(conn, name):
    _cost_ensure(conn)
    name = (name or "").strip()
    if not name:
        return False
    pos = conn.execute("SELECT IFNULL(MAX(pos),-1)+1 p FROM amis_cost_items").fetchone()[0]
    conn.execute("INSERT OR IGNORE INTO amis_cost_items (name, pos) VALUES (?,?)", (name, pos))
    conn.commit()
    return True


def cost_rename(conn, old, new):
    new = (new or "").strip()
    if not new:
        return False
    conn.execute("UPDATE amis_cost_items SET name=? WHERE name=?", (new, old))
    conn.commit()
    return True


def cost_delete(conn, name):
    conn.execute("DELETE FROM amis_cost_items WHERE name=?", (name,))
    conn.commit()
    return True


ROLE_ALIAS = {"сварщик": "сваршик", "сваршик": "сваршик",
              "инженер технолог": "инженер-технолог",
              "инженер-технолог": "инженер-технолог",
              "инженер технолог ": "инженер-технолог"}


def role_key(name):
    t = re.sub(r"\s+", " ", str(name or "").strip().lower().replace("ё", "е"))
    return ROLE_ALIAS.get(t, t)


def _lookup(d, role):
    key = role_key(role)
    for k, v in (d or {}).items():
        if role_key(k) == key:
            return num(v)
    return 0.0


def ensure_roles(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS amis_roles (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
        day_rate REAL DEFAULT 0, month_salary REAL DEFAULT 0, pos INTEGER DEFAULT 0)""")
    if not conn.execute("SELECT id FROM amis_roles LIMIT 1").fetchone():
        for i, r in enumerate(ROLES):
            dr = _lookup(DEF_NORMS.get("day_rates"), r)
            ms = _lookup(DEF_NORMS.get("salary_month"), r)
            conn.execute("INSERT OR IGNORE INTO amis_roles (name, day_rate, month_salary, pos) "
                         "VALUES (?,?,?,?)", (r, dr, ms, i))
    conn.commit()


def roles_list(conn):
    ensure_roles(conn)
    return [r[0] for r in conn.execute("SELECT name FROM amis_roles ORDER BY pos, name")]


def role_rate(conn, name):
    ensure_roles(conn)
    r = conn.execute("SELECT day_rate, month_salary FROM amis_roles WHERE name=?",
                     (name,)).fetchone()
    if r:
        if num(r[0]) > 0:
            return num(r[0])
        if num(r[1]) > 0:
            return num(r[1]) * 12.0 / 247.0
    return _lookup(DEF_NORMS.get("day_rates"), name) or num(DEF_NORMS.get("norm_day_price"), 6581)


def role_add(conn, name, rate=0, month=0):
    ensure_roles(conn)
    name = (name or "").strip()
    if not name:
        return False
    pos = conn.execute("SELECT IFNULL(MAX(pos),-1)+1 p FROM amis_roles").fetchone()[0]
    if num(rate) <= 0:
        rate = _lookup(DEF_NORMS.get("day_rates"), name)
    if num(month) <= 0:
        month = _lookup(DEF_NORMS.get("salary_month"), name)
    conn.execute("INSERT OR IGNORE INTO amis_roles (name, day_rate, month_salary, pos) "
                 "VALUES (?,?,?,?)", (name, num(rate), num(month), pos))
    conn.commit()
    return True


def role_update(conn, name, rate=None, month=None):
    if rate is not None:
        conn.execute("UPDATE amis_roles SET day_rate=? WHERE name=?", (num(rate), name))
    if month is not None:
        conn.execute("UPDATE amis_roles SET month_salary=? WHERE name=?", (num(month), name))
    conn.commit()
    return True


def role_rename(conn, old, new):
    new = (new or "").strip()
    if not new:
        return False
    conn.execute("UPDATE amis_roles SET name=? WHERE name=?", (new, old))
    conn.commit()
    return True


def role_delete(conn, name):
    conn.execute("DELETE FROM amis_roles WHERE name=?", (name,))
    conn.commit()
    return True


def norms_roles(conn, nm):
    """Дополняет нормы ставками из справочника категорий."""
    d = dict(nm)
    dr = dict(d.get("day_rates") or {})
    ms = dict(d.get("salary_month") or {})
    try:
        ensure_roles(conn)
        for r in conn.execute("SELECT name, day_rate, month_salary FROM amis_roles"):
            if num(r[1]) > 0:
                dr.setdefault(r[0], num(r[1]))
                dr[r[0]] = num(r[1])
            if num(r[2]) > 0:
                ms.setdefault(r[0], num(r[2]))
    except Exception:
        pass
    d["day_rates"], d["salary_month"] = dr, ms
    return d


def contract_amount(amis_cost, margin, share, vat):
    """Сумма договора с АМИС = расходы АМИС + доля маржи АМИС × маржа."""
    net = num(amis_cost) + num(share) * num(margin)
    return {"net": net, "vat": net * num(vat), "total": net * (1.0 + num(vat))}


def project_entity(conn, project):
    """Юридическое лицо и адрес проекта."""
    try:
        r = conn.execute("SELECT legal_entity, delivery_address FROM projects WHERE name=?",
                         (project,)).fetchone()
        return ((r[0] or "") if r else "", (r[1] or "") if r else "")
    except Exception:
        try:
            r = conn.execute("SELECT delivery_address FROM projects WHERE name=?",
                             (project,)).fetchone()
            return ("", (r[0] or "") if r else "")
        except Exception:
            return ("", "")


def doc_project(cid, conn):
    r = conn.execute("SELECT project_name FROM amis_contracts WHERE id=?", (cid,)).fetchone()
    return (r[0] if r else "") or ""


def trip_rates(data, nm):
    """Общие ставки командировки на листе."""
    t = data.get("trip") or {}
    return {"per_diem": num(t.get("per_diem"), num(nm.get("per_diem"))),
            "hotel": num(t.get("hotel"), num(nm.get("hotel"))),
            "taxi": num(t.get("taxi"), num(nm.get("taxi"))),
            "flight": num(t.get("flight"), num(nm.get("flight")))}


def trip_groups(data, nm):
    """Список групп: роль, дней, человек, ставка. Старый формат — одна группа."""
    gs = data.get("trip_groups")
    t = data.get("trip") or {}
    if not gs:
        if num(t.get("days")) > 0 or num(t.get("people")) > 0:
            gs = [{"role": t.get("role") or "Слесарь", "days": num(t.get("days")),
                   "people": num(t.get("people")), "rate": num(t.get("rate"))}]
        else:
            gs = []
    out = []
    for g in gs:
        role = g.get("role") or "Слесарь"
        out.append({"role": role, "days": num(g.get("days")),
                    "people": num(g.get("people")),
                    "rate": num(g.get("rate")) or day_rate(role, nm)})
    return out


def trip_calc(data, nm):
    """Расходы и ЗП по всем группам командировки."""
    gs = trip_groups(data, nm)
    r = trip_rates(data, nm)
    travel = salary = 0.0
    detail = []
    for g in gs:
        d, p, rate = g["days"], g["people"], g["rate"]
        if d <= 0 or p <= 0:
            continue
        tr = d * p * (r["per_diem"] + r["hotel"]) + p * (r["taxi"] + r["flight"])
        sal = d * p * rate
        travel += tr
        salary += sal
        detail.append((g["role"], d, p, rate, tr, sal, tr + sal))
    return {"travel": travel, "salary": salary, "total": travel + salary,
            "groups": gs, "rates": r, "detail": detail}
