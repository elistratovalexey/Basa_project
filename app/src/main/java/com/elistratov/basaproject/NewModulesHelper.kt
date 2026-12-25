package com.elistratov.basaproject

import android.content.Context

/**
 * Новые модули desktop-версии: ЗРС, АМИС, паспортные данные, отправка писем,
 * оплаты по счетам, вложения, НДС-колонки, водитель, цены оснастки.
 * Данные читаются из синхронизированной projects.db (только просмотр).
 */
object NewModulesHelper {

    private val TABS = setOf(
        "zrs", "amis", "passports", "letters", "payments",
        "files", "spec_vat", "drivers", "tooling_rates"
    )

    fun handles(tab: String): Boolean = TABS.contains(tab)

    // ---------- доступ к базе ----------
    private fun q(ctx: Context, sql: String, args: Array<String> = emptyArray()): List<Map<String, String>> {
        val out = mutableListOf<Map<String, String>>()
        try {
            val db = DatabaseHelper(ctx)
            if (!db.isDatabaseReady()) return out
            db.readableDatabase.rawQuery(sql, args).use { c ->
                while (c.moveToNext()) {
                    val m = HashMap<String, String>()
                    for (i in 0 until c.columnCount) m[c.getColumnName(i)] = if (c.isNull(i)) "" else c.getString(i)
                    out.add(m)
                }
            }
        } catch (e: Exception) { }
        return out
    }

    private fun has(ctx: Context, t: String): Boolean =
        q(ctx, "SELECT name FROM sqlite_master WHERE type='table' AND name=?", arrayOf(t)).isNotEmpty()

    private fun cols(ctx: Context, t: String): Set<String> =
        q(ctx, "PRAGMA table_info($t)").mapNotNull { it["name"] }.toSet()

    private fun g(r: Map<String, String>, k: String): String = r[k].orEmpty()

    private fun num(v: String?): Double =
        (v ?: "").replace(" ", "").replace("\u00a0", "").replace(",", ".").toDoubleOrNull() ?: 0.0

    private fun money(v: String?): String {
        val d = num(v)
        val s = String.format("%.2f", d).replace(",", " ")
        val parts = s.split(".")
        val whole = parts[0].reversed().chunked(3).joinToString(" ").reversed()
        return whole + "," + (if (parts.size > 1) parts[1] else "00")
    }

    private fun filt(list: List<DatabaseHelper.TabRecord>, s: String): List<DatabaseHelper.TabRecord> {
        val t = s.trim().lowercase()
        return if (t.isEmpty()) list else list.filter { (it.title + "\n" + it.details).lowercase().contains(t) }
    }

    private fun noData(what: String) = listOf(
        DatabaseHelper.TabRecord("Нет данных · $what",
            "В синхронизированной базе нет этой таблицы.\n\n" +
            "1. Откройте desktop-версию — она создаёт таблицы при первом запуске модуля.\n" +
            "2. Дождитесь выгрузки базы в облако.\n" +
            "3. Нажмите «Синхронизировать» здесь.")
    )

    private fun byProj(rows: List<Map<String, String>>, project: String?): List<Map<String, String>> {
        if (project.isNullOrEmpty()) return rows
        return rows.filter { g(it, "project_name") == project }
    }

    private fun projName(ctx: Context, id: String?): String {
        if (id.isNullOrEmpty() || id == "0") return ""
        return q(ctx, "SELECT name FROM projects WHERE id=?", arrayOf(id)).firstOrNull()?.get("name").orEmpty()
    }

    // ---------- точка входа ----------
    fun records(ctx: Context, tab: String, project: String?, search: String): List<DatabaseHelper.TabRecord> {
        try {
            if (!DatabaseHelper(ctx).isDatabaseReady())
                return listOf(DatabaseHelper.TabRecord("База не загружена",
                    "Нажмите ⚙️, настройте облако Mail.ru и нажмите «Синхронизировать»."))
        } catch (e: Exception) { }
        val out = when (tab) {
            "zrs" -> zrs(ctx, project)
            "amis" -> amis(ctx, project)
            "passports" -> passports(ctx)
            "letters" -> letters(ctx)
            "payments" -> payments(ctx, project)
            "files" -> files(ctx, project)
            "spec_vat" -> specVat(ctx, project)
            "drivers" -> drivers(ctx, project)
            "tooling_rates" -> toolingRates(ctx, project)
            else -> emptyList()
        }
        return filt(out, search)
    }

    // ---------- ЗРС ----------
    private fun zrs(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "zrs_requests")) return noData("ЗРС")
        val rows = byProj(q(ctx, "SELECT * FROM zrs_requests ORDER BY num DESC"), project)
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("ЗРС нет", "Заявок на расходование средств не найдено"))
        return rows.map { r ->
            val d = StringBuilder()
            d.append("ЗРС № ").append(g(r, "num")).append("\n")
            d.append("Дата заявки: ").append(g(r, "req_date")).append("\n")
            d.append("Проект: ").append(g(r, "project_name").ifEmpty { "—" }).append("\n")
            d.append("Контрагент: ").append(g(r, "counterparty")).append("\n")
            d.append("Наименование платежа: ").append(g(r, "payment_name")).append("\n")
            d.append("Сумма: ").append(money(g(r, "amount"))).append(" ₽\n")
            d.append("Дата оплаты: ").append(g(r, "pay_date")).append("\n")
            d.append("Ответственный: ").append(g(r, "responsible")).append("\n")
            d.append("От: ").append(g(r, "author")).append("\n")
            d.append("Кому: ").append(g(r, "to_whom")).append("\n")
            d.append("Согласование: ").append(g(r, "approved"))
            if (g(r, "approved_by").isNotEmpty()) d.append(" · ").append(g(r, "approved_by"))
            d.append("\n\nСИТУАЦИЯ:\n").append(g(r, "situation"))
            d.append("\n\nПОДРОБНОСТИ:\n").append(g(r, "details"))
            d.append("\n\nРЕШЕНИЕ:\n").append(g(r, "decision"))
            if (g(r, "comment").isNotEmpty()) d.append("\n\nКомментарий: ").append(g(r, "comment"))
            DatabaseHelper.TabRecord(
                "№${g(r, "num")} · ${g(r, "pay_date")} · ${money(g(r, "amount"))} ₽ · ${g(r, "project_name")}",
                d.toString(),
                if (g(r, "approved").contains("огласовано", true) && !g(r, "approved").contains("На ", true)) 0xFFE8F5E9L else 0L)
        }
    }

    // ---------- АМИС ----------
    private fun amis(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "amis_trips")) return noData("АМИС")
        val trips = byProj(q(ctx, "SELECT * FROM amis_trips ORDER BY trip_date DESC, id DESC"), project)
        if (trips.isEmpty()) return listOf(DatabaseHelper.TabRecord("Рейсов нет", "Передач в АМИС не найдено"))
        val items = if (has(ctx, "amis_items")) q(ctx, "SELECT * FROM amis_items") else emptyList()
        val files = if (has(ctx, "item_files")) q(ctx, "SELECT * FROM item_files WHERE entity='amis_trip'") else emptyList()
        return trips.map { t ->
            val date = g(t, "trip_date")
            val own = items.filter { g(it, "trip_date") == date }
            val d = StringBuilder()
            d.append("Рейс № ").append(g(t, "id")).append(" · ").append(date).append("\n")
            d.append("Проект: ").append(g(t, "project_name").ifEmpty { "не указан" }).append("\n")
            d.append("Привёз: ").append(g(t, "brought_by")).append("\n")
            d.append("Получил: ").append(g(t, "received_by")).append("\n")
            d.append("Документ: ").append(g(t, "document")).append("\n")
            if (g(t, "note").isNotEmpty()) d.append("Комментарий: ").append(g(t, "note")).append("\n")
            val fl = files.filter { g(it, "entity_id") == g(t, "id") }
            d.append("Файлов: ").append(fl.size).append("\n")
            for (f in fl) d.append("  📎 ").append(g(f, "kind")).append(" · ").append(g(f, "title")).append("\n")
            d.append("\nПОЗИЦИИ (").append(own.size).append("):\n")
            var total = 0.0
            for (i in own) {
                val qty = num(g(i, "quantity"))
                total += qty
                d.append("• ").append(g(i, "article")).append(" ").append(g(i, "name"))
                    .append(" — ").append(if (qty == qty.toInt().toDouble()) qty.toInt().toString() else qty.toString())
                    .append(" ").append(g(i, "unit"))
                if (g(i, "manufacturer").isNotEmpty()) d.append(" · ").append(g(i, "manufacturer"))
                d.append("\n")
            }
            d.append("\nИтого количество: ").append(total.toInt())
            DatabaseHelper.TabRecord(
                "$date · ${g(t, "project_name").ifEmpty { "без проекта" }} · ${g(t, "received_by")} · поз. ${own.size}",
                d.toString(),
                if (g(t, "project_name").isEmpty()) 0xFFFFF8E1L else 0L)
        }
    }

    // ---------- Паспортные данные ----------
    private fun passports(ctx: Context): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "passports")) return noData("Паспортные данные")
        val rows = q(ctx, "SELECT * FROM passports ORDER BY last_name, first_name")
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("Записей нет", "Паспортные данные не заполнены"))
        val labels = listOf(
            "org" to "Организация", "last_name" to "Фамилия", "first_name" to "Имя",
            "middle_name" to "Отчество", "birth_date" to "Дата рождения", "sex" to "Пол",
            "citizenship" to "Гражданство", "birth_place" to "Место рождения",
            "reg_address" to "Адрес регистрации", "live_address" to "Адрес факт. проживания",
            "passport" to "Паспортные данные", "snils" to "СНИЛС", "inn" to "ИНН",
            "phone" to "Телефон", "relatives_abroad" to "Родственники за границей",
            "criminal" to "Уголовная ответственность", "criminal_case" to "Уголовное дело",
            "pmj" to "Выезд на ПМЖ")
        return rows.map { r ->
            val d = StringBuilder("№ ").append(g(r, "num")).append("\n")
            for ((k, lab) in labels) if (g(r, k).isNotEmpty()) d.append(lab).append(": ").append(g(r, k)).append("\n")
            DatabaseHelper.TabRecord(
                "${g(r, "last_name")} ${g(r, "first_name")} ${g(r, "middle_name")}".trim() +
                    " · ${g(r, "birth_date")}", d.toString())
        }
    }

    // ---------- Отправка писем ----------
    private fun letters(ctx: Context): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "letters")) return noData("Отправка писем")
        val rows = q(ctx, "SELECT * FROM letters ORDER BY code DESC")
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("Записей нет", "Отправка корреспонденции не заполнена"))
        return rows.map { r ->
            val d = StringBuilder()
            d.append("Код: ").append(g(r, "code")).append("\n")
            d.append("Дата: ").append(g(r, "date")).append("\n")
            d.append("Кому: ").append(g(r, "to_org")).append("\n")
            d.append("Контакт: ").append(g(r, "contact")).append("\n")
            d.append("Телефон: ").append(g(r, "phone")).append("\n")
            d.append("Адрес: ").append(g(r, "address")).append("\n")
            d.append("Что: ").append(g(r, "docs")).append("\n")
            d.append("Кем: ").append(g(r, "sender")).append("\n")
            d.append("Сканы документов: ").append(g(r, "scans")).append("\n")
            if (g(r, "note").isNotEmpty()) d.append("Комментарии: ").append(g(r, "note"))
            DatabaseHelper.TabRecord(
                "№${g(r, "code")} · ${g(r, "date")} · ${g(r, "to_org")}", d.toString(),
                if (num(g(r, "scans")) == 0.0) 0xFFFFF8E1L else 0L)
        }
    }

    // ---------- Оплаты по счетам ----------
    private fun payments(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "purchase_payments")) return noData("Оплаты по счетам")
        val specs = q(ctx, "SELECT * FROM purchase_specifications")
        val specById = specs.associateBy { g(it, "id") }
        val pays = q(ctx, "SELECT * FROM purchase_payments ORDER BY spec_id DESC, number")
        if (pays.isEmpty()) return listOf(DatabaseHelper.TabRecord("Платежей нет", "Оплаты по спецификациям не заведены"))
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        for (p in pays) {
            val sid = g(p, "spec_id")
            val sp = specById[sid] ?: continue
            val pname = projName(ctx, g(sp, "project_id"))
            if (!project.isNullOrEmpty() && pname != project) continue
            val all = pays.filter { g(it, "spec_id") == sid }
            val paidSum = all.filter { num(g(it, "paid")) > 0 }.sumOf { num(g(it, "amount")) }
            val total = num(g(sp, "total"))
            val d = StringBuilder()
            d.append("Счёт № ").append(sid).append(" · ").append(g(sp, "supplier")).append("\n")
            d.append("Проект: ").append(pname.ifEmpty { "—" }).append("\n")
            d.append("Наименование: ").append(g(sp, "name")).append("\n\n")
            d.append("Платёж № ").append(g(p, "number")).append("\n")
            d.append("Дата: ").append(g(p, "date")).append("\n")
            d.append("Сумма: ").append(money(g(p, "amount"))).append(" ").append(g(p, "currency")).append("\n")
            d.append("% от суммы: ").append(g(p, "percent")).append("\n")
            d.append("Оплачен: ").append(if (num(g(p, "paid")) > 0) "да ✓" else "нет").append("\n\n")
            d.append("Общая сумма счёта: ").append(money(g(sp, "total"))).append("\n")
            d.append("Оплачено (только с галочкой): ").append(money(paidSum.toString())).append("\n")
            d.append("Осталось: ").append(money((total - paidSum).toString()))
            out.add(DatabaseHelper.TabRecord(
                "Счёт $sid · пл.${g(p, "number")} · ${money(g(p, "amount"))} · ${g(p, "date")}",
                d.toString(),
                if (num(g(p, "paid")) > 0) 0xFFE8F5E9L else 0xFFFFF8E1L))
        }
        return out
    }

    // ---------- Вложения ----------
    private fun files(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "item_files")) return noData("Вложения")
        val rows = byProj(q(ctx, "SELECT * FROM item_files ORDER BY id DESC"), project)
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("Файлов нет", "Вложения не добавлены"))
        return rows.map { r ->
            val d = StringBuilder()
            d.append("Объект: ").append(g(r, "entity")).append(" № ").append(g(r, "entity_id")).append("\n")
            d.append("Тип: ").append(g(r, "kind")).append("\n")
            d.append("Название: ").append(g(r, "title")).append("\n")
            d.append("Проект: ").append(g(r, "project_name").ifEmpty { "—" }).append("\n")
            val size = num(g(r, "size"))
            if (size > 0) d.append("Размер: ").append((size / 1024).toInt()).append(" КБ\n")
            if (g(r, "path").isNotEmpty()) d.append("Файл: ").append(g(r, "path")).append("\n")
            if (g(r, "url").isNotEmpty()) d.append("Ссылка: ").append(g(r, "url")).append("\n")
            d.append("Добавлен: ").append(g(r, "added_at"))
            if (g(r, "note").isNotEmpty()) d.append("\nПримечание: ").append(g(r, "note"))
            DatabaseHelper.TabRecord(
                "${g(r, "entity")} №${g(r, "entity_id")} · ${g(r, "kind")} · ${g(r, "title")}", d.toString())
        }
    }

    // ---------- Счета с НДС ----------
    private fun specVat(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "purchase_specifications")) return noData("Счета")
        val c = cols(ctx, "purchase_specifications")
        val rows = q(ctx, "SELECT * FROM purchase_specifications ORDER BY id DESC")
        val items = if (has(ctx, "purchase_spec_items")) q(ctx, "SELECT * FROM purchase_spec_items") else emptyList()
        val pays = if (has(ctx, "purchase_payments")) q(ctx, "SELECT * FROM purchase_payments") else emptyList()
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        for (r in rows) {
            val pname = projName(ctx, g(r, "project_id"))
            if (!project.isNullOrEmpty() && pname != project) continue
            val sid = g(r, "id")
            val own = items.filter { g(it, "spec_id") == sid }
            val paid = pays.filter { g(it, "spec_id") == sid && num(g(it, "paid")) > 0 }
                .sumOf { num(g(it, "amount")) }
            val d = StringBuilder()
            d.append("Счёт № ").append(sid).append("\n")
            if (c.contains("invoice_date")) d.append("Дата счёта: ").append(g(r, "invoice_date")).append("\n")
            d.append("Проект: ").append(pname.ifEmpty { "—" }).append("\n")
            d.append("Поставщик: ").append(g(r, "supplier")).append("\n")
            d.append("Наименование: ").append(g(r, "name")).append("\n")
            if (c.contains("total_no_vat")) d.append("Сумма без НДС: ").append(money(g(r, "total_no_vat"))).append("\n")
            d.append("Сумма с НДС: ").append(money(g(r, "total"))).append(" ").append(g(r, "currency")).append("\n")
            d.append("Срок поставки: ").append(g(r, "delivery_term")).append(" ").append(g(r, "delivery_unit")).append("\n")
            d.append("Дата оплаты: ").append(g(r, "payment_date")).append("\n")
            d.append("Дата поставки: ").append(g(r, "delivery_date")).append("\n")
            d.append("Оплачено: ").append(money(paid.toString())).append("\n")
            d.append("Адрес доставки: ").append(g(r, "delivery_address")).append("\n")
            if (g(r, "note").isNotEmpty()) d.append("Примечание: ").append(g(r, "note")).append("\n")
            d.append("\nПОЗИЦИИ (").append(own.size).append("):\n")
            val ic = if (own.isNotEmpty()) own[0].keys else emptySet()
            for (i in own) {
                d.append("• ").append(g(i, "name")).append(" — ").append(g(i, "quantity"))
                if (ic.contains("price_no_vat")) d.append(" · без НДС ").append(money(g(i, "price_no_vat")))
                d.append(" · с НДС ").append(money(g(i, "price")))
                if (ic.contains("total_no_vat")) d.append(" · сумма б/НДС ").append(money(g(i, "total_no_vat")))
                d.append(" · сумма с НДС ").append(money(g(i, "total"))).append("\n")
            }
            out.add(DatabaseHelper.TabRecord(
                "$sid · ${g(r, "supplier")} · ${money(g(r, "total"))} · $pname", d.toString()))
        }
        return out
    }

    // ---------- Водители и груз ----------
    private fun drivers(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "transport_orders")) return noData("Транспорт")
        val c = cols(ctx, "transport_orders")
        val rows = byProj(q(ctx, "SELECT * FROM transport_orders ORDER BY id DESC"), project)
        val items = if (has(ctx, "transport_items")) q(ctx, "SELECT * FROM transport_items ORDER BY pos, id") else emptyList()
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("Заявок нет", "Заявки на транспорт не найдены"))
        return rows.map { r ->
            val oid = g(r, "id")
            val own = items.filter { g(it, "order_id") == oid }
            val d = StringBuilder()
            d.append("Заявка № ").append(oid).append("\n")
            d.append("Дата заказа: ").append(g(r, "order_date")).append("\n")
            d.append("Отправка: ").append(g(r, "ship_date")).append(" ").append(g(r, "ship_time")).append("\n")
            d.append("Проект: ").append(g(r, "project_name").ifEmpty { "—" }).append("\n")
            d.append("Плательщик: ").append(g(r, "payer")).append("\n\n")
            d.append("ВОДИТЕЛЬ\n")
            d.append("ФИО: ").append(g(r, "driver")).append("\n")
            d.append("Телефон: ").append(g(r, "driver_phone")).append("\n")
            if (c.contains("driver_citizenship")) d.append("Гражданство: ").append(g(r, "driver_citizenship")).append("\n")
            if (c.contains("driver_birthplace")) d.append("Место рождения: ").append(g(r, "driver_birthplace")).append("\n")
            d.append("Паспорт: ").append(g(r, "driver_passport")).append("\n")
            d.append("ВУ: ").append(g(r, "driver_license")).append("\n\n")
            d.append("АВТОМОБИЛЬ\n")
            d.append("Модель: ").append(g(r, "car_model")).append("\n")
            d.append("Номер: ").append(g(r, "car_number")).append("\n\n")
            d.append("ОТКУДА: ").append(g(r, "from_org")).append("\n").append(g(r, "from_addr")).append("\n")
            d.append(g(r, "from_contact")).append(" ").append(g(r, "from_phone")).append("\n")
            d.append("КУДА: ").append(g(r, "to_org")).append("\n").append(g(r, "to_addr")).append("\n")
            d.append(g(r, "to_contact")).append(" ").append(g(r, "to_phone")).append("\n\n")
            d.append("МЕСТА (").append(own.size).append(") — порядок погрузки:\n")
            var w = 0.0; var vol = 0.0
            own.forEachIndexed { i, it ->
                val l = num(g(it, "length")); val wd = num(g(it, "width")); val h = num(g(it, "height"))
                w += num(g(it, "weight")); vol += l * wd * h
                d.append(i + 1).append(". ").append(g(it, "name"))
                    .append(" · ").append(g(it, "weight")).append(" кг")
                    .append(" · ").append(g(it, "length")).append("×").append(g(it, "width"))
                    .append("×").append(g(it, "height")).append(" м\n")
                if (g(it, "note").isNotEmpty()) d.append("   ").append(g(it, "note")).append("\n")
            }
            d.append("\nИтого: вес ").append(money(w.toString())).append(" кг · объём ")
                .append(String.format("%.4f", vol)).append(" м³")
            if (g(r, "driver_note").isNotEmpty()) d.append("\n\nДля водителя: ").append(g(r, "driver_note"))
            DatabaseHelper.TabRecord(
                "№$oid · ${g(r, "ship_date")} · ${g(r, "driver")} · мест ${own.size}", d.toString())
        }
    }

    // ---------- Оснастка: свои цены и коэффициенты ----------
    private fun toolingRates(ctx: Context, project: String?): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "tooling_items")) return noData("Расчёт оснастки")
        val c = cols(ctx, "tooling_items")
        val st = q(ctx, "SELECT * FROM tooling_settings WHERE id=1").firstOrNull() ?: emptyMap()
        fun rate(r: Map<String, String>, own: String, key: String, def: Double): Double {
            if (c.contains(own) && g(r, own).isNotEmpty()) return num(g(r, own))
            return num(st[key]).let { if (it == 0.0) def else it }
        }
        val coefCost = { r: Map<String, String> ->
            if (c.contains("k_cost") && g(r, "k_cost").isNotEmpty()) num(g(r, "k_cost"))
            else num(st["coef_cost"]).let { if (it == 0.0) 1.25 else it } }
        val coefSale = { r: Map<String, String> ->
            if (c.contains("k_sale") && g(r, "k_sale").isNotEmpty()) num(g(r, "k_sale"))
            else num(st["coef_sale"]).let { if (it == 0.0) 2.0 else it } }
        val vat = num(st["vat"]).let { if (it == 0.0) 22.0 else it }
        val rows = byProj(q(ctx, "SELECT * FROM tooling_items ORDER BY number"), project)
        if (rows.isEmpty()) return listOf(DatabaseHelper.TabRecord("Позиций нет", "Расчёт оснастки не заполнен"))
        return rows.map { r ->
            val parts = listOf(
                Triple("c_days", "r_day", "rate_day") to 7500.0,
                Triple("cl_qty", "r_clamp", "rate_clamp") to 10000.0,
                Triple("pn_qty", "r_pneum", "rate_pneum") to 105000.0,
                Triple("mo_qty", "r_motor", "rate_motor") to 250000.0,
                Triple("mt_kg", "r_kg", "rate_kg") to 300.0,
                Triple("ma_h", "r_mach", "rate_hour_mach") to 5000.0,
                Triple("as_h", "r_ass", "rate_hour_ass") to 5000.0,
                Triple("sc_days", "r_scan", "rate_scan") to 7500.0)
            val names = mapOf("c_days" to "Конструктор, дней", "cl_qty" to "Прижимы, шт",
                "pn_qty" to "Пневматика, шт", "mo_qty" to "Мотор, шт", "mt_kg" to "Металл, кг",
                "ma_h" to "Обработка, ч", "as_h" to "Сборка, ч", "sc_days" to "3D скан, дней")
            var total = num(g(r, "paint"))
            val d = StringBuilder()
            d.append("Позиция № ").append(g(r, "number")).append("\n")
            if (c.contains("item_date")) d.append("Дата: ").append(g(r, "item_date")).append("\n")
            if (c.contains("decision")) d.append("Решение: ").append(g(r, "decision")).append("\n")
            d.append("Проект: ").append(g(r, "project_name").ifEmpty { "—" }).append("\n")
            d.append("Наименование: ").append(g(r, "name")).append("\n")
            d.append("Изготовление: ").append(g(r, "make")).append("\n\n")
            for ((tr, def) in parts) {
                val (qk, rk, sk) = tr
                val qty = num(g(r, qk))
                val rt = rate(r, rk, sk, def)
                val sum = qty * rt
                total += sum
                val own = c.contains(rk) && g(r, rk).isNotEmpty()
                d.append(names[qk]).append(": ").append(g(r, qk))
                    .append(" × ").append(money(rt.toString()))
                    .append(if (own) " (своя)" else " (настройки)")
                    .append(" = ").append(money(sum.toString())).append("\n")
            }
            d.append("Покраска: ").append(money(g(r, "paint"))).append("\n\n")
            val kc = coefCost(r); val ks = coefSale(r)
            val tc = total * kc; val sale = tc * ks
            d.append("Итого с/с: ").append(money(total.toString())).append(" ₽\n")
            d.append("Коэфф. себестоимости: ").append(kc)
                .append(if (c.contains("k_cost") && g(r, "k_cost").isNotEmpty()) " (свой)" else " (настройки)").append("\n")
            d.append("С коэфф: ").append(money(tc.toString())).append(" ₽\n")
            d.append("Коэфф. продажи: ").append(ks)
                .append(if (c.contains("k_sale") && g(r, "k_sale").isNotEmpty()) " (свой)" else " (настройки)").append("\n")
            d.append("Продажа без НДС: ").append(money(sale.toString())).append(" ₽\n")
            d.append("НДС ").append(vat).append("% → с НДС: ")
                .append(money((sale * (1 + vat / 100)).toString())).append(" ₽\n")
            d.append("Срок: ").append(g(r, "term_qty")).append(" ").append(g(r, "term_unit"))
            if (g(r, "note").isNotEmpty()) d.append("\nПримечание: ").append(g(r, "note"))
            DatabaseHelper.TabRecord(
                "№${g(r, "number")} · ${g(r, "name")} · ${money(sale.toString())} ₽", d.toString())
        }
    }
}
