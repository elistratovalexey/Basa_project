# -*- coding: utf-8 -*-
"""Договор ВЕКТОР-АМИС: сборка .docx по шаблону и текстовый просмотр."""
import calendar
import os
import zipfile
from datetime import datetime

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
          "июля", "августа", "сентября", "октября", "ноября", "декабря"]

DEFAULT_DOC = {
    "num": "", "date": "", "city": "Москва",
    "customer": "Общество с ограниченной ответственностью «ВЕКТОР ГРУПП» (ООО «ВЕКТОР ГРУПП»)",
    "customer_role": "Заказчик",
    "signer_name": "Кудрявицкий Алексей Евгеньевич",
    "signer_post": "Руководитель отдела автоматизации",
    "signer_name_gen": "", "signer_post_gen": "",
    "poa_num": "б/н", "poa_date": "01.09.2025",
    "customer_sign": "Руководителя отдела автоматизации Кудрявицкого Алексея Евгеньевича",
    "customer_basis": "Доверенности б/н от 01.09.2025 г.",
    "contractor": "Общество с ограниченной ответственностью «Производственная Компания "
                  "«Автоматизация Металлообработка Инжиниринг Сварка» (ООО «ПК «АМИС»)",
    "contractor_role": "Подрядчик",
    "contractor_sign": "Ипанова Андрея Владимировича",
    "contractor_basis": "устава",
    "rsk": "KUKA KR 70 R2100-2 F",
    "object": "ООО «ЦЕНТРОТЕХ»",
    "address": "Свердловская область, ЗАТО г. Новоуральск, ул. Дзержинского, д. 2 "
               "(1-я промплощадка АО «УЭХК», зд. 1а)",
    "spec_amis_only": 1,
    "trainees": 4, "train_days": 5, "test_items": 10, "warranty": 12,
    "air": 6, "power": 30,
    "pay_count": 4, "pay_offset": 2, "pay_dates": [],
    "deadline": "", "spec": [],
    "req_customer": "ООО «ВЕКТОР ГРУПП»\nИНН 7715777990, КПП 771701001\nОГРН 1097746620300, "
                    "ОКПО 63673941\nАдрес: 129085, г. Москва, ул. Годовикова, д. 9, стр. 13.15, "
                    "этаж 1, пом. 1.2\nДля корреспонденции: 127576, а/я 94\n"
                    "р/с 40702810000190000880\nБанк ВТБ (ПАО) — филиал «Центральный» г. Москва\n"
                    "к/с 30101810145250000411, БИК 044525411",
    "req_contractor": "ООО «ПК «АМИС»\nИНН/КПП 9717068672/771701001\nОГРН 1187746546239, "
                      "ОКПО 28774565\nАдрес: 129085, г. Москва, ул. Годовикова, д. 9, стр. 13, "
                      "подъезд 13.10, этаж 2, пом. 2.11\nр/с 40702810119800000621\n"
                      "Банк ВТБ (ПАО) — филиал «Центральный» г. Москва\n"
                      "к/с 30101810145250000411, БИК 044525411",
    "sign_customer": "А. Е. Кудрявицкий", "sign_contractor": "А. В. Ипанов",
}

_ONES = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять",
         "десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
         "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят",
         "семьдесят", "восемьдесят", "девяносто"]
_HUND = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот",
         "семьсот", "восемьсот", "девятьсот"]


def _triad(n, female=False):
    out = []
    if n // 100:
        out.append(_HUND[n // 100])
    r = n % 100
    if r < 20:
        if r:
            out.append("одна" if female and r == 1 else "две" if female and r == 2 else _ONES[r])
    else:
        out.append(_TENS[r // 10])
        u = r % 10
        if u:
            out.append("одна" if female and u == 1 else "две" if female and u == 2 else _ONES[u])
    return out


def _plural(n, f):
    n = abs(n) % 100
    if 11 <= n <= 19:
        return f[2]
    d = n % 10
    return f[0] if d == 1 else f[1] if 2 <= d <= 4 else f[2]


def rub_words(v):
    """Рубли прописью. Отрицательные — со знаком, разложение по модулю."""
    try:
        f = float(v or 0)
    except (TypeError, ValueError):
        f = 0.0
    if f != f or f in (float("inf"), float("-inf")):
        f = 0.0
    neg = f < 0
    total = int(round(abs(f) * 100))
    rub, kop = total // 100, total % 100
    if rub == 0:
        return ("Минус ноль" if neg else "Ноль"), 0, kop
    groups, n = [], rub
    while n > 0:
        groups.append(n % 1000)
        n //= 1000
    words = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        words += _triad(g, female=(i == 1))
        if i == 1:
            words.append(_plural(g, ("тысяча", "тысячи", "тысяч")))
        elif i == 2:
            words.append(_plural(g, ("миллион", "миллиона", "миллионов")))
        elif i == 3:
            words.append(_plural(g, ("миллиард", "миллиарда", "миллиардов")))
        elif i == 4:
            words.append(_plural(g, ("триллион", "триллиона", "триллионов")))
    txt = " ".join(words) or "ноль"
    txt = ("Минус " + txt) if neg else (txt[0].upper() + txt[1:])
    return txt, (-rub if neg else rub), kop


def money(v):
    return "{:,.2f}".format(float(v or 0)).replace(",", " ").replace(".", ",") + " ₽"


def plain(v):
    return "{:,.2f}".format(float(v or 0)).replace(",", " ").replace(".", ",")


def sum_words(v):
    w, r, k = rub_words(v)
    return "%s (%s) руб. %02d копеек" % ("{:,}".format(int(r)).replace(",", " "), w, k)


def _safe_vat(vat):
    """Ставка НДС как коэффициент, защищённая от деления на ноль."""
    try:
        v = float(vat or 0)
    except (TypeError, ValueError):
        v = 0.0
    if v != v or v <= -0.999:
        v = 0.0
    return v


def _pdate(s):
    for f in ("%d.%m.%Y", "%d.%m.%y", "%d-%m-%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(s).strip(), f)
        except (ValueError, TypeError):
            pass
    return datetime.now()


def pay_schedule(total, pr):
    n = int(pr.get("pay_count") or 4)
    dates = [d for d in (pr.get("pay_dates") or []) if str(d).strip()]
    if len(dates) < n:
        d = _pdate(pr.get("date"))
        y, m = d.year, d.month + int(pr.get("pay_offset") or 2)
        dates = []
        for i in range(n):
            yy, mm = y + (m - 1 + i) // 12, (m - 1 + i) % 12 + 1
            dates.append("%02d.%02d.%04d" % (calendar.monthrange(yy, mm)[1], mm, yy))
    n = max(1, len(dates))
    if not dates:
        dates = [_pdate(pr.get("date")).strftime("%d.%m.%Y")]
    total_k = int(round(float(total or 0) * 100))
    each = total_k // n
    out = []
    for i, dt in enumerate(dates):
        v = each if i < n - 1 else total_k - each * (n - 1)
        out.append((i + 1, v / 100.0, dt))
    return out


def _f(v, d=0.0):
    try:
        return float(str(v).replace(" ", "").replace("\u00a0", "").replace(",", "."))
    except (TypeError, ValueError):
        return d


def _is_amis(owner):
    t = str(owner or "").lower()
    return "амис" in t or "amis" in t


def spec_rows(res, pr):
    """Спецификация Приложения № 1: только позиции АМИС, итог = сумма договора."""
    rows = pr.get("spec") or []
    if rows:
        return [(r.get("name", ""), _f(r.get("qty"), 1) or 1, _f(r.get("sum")),
                 r.get("deadline") or pr.get("deadline") or "") for r in rows]
    total = _f(pr.get("sum")) or _f(res.get("contract_sum"))
    dl = pr.get("deadline") or ""
    src = res.get("alloc") or []
    if src:
        items = [(a.get("owner"), a.get("name"), _f(a.get("qty"), 1) or 1, _f(a.get("sale")))
                 for a in src]
    else:
        items = [(o, n, _f(q, 1) or 1, _f(v))
                 for (o, n, q, prb, pe, v) in (res.get("sell_rows") or [])]
    if _f(pr.get("spec_amis_only"), 1) > 0:
        amis = [it for it in items if _is_amis(it[0])]
        if amis:
            items = amis
    base = sum(it[3] for it in items)
    if not items or base <= 0:
        return [("Работы: монтаж, пусконаладка, инструктаж эксплуатирующего и "
                 "обслуживающего персонала, ввод Оборудования в эксплуатацию", 1.0, total, dl)]
    k = total / base
    vals = [round(it[3] * k, 2) for it in items]
    diff = round(total - sum(vals), 2)
    if vals and abs(diff) >= 0.01:
        vals[-1] = round(vals[-1] + diff, 2)
    out = []
    for i, (own, name, q, v) in enumerate(items):
        out.append((str(name or "").replace("\n", " ").strip(), q, vals[i], dl))
    return out


def blocks(res, pr):
    """Единое описание документа: из него собирается и .docx, и текстовый просмотр."""
    total = float(pr.get("sum") or res.get("contract_sum") or 0)
    vat_pct = res["vat"] * 100
    _v = _safe_vat(res.get("vat"))
    vat_sum = total - total / (1 + _v) if _v else 0.0
    d = _pdate(pr.get("date"))
    datestr = "«%02d» %s %d г." % (d.day, MONTHS[d.month - 1], d.year)
    num = pr.get("num") or "б/н"
    B = [("h1", "ДОГОВОР № %s" % num),
         ("table", [[pr.get("city", "Москва"), datestr]], [4200, 5300]),
         ("p", "%s, именуемое в дальнейшем «%s», в лице %s, действующего на основании %s, "
               "с одной стороны, и %s, именуемое в дальнейшем «%s», в лице %s, действующего "
               "на основании %s, с другой стороны, именуемые в дальнейшем «Стороны», "
               "заключили настоящий Договор о нижеследующем:" % (
                   pr["customer"], pr["customer_role"], pr["customer_sign"], pr["customer_basis"],
                   pr["contractor"], pr["contractor_role"], pr["contractor_sign"], pr["contractor_basis"])),
         ("h2", "1. ПРЕДМЕТ ДОГОВОРА"),
         ("p", "1.1. В рамках настоящего Договора Подрядчик обязуется:"),
         ("p", "— изготовить и передать Заказчику специализированное оборудование, полный перечень "
               "которого указан в Приложении № 1 к настоящему Договору (далее — «Продукция»);"),
         ("p", "— выполнить комплекс работ по интеграции, монтажу и пуско-наладке для "
               "роботизированного комплекса %s, перечень и стоимость которых указаны в "
               "Приложении № 1 к Договору (далее — «Работы»)." % pr["rsk"]),
         ("p", "1.2. Заказчик обязуется принять Продукцию, Работы и Инструктаж и оплатить их "
               "в порядке и сроки, предусмотренные настоящим Договором."),
         ("p", "1.3. Сроки выполнения Работ согласованы Сторонами и указаны в Приложении № 1 "
               "к настоящему Договору."),
         ("h2", "2. СТОИМОСТЬ ДОГОВОРА И ПОРЯДОК ОПЛАТЫ"),
         ("p", "2.1. Общая сумма настоящего Договора составляет %s, в том числе НДС %g%% "
               "в размере %s." % (sum_words(total), vat_pct, sum_words(vat_sum))),
         ("p", "2.2. Оплата стоимости Договора производится Заказчиком в соответствии "
               "со следующим Графиком платежей:")]
    sch = [["№ платежа", "Сумма платежа руб., в т.ч. НДС %g%%" % vat_pct, "Сроки оплаты"]]
    for i, v, dt in pay_schedule(total, pr):
        sch.append([str(i) + ".", money(v), "до %s года" % dt])
    sch.append(["ИТОГО:", money(total), ""])
    sch.append(["в т.ч. НДС %g%%" % vat_pct, money(vat_sum), ""])
    B.append(("table", sch, [1400, 4600, 3500], True))
    B += [("p", "2.2.1. Оплата производится в рублях Российской Федерации путём перечисления "
                "денежных средств на расчётный счёт Подрядчика. Датой оплаты считается дата "
                "поступления денежных средств на расчётный счёт Подрядчика."),
          ("h2", "3. ОБЯЗАТЕЛЬСТВА СТОРОН"),
          ("p", "3.1. Подрядчик обязан:"),
          ("p", "3.1.1. Своевременно предупредить Заказчика о возникновении необходимости в "
                "выполнении дополнительных работ и в связи с этим в существенном повышении цены "
                "Договора. Если Заказчик не согласен на превышение цены Договора, он вправе "
                "отказаться от Договора. Подрядчик, своевременно не предупредивший Заказчика, "
                "обязан выполнить Договор по цене, согласованной в Приложении № 1."),
          ("p", "3.1.2. В порядке и сроки, предусмотренные настоящим Договором, выполнить Работы."),
          ("p", "3.2. Заказчик обязан:"),
          ("p", "3.2.1. Принять Работы, выполненные Подрядчиком."),
          ("p", "3.2.2. Оказывать Подрядчику содействие в выполнении работы. При неисполнении "
                "этой обязанности Подрядчик вправе требовать возмещения убытков, включая "
                "дополнительные издержки, вызванные простоем, либо перенесения сроков, "
                "либо увеличения согласованной цены работы."),
          ("p", "3.2.3. Обеспечить доступ специалистов Подрядчика к РСК."),
          ("p", "3.3. Заказчик имеет право:"),
          ("p", "3.3.1. Отказаться от исполнения Договора и потребовать возмещения убытков, "
                "если Подрядчик не приступает своевременно к исполнению или выполняет работу "
                "настолько медленно, что окончание её к сроку становится явно невозможным."),
          ("p", "3.3.2. Назначить Подрядчику разумный срок для устранения недостатков, если "
                "во время выполнения работы станет очевидным, что она не будет выполнена "
                "надлежащим образом."),
          ("h2", "4. ПОРЯДОК ВЫПОЛНЕНИЯ И СДАЧИ-ПРИЁМКИ РАБОТ"),
          ("p", "4.1. Работы выполняются на территории %s по адресу: %s." % (pr["object"], pr["address"])),
          ("p", "4.2. Подрядчик приступает к выполнению Работ в сроки, согласованные Сторонами, "
                "на основании письменного подтверждения Заказчика о готовности принять "
                "специалистов Подрядчика по адресу, указанному в п. 4.1."),
          ("p", "4.3. Перед началом выполнения Работ Заказчик обязан передать Подрядчику "
                "комплектующие РСК в производство работ."),
          ("p", "4.4. Установка РСК осуществляется на подготовленную монтажную площадку и "
                "включает: сборку РСК на монтажной площадке; прокладку необходимых для "
                "подключения кабелей; крепление РСК на монтажной площадке."),
          ("p", "4.5. Пуско-наладка РСК включает наладку для безаварийной работы и тестирование "
                "и производится специалистами Подрядчика после завершения работ по установке."),
          ("p", "4.5.3. Для проведения пуско-наладки Заказчик обязан обеспечить подачу воздуха "
                "под давлением %g атм и подключение РСК к электросети %g кВт. При необходимости "
                "по запросу Подрядчика Заказчик предоставляет дополнительные заготовки изделий."
                % (float(pr["air"]), float(pr["power"]))),
          ("p", "4.6.1. Подрядчик обязуется провести инструктаж по эксплуатации РСК — %d человек "
                "в течение %d рабочих дней, входящих в срок ПНР."
                % (int(pr["trainees"]), int(pr["train_days"]))),
          ("p", "4.6.2. Лица, проходящие инструктаж, назначаются Заказчиком и на время "
                "проведения инструктажа освобождаются от должностных обязанностей."),
          ("p", "4.6.3. Инструктаж включает: ознакомление с составом, техническими "
                "возможностями и условиями эксплуатации; с техникой безопасности; с работой "
                "Оборудования; основы программирования."),
          ("p", "4.6.4. Инструктаж проводится непосредственно в ходе пуско-наладки РСК."),
          ("p", "4.7.1. По завершении Работ Стороны производят конечное тестирование "
                "Оборудования — зачистку изделия Заказчика с помощью Оборудования и оснастки "
                "для зачистки %d изделий." % int(pr["test_items"])),
          ("p", "4.7.2. По результатам проверки Стороны подписывают Акт сдачи-приёмки работ."),
          ("p", "4.7.3. Выявленные при тестировании неисправности отмечаются в Акте и "
                "устраняются Подрядчиком в согласованный Сторонами срок."),
          ("h2", "5. КАЧЕСТВО, ГАРАНТИИ И ОТВЕТСТВЕННОСТЬ СТОРОН"),
          ("p", "5.1. Подрядчик гарантирует выполнение Работ в сроки, установленные Договором."),
          ("p", "5.2. Гарантийный срок на Продукцию и Работы составляет %d месяцев."
                % int(pr["warranty"])),
          ("h2", "6. ФОРС-МАЖОРНЫЕ ОБСТОЯТЕЛЬСТВА"),
          ("p", "6.1. Стороны освобождаются от ответственности за полное или частичное "
                "неисполнение обязательств, если оно явилось следствием обстоятельств "
                "непреодолимой силы. Срок исполнения отодвигается соразмерно времени "
                "действия таких обстоятельств."),
          ("p", "6.2. Сторона, для которой создались такие обстоятельства, должна письменно "
                "известить другую сторону не позднее 5 дней после их наступления."),
          ("h2", "7. ПОРЯДОК РАЗРЕШЕНИЯ СПОРОВ"),
          ("p", "7.1. Все споры и разногласия, которые не удалось разрешить путём переговоров, "
                "подлежат передаче в Арбитражный суд по месту нахождения истца."),
          ("h2", "8. СРОКИ ДЕЙСТВИЯ ДОГОВОРА. ПРОЧИЕ УСЛОВИЯ"),
          ("p", "8.1. Договор вступает в силу с момента подписания и действует до полного "
                "исполнения Сторонами обязательств."),
          ("p", "8.2. Ни одна из сторон не может передавать свои права и обязанности третьим "
                "лицам без письменного согласия другой стороны."),
          ("p", "8.3. Изменения и дополнения действительны, если совершены в письменной форме "
                "и подписаны уполномоченными представителями обеих сторон."),
          ("p", "8.4. Договор составлен в 2 экземплярах, имеющих одинаковую юридическую силу."),
          ("p", "8.5. При изменении реквизитов сторона обязана оповестить другую сторону "
                "в течение трёх дней."),
          ("h2", "9. ЮРИДИЧЕСКИЕ АДРЕСА И РЕКВИЗИТЫ СТОРОН"),
          ("table", [["Заказчик:\n" + pr["req_customer"] + "\n"
                      + (pr.get("sign_post") or "") + "\n\n________________ " + pr["sign_customer"],
                      "Подрядчик:\n" + pr["req_contractor"] + "\n\n________________ " + pr["sign_contractor"]]],
           [4750, 4750]),
          ("pagebreak", ""),
          ("h1", "Приложение № 1"),
          ("p", "к Договору № %s от %s" % (num, datestr)),
          ("h2", "СПЕЦИФИКАЦИЯ ПРОДУКЦИИ И РАБОТ"),
          ("table", [[pr.get("city", "Москва"), datestr]], [4200, 5300]),
          ("p", "Заказчик: ООО «ВЕКТОР ГРУПП»    Подрядчик: ООО «ПК «АМИС»")]
    sp = [["Наименование", "Кол-во", "Цена руб. с НДС", "Стоимость руб. с НДС",
           "Срок изготовления / окончания работ"]]
    tot = 0.0
    for name, q, s, dl in spec_rows(res, pr):
        tot += s
        sp.append([name, ("%g" % q), money(s / q if q else s), money(s), dl])
    sp.append(["Итого:", "", "", money(tot), ""])
    sp.append(["в том числе НДС %g%%" % vat_pct, "", "",
               money(tot - tot / (1 + _v) if _v else 0), ""])
    B.append(("table", sp, [3600, 800, 1700, 1700, 1700], True))
    B += [("h2", "ПОДПИСИ СТОРОН"),
          ("table", [["ЗАКАЗЧИК: ООО «ВЕКТОР ГРУПП»\n"
                      + (pr.get("sign_post") or "Руководитель отдела автоматизации") + "\n\n"
                      "________________ " + pr["sign_customer"],
                      "ПОДРЯДЧИК: ООО «ПК «АМИС»\nГенеральный директор\n\n"
                      "________________ " + pr["sign_contractor"]]], [4750, 4750])]
    return _style_blocks(B)


def to_text(B):
    out = []
    for b in B:
        kind = b[0]
        if kind == "pagebreak":
            out.append("\n" + "─" * 70 + "\n")
        elif kind in ("h1", "h2"):
            out.append(("\n" if kind == "h1" else "") + b[1].upper() + "\n")
        elif kind in ("p", "pright"):
            out.append(b[1])
        elif kind == "table":
            for row in b[1]:
                out.append(" | ".join(str(c).replace("\n", " / ") for c in row))
            out.append("")
    return "\n".join(out)


WNS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _esc(s):
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(text, bold=False, size=21):
    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>'
    if bold:
        rpr += "<w:b/>"
    rpr += '<w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr>' % (size, size)
    out = ""
    for i, t in enumerate(str(text).split("\n")):
        if i:
            out += "<w:br/>"
        out += '<w:t xml:space="preserve">%s</w:t>' % _esc(t)
    return "<w:r>%s%s</w:r>" % (rpr, out)


def _para(text="", bold=False, size=21, align=None, before=0, after=60):
    ppr = "<w:pPr>"
    if align:
        ppr += '<w:jc w:val="%s"/>' % align
    ppr += '<w:spacing w:before="%d" w:after="%d" w:line="240" w:lineRule="auto"/></w:pPr>' % (before, after)
    return "<w:p>%s%s</w:p>" % (ppr, _run(text, bold, size) if text != "" else "")


def _tbl(rows, widths, header=False, border=True, aligns=None):
    """Таблица. border=False — без рамок; aligns — строка или список по столбцам."""
    grid = "".join('<w:gridCol w:w="%d"/>' % w for w in widths)
    kind = "single" if border else "nil"
    borders = "<w:tblBorders>" + "".join(
        '<w:%s w:val="%s"%s/>' % (
            k, kind, ' w:sz="6" w:space="0" w:color="808080"' if border else "")
        for k in ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>"
    pr = '<w:tblPr><w:tblW w:w="0" w:type="auto"/>%s<w:tblLayout w:type="fixed"/></w:tblPr>' % borders
    trs = ""
    for ri, row in enumerate(rows):
        tcs = ""
        for ci, v in enumerate(row):
            w = widths[ci] if ci < len(widths) else widths[-1]
            hd = header and ri == 0
            tcpr = '<w:tcPr><w:tcW w:w="%d" w:type="dxa"/>' % w
            if hd:
                tcpr += '<w:shd w:val="clear" w:color="auto" w:fill="EFEFEF"/>'
            tcpr += '<w:vAlign w:val="center"/></w:tcPr>'
            if hd:
                al = "center"
            elif isinstance(aligns, str):
                al = aligns
            elif isinstance(aligns, (list, tuple)) and ci < len(aligns):
                al = aligns[ci]
            else:
                al = None
            tcs += "<w:tc>%s%s</w:tc>" % (tcpr, _para(v, bold=hd, size=19, align=al, after=20))
        trs += "<w:tr>%s</w:tr>" % tcs
    return "<w:tbl>%s%s%s</w:tbl>" % (pr, grid, trs)


def to_docx(path, B):
    body = []
    for b in B:
        k = b[0]
        if k == "h1":
            body.append(_para(b[1], bold=True, size=28, align="center", before=120, after=160))
        elif k == "h2":
            body.append(_para(b[1], bold=True, size=22, align="center", before=160, after=100))
        elif k == "p":
            body.append(_para(b[1], size=21, align="both"))
        elif k == "table":
            opts = b[4] if len(b) > 4 and isinstance(b[4], dict) else {}
            body.append(_tbl(b[1], b[2], header=(len(b) > 3 and b[3]),
                             border=opts.get("border", True), aligns=opts.get("align")))
            body.append(_para("", after=60))
        elif k == "pright":
            body.append(_para(b[1], size=21, align="right"))
        elif k == "pagebreak":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="850" w:right="700" w:bottom="850" w:left="1134" '
            'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document %s><w:body>%s%s</w:body></w:document>' % (WNS, "".join(body), sect))
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '</Relationships>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles %s><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
              '<w:sz w:val="21"/></w:rPr></w:rPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
              '<w:name w:val="Normal"/><w:qFormat/></w:style></w:styles>' % WNS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", drels)
        z.writestr("word/styles.xml", styles)
    return path


_POST_GEN = {
    "руководитель": "руководителя", "генеральный": "генерального",
    "директор": "директора", "заместитель": "заместителя",
    "начальник": "начальника", "главный": "главного", "инженер": "инженера",
    "менеджер": "менеджера", "президент": "президента", "управляющий": "управляющего",
    "коммерческий": "коммерческого", "исполнительный": "исполнительного",
    "технический": "технического", "первый": "первого", "старший": "старшего",
    "ведущий": "ведущего", "специалист": "специалиста", "мастер": "мастера",
}


def _case(w, ref):
    return (w[0].upper() + w[1:]) if ref[:1].isupper() else w


def post_genitive(post):
    """Должность в родительный падеж (по словарю первых слов)."""
    out = []
    for w in str(post or "").split():
        key = w.lower().strip(".,")
        out.append(_case(_POST_GEN[key], w) if key in _POST_GEN else w)
    return " ".join(out)


def _female(parts):
    if len(parts) >= 3:
        p = parts[2].lower()
        if p.endswith(("вна", "чна", "кызы")):
            return True
    return False


def _gen_word(w, idx, female):
    low = w.lower()
    if idx >= 2:
        if low.endswith(("вич", "ич")):
            return w + "а"
        if low.endswith(("вна", "чна")):
            return w[:-1] + "ы"
        return w
    if idx == 0:
        if female and low.endswith(("ова", "ева", "ина", "ына", "ёва")):
            return w + "ой"
        if low.endswith(("ский", "цкий", "ской", "цкой")):
            return w[:-2] + ("ого" if low.endswith(("ский", "цкий")) else "ой")
        if low.endswith(("ый", "ой", "ий")) and not female:
            return w[:-2] + ("его" if low[-3] in "гкхжшщчц" else "ого")
        if low.endswith(("ов", "ев", "ёв", "ин", "ын")):
            return w + "а"
        return w
    if low.endswith("ия"):
        return w[:-1] + "и"
    if low.endswith("й"):
        return w[:-1] + "я"
    if low.endswith("ь"):
        return w[:-1] + "я"
    if low.endswith("а"):
        return w[:-1] + ("и" if low[-2] in "гкхжшщчц" else "ы")
    if low.endswith("я"):
        return w[:-1] + "и"
    if low and low[-1] not in "аеёиоуыэюя":
        return w + "а"
    return w


def fio_genitive(fio):
    """ФИО в родительный падеж: Кудрявицкий Алексей Евгеньевич -> ...ого ...я ...а."""
    parts = str(fio or "").split()
    if not parts:
        return ""
    fem = _female(parts)
    return " ".join(_gen_word(w, i, fem) for i, w in enumerate(parts))


def fio_initials(fio):
    """Кудрявицкий Алексей Евгеньевич -> А. Е. Кудрявицкий."""
    parts = str(fio or "").split()
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return " ".join(p[0].upper() + "." for p in parts[1:]) + " " + parts[0]


def apply_signer(d):
    """Собирает строки преамбулы и подписи из полей подписанта."""
    name = str(d.get("signer_name") or "").strip()
    post = str(d.get("signer_post") or "").strip()
    if name:
        gen = str(d.get("signer_name_gen") or "").strip() or fio_genitive(name)
        pgen = str(d.get("signer_post_gen") or "").strip() or post_genitive(post)
        d["customer_sign"] = (pgen + " " + gen).strip()
        d["sign_customer"] = fio_initials(name)
    if post:
        d["sign_post"] = post
    num = str(d.get("poa_num") or "").strip()
    date = _dstr(d.get("poa_date"))
    if num or date:
        d["customer_basis"] = "Доверенности № %s%s" % (
            num or "б/н", (" от " + date + " г.") if date else "")
    return d


def _dstr(v):
    """Дата как строка ДД.ММ.ГГГГ. Пустое значение остаётся пустым.

    В отличие от _pdate (возвращает datetime для арифметики дат),
    здесь нужен именно текст — для подстановки в формулировки договора.
    """
    if v is None or v == "":
        return ""
    if isinstance(v, datetime):
        return v.strftime("%d.%m.%Y")
    t = str(v).strip()
    if not t:
        return ""
    for f in ("%d.%m.%Y", "%d.%m.%y", "%d-%m-%y", "%d-%m-%Y",
              "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(t, f).strftime("%d.%m.%Y")
        except ValueError:
            pass
    return t


def _style_blocks(B):
    """Оформление: город/дата и реквизиты без рамок, даты вправо,
    график платежей по центру, спецификация — столбцы 2..5 по центру."""
    out = []
    for b in B:
        if b and b[0] == "table":
            rows = b[1]
            widths = list(b[2])
            header = b[3] if len(b) > 3 else False
            opts = dict(b[4]) if len(b) > 4 and isinstance(b[4], dict) else {}
            flat = " ".join(str(c) for r in rows for c in r)
            ncol = max((len(r) for r in rows), default=0)
            low = flat.lower()
            if ncol == 2 and len(rows) == 1 and ("заказчик" in low or "подрядчик" in low):
                opts.update({"border": False, "align": ["left", "left"]})
                widths = [5036, 5036]
            elif ncol == 2 and len(rows) == 1:
                opts.update({"border": False, "align": ["left", "right"]})
                widths = [4800, 5272]
            elif "№ платежа" in flat:
                opts.update({"align": "center"})
            elif "Наименование" in flat and ncol >= 5:
                opts.update({"align": ["left"] + ["center"] * (ncol - 1)})
            out.append(("table", rows, widths, header, opts))
        elif b and b[0] == "p" and str(b[1]).strip().startswith("к Договору"):
            out.append(("pright", b[1]))
        else:
            out.append(b)
    return out
