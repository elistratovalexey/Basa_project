package com.elistratov.basaproject

import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

class DatabaseHelper(private val context: Context) : SQLiteOpenHelper(context, "projects.db", null, 1) {

    override fun onCreate(db: SQLiteDatabase?) {}
    override fun onUpgrade(db: SQLiteDatabase?, oldVersion: Int, newVersion: Int) {}

    data class TabRecord(val title: String, val details: String, val color: Long = 0L)

    fun isDatabaseReady(): Boolean {
        val f = context.getDatabasePath("projects.db")
        if (!f.exists() || f.length() < 100) return false
        return try {
            readableDatabase.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'", null)
                .use { it.moveToFirst() }
        } catch (e: Exception) { false }
    }

    private fun Cursor.s(col: String): String { val i = getColumnIndex(col); return if (i >= 0 && !isNull(i)) getString(i) else "" }
    private fun Cursor.i(col: String): Int { val i = getColumnIndex(col); return if (i >= 0 && !isNull(i)) getInt(i) else 0 }
    private fun Cursor.d(col: String): Double { val i = getColumnIndex(col); return if (i >= 0 && !isNull(i)) getDouble(i) else 0.0 }

    private fun rows(sql: String, args: Array<String> = emptyArray(), block: (Cursor) -> Unit) {
        try { readableDatabase.rawQuery(sql, args).use { c -> while (c.moveToNext()) block(c) } } catch (e: Exception) { }
    }

    private fun tableExists(name: String): Boolean = try {
        readableDatabase.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name=?", arrayOf(name)).use { it.moveToFirst() }
    } catch (e: Exception) { false }

    private fun columnExists(table: String, col: String): Boolean = try {
        readableDatabase.rawQuery("PRAGMA table_info($table)", null).use { c ->
            var found = false
            while (c.moveToNext()) if (c.getString(1) == col) found = true
            found
        }
    } catch (e: Exception) { false }

    fun getProjectNames(): List<String> {
        val list = mutableListOf<String>()
        rows("SELECT name FROM projects ORDER BY name") { list.add(it.s("name")) }
        return list
    }

    private fun projectId(name: String): Int? {
        var id: Int? = null
        rows("SELECT id FROM projects WHERE name=?", arrayOf(name)) { c -> id = c.i("id") }
        return id
    }

    private fun mark(v: Int) = if (v == 1) "✓" else "—"
    private fun short(s: String, n: Int = 45) = if (s.length > n) s.take(n) + "…" else s

    fun parseNum(s: String?): Double {
        if (s.isNullOrBlank()) return 0.0
        val t = s.replace("\u00A0", "").replace(" ", "").replace("'", "")
        val cleaned = t.filter { it.isDigit() || it == ',' || it == '.' || it == '-' }
        if (cleaned.isEmpty()) return 0.0
        val lc = cleaned.lastIndexOf(','); val ld = cleaned.lastIndexOf('.')
        val norm = when {
            lc >= 0 && ld >= 0 -> if (lc > ld) cleaned.replace(".", "").replace(',', '.') else cleaned.replace(",", "")
            lc >= 0 -> cleaned.replace(',', '.')
            else -> cleaned
        }
        return norm.toDoubleOrNull() ?: 0.0
    }

    private fun fmtMoney(v: Double): String =
        DecimalFormat("#,##0.##", DecimalFormatSymbols(Locale("ru"))).format(v)

    private fun parseDate(s: String?): Date? {
        if (s.isNullOrBlank()) return null
        for (f in listOf("dd.MM.yyyy", "dd.MM.yy", "yyyy-MM-dd")) {
            try {
                val sdf = SimpleDateFormat(f, Locale.getDefault()); sdf.isLenient = false
                return sdf.parse(s.trim())
            } catch (e: Exception) { }
        }
        return null
    }

    private fun fmtDate(d: Date?): String =
        if (d == null) "" else SimpleDateFormat("dd.MM.yyyy", Locale.getDefault()).format(d)

    private fun daysBetween(a: Date, b: Date): Int = ((a.time - b.time) / 86400000L).toInt()

    private fun normCurrency(code: String?): String {
        val c = (code ?: "").trim().uppercase()
        return when {
            c.isEmpty() -> "RUB"
            c.contains("РУБ") || c.contains("₽") || c == "RUR" || c == "RUB" -> "RUB"
            c.contains("ДОЛЛАР") || c.contains("$") || c == "USD" -> "USD"
            c.contains("ЕВРО") || c.contains("€") || c == "EUR" -> "EUR"
            c.contains("ЮАН") || c.contains("¥") || c == "CNY" -> "CNY"
            c.contains("ЛИР") || c.contains("₺") || c == "TRY" -> "TRY"
            else -> c
        }
    }

    private fun getRate(code: String?, dateStr: String? = null): Double {
        val c = normCurrency(code)
        if (c == "RUB" || !tableExists("currency_rates")) return 1.0
        try {
            val iso = parseDate(dateStr)?.let { SimpleDateFormat("yyyy-MM-dd", Locale.US).format(it) }
            if (iso != null) {
                readableDatabase.rawQuery("SELECT rate FROM currency_rates WHERE code=? AND date<=? ORDER BY date DESC LIMIT 1", arrayOf(c, iso))
                    .use { if (it.moveToFirst()) return it.getDouble(0) }
            }
            readableDatabase.rawQuery("SELECT rate FROM currency_rates WHERE code=? ORDER BY date DESC LIMIT 1", arrayOf(c))
                .use { if (it.moveToFirst()) return it.getDouble(0) }
        } catch (e: Exception) { }
        return 1.0
    }

    private fun isWorkingDay(cal: Calendar): Boolean {
        val dow = cal.get(Calendar.DAY_OF_WEEK)
        if (dow == Calendar.SATURDAY || dow == Calendar.SUNDAY) return false
        val md = (cal.get(Calendar.MONTH) + 1) * 100 + cal.get(Calendar.DAY_OF_MONTH)
        return md !in setOf(101, 102, 103, 104, 105, 106, 107, 108, 223, 308, 501, 509, 612, 1104)
    }

    private fun calcDeadline(baseStr: String?, termStr: String?, unit: String?): String {
        val base = parseDate(baseStr) ?: return ""
        val term = termStr?.trim()?.toIntOrNull() ?: return ""
        if (term <= 0) return ""
        val cal = Calendar.getInstance(); cal.time = base
        when (unit) {
            "Календарные дни" -> cal.add(Calendar.DAY_OF_MONTH, term)
            "Недели" -> cal.add(Calendar.WEEK_OF_YEAR, term)
            "Месяцы" -> cal.add(Calendar.MONTH, term)
            "Рабочие дни" -> { var added = 0; while (added < term) { cal.add(Calendar.DAY_OF_MONTH, 1); if (isWorkingDay(cal)) added++ } }
            else -> return ""
        }
        return fmtDate(cal.time)
    }

    fun tabData(tab: String, project: String?, search: String): List<TabRecord> {
        val out = when (tab) {
            "dashboard" -> dashboard(project)
            "finances" -> finances(project)
            "specification" -> specification(project)
            "purchases" -> purchases(project)
            "purchase_spec" -> purchaseSpec(project)
            "deadlines" -> deadlines(project)
            "plan_fact" -> planFact(project)
            "budget" -> budget(project)
            "price_history" -> priceHistory(project)
            "bom" -> bomMissing(project)
            "duplicates" -> orderDuplicates(project)
            "supplier_rating" -> supplierRating(project)
            "holidays" -> holidaysReport(null)
            "transport" -> transportReport(project)
            "transport_dirs" -> transportDirs()
            "tooling" -> toolingReport(project)
            "pf_links" -> pfLinksReport(project)
            else -> emptyList()
        }
        val q = search.trim().lowercase()
        return if (q.isEmpty()) out else out.filter { (it.title + "\n" + it.details).lowercase().contains(q) }
    }

    private fun dashboard(project: String?): List<TabRecord> {
        val today = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }.time
        val overdue = mutableListOf<String>(); val soon = mutableListOf<String>()
        val noConfirm = mutableListOf<String>(); val priceReq = mutableListOf<String>()
        val where = if (project != null) "WHERE project_name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        val opt = listOf("status" to "st", "eta_date" to "eta").filter { columnExists("orders", it.first) }
            .joinToString("") { ", MAX(${it.first}) AS ${it.second}" }
        rows("SELECT order_batch_id AS bid, MAX(order_date) AS od, MAX(project_name) AS proj, MAX(supplier) AS sup, MAX(invoice_number) AS inv, MAX(payment_date) AS pd, MAX(max_delivery_date) AS maxd, MAX(received) AS rec, MAX(price_request) AS pr, MAX(price_request_num) AS prn$opt FROM orders $where GROUP BY order_batch_id", args) { c ->
            val st = c.s("st").trim()
            if (st == "Получен" || st == "Списан") return@rows
            val d0 = parseDate(c.s("od"))
            if (d0 != null && daysBetween(today, d0) > 180) return@rows
            val label = if (c.i("pr") == 1 && c.i("prn") > 0) "Z${c.i("prn")}" else c.s("bid")
            val head = "№$label · ${c.s("proj")} · ${c.s("sup")} · инвойс ${c.s("inv")}"
            val eta = parseDate(c.s("eta").ifEmpty { c.s("maxd") })
            if (c.i("rec") == 0 && eta != null) {
                val dd = daysBetween(eta, today)
                if (dd < 0) overdue.add("🔴 $head\nДата: ${fmtDate(eta)} · просрочено ${-dd} дн.")
                else if (dd <= 7) soon.add("🟡 $head\nДата: ${fmtDate(eta)} · через $dd дн.")
            }
            if (c.i("pr") == 1 && c.s("pd").isBlank()) priceReq.add("📩 $head\nДата заказа: ${c.s("od")}")
            if (d0 != null && c.i("rec") == 0 && st in listOf("", "Размещён", "Запрос цены", "КП получено")) {
                val age = daysBetween(today, d0)
                if (age in 6..45) noConfirm.add("📨 $head\nЗаказ от ${c.s("od")} · без подтверждения $age дн.")
            }
        }
        val unpaid = mutableListOf<String>(); val payWeek = mutableListOf<String>()
        val w2 = if (project != null) "WHERE pr.name=?" else ""
        rows("SELECT s.supplier, s.name, s.total, s.currency, s.payment_date, s.fully_paid, pr.name AS proj FROM purchase_specifications s LEFT JOIN projects pr ON pr.id=s.project_id $w2", args) { c ->
            if (c.i("fully_paid") == 0) {
                val pd = parseDate(c.s("payment_date"))
                if (pd != null && daysBetween(today, pd) > 180) return@rows
                val line = "🧾 ${c.s("proj")} · ${c.s("supplier")} · ${c.s("name")}\n${fmtMoney(c.d("total"))} ${c.s("currency")} · оплата: ${c.s("payment_date")}"
                unpaid.add(line)
                if (pd != null && daysBetween(pd, today) in 0..7) payWeek.add("💸 $line")
            }
        }
        val out = mutableListOf<TabRecord>()
        out.add(TabRecord("📊 Сводка",
            "🔴 Просроченные поставки: ${overdue.size}\n🟡 Поставка ≤ 7 дней: ${soon.size}\n💸 Оплаты на неделе: ${payWeek.size}\n🧾 Неоплаченные счета: ${unpaid.size}\n📨 Нет подтверждения 5–45 дн.: ${noConfirm.size}\n📩 Запросы цены без оплаты: ${priceReq.size}\n\nСкрыто: заказы «Получен»/«Списан» и старше 180 дней"))
        for (group in listOf(overdue, soon, payWeek, unpaid, noConfirm, priceReq))
            for (r in group) out.add(TabRecord(r.substringBefore('\n'), r))
        return out
    }

    private fun finances(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        val totals = linkedMapOf<String, Double>()
        val header = StringBuilder()
        if (project != null) {
            rows("SELECT contract_date, contract_amount, contract_currency, delivery_address FROM projects WHERE name=?", arrayOf(project)) { c ->
                header.append("Договор: ${c.s("contract_date")} · ${c.s("contract_amount")} ${c.s("contract_currency")}\nАдрес доставки: ${c.s("delivery_address")}\n")
            }
        }
        val where = if (project != null) "WHERE pr.name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT p.number, p.date, p.amount, p.currency, p.percent, p.paid, p.contract_date, pr.name AS proj FROM payments p LEFT JOIN projects pr ON pr.id=p.project_id $where ORDER BY pr.name, p.number", args) { c ->
            val cur = c.s("currency").ifEmpty { "—" }
            totals[cur] = (totals[cur] ?: 0.0) + parseNum(c.s("amount"))
            val paid = if (c.i("paid") == 1) "✓ оплачено" else "— не оплачено"
            out.add(TabRecord(
                "№${c.i("number")} · ${c.s("date")} · ${c.s("amount")} $cur · ${if (c.i("paid") == 1) "✓" else "—"}",
                "Проект: ${c.s("proj")}\nПлатёж №${c.i("number")}\nДата: ${c.s("date")}\nСумма: ${c.s("amount")} $cur\nПроцент: ${c.s("percent")}%\nСтатус: $paid\nКогда: ${c.s("contract_date")}",
                if (c.i("paid") == 1) 0xFFD9EAD3L else 0L
            ))
        }
        if (totals.isNotEmpty()) header.append("ИТОГО: ").append(totals.entries.joinToString(" | ") { "${fmtMoney(it.value)} ${it.key}" })
        if (header.isNotEmpty()) out.add(0, TabRecord("💰 Итоги / договор", header.toString()))
        return out
    }

    private fun specification(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        val totals = linkedMapOf<String, Double>()
        val where = if (project != null) "WHERE pr.name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT s.number, s.name, s.quantity, s.price, s.currency, pr.name AS proj FROM specifications s LEFT JOIN projects pr ON pr.id=s.project_id $where ORDER BY pr.name, s.number", args) { c ->
            val total = parseNum(c.s("quantity")) * parseNum(c.s("price"))
            val cur = c.s("currency").ifEmpty { "—" }
            totals[cur] = (totals[cur] ?: 0.0) + total
            out.add(TabRecord(
                "№${c.i("number")} · ${short(c.s("name"))} · ${fmtMoney(total)} $cur",
                "Проект: ${c.s("proj")}\nПозиция №${c.i("number")}\nНаименование: ${c.s("name")}\nКол-во: ${c.s("quantity")}\nЦена (с НДС 22%): ${c.s("price")} $cur\nСумма (с НДС 22%): ${fmtMoney(total)} $cur"
            ))
        }
        if (totals.isNotEmpty()) out.add(0, TabRecord("💰 Итоги спецификации",
            totals.entries.joinToString("\n") { "${fmtMoney(it.value)} ${it.key} · НДС 22%: ${fmtMoney(it.value * 0.22 / 1.22)}" }))
        return out
    }

    private fun purchases(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        val where = if (project != null) "WHERE pr.name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT p.number, p.manufacturer, p.subproject, p.kd, p.article, p.name, p.name_eng, p.quantity, p.ordered, p.order_date, p.in_order, p.received, p.receipt_date, p.price_request, p.note, pr.name AS proj FROM purchases p LEFT JOIN projects pr ON pr.id=p.project_id $where ORDER BY pr.name, p.number", args) { c ->
            val color = when {
                c.i("received") == 1 -> 0xFFD9EAD3L
                c.i("ordered") == 1 -> 0xFFFFF2CCL
                else -> 0L
            }
            out.add(TabRecord(
                "№${c.i("number")} · ${short(c.s("article"), 20)} · ${short(c.s("name"), 30)} · ${c.i("quantity")} шт",
                "Проект: ${c.s("proj")}\nЗакупка №${c.i("number")}\nАртикул: ${c.s("article")}\nНаименование (рус): ${c.s("name")}\nНаименование (анг): ${c.s("name_eng")}\nПроизводитель: ${c.s("manufacturer")}\nПодпроект: ${c.s("subproject")}\nКД: ${c.s("kd")}\nКол-во: ${c.i("quantity")}\nЗаказано: ${mark(c.i("ordered"))} ${c.s("order_date")}\nВ заказе: ${mark(c.i("in_order"))}\nПолучено: ${mark(c.i("received"))} ${c.s("receipt_date")}\nЗапрос цены: ${mark(c.i("price_request"))}\nПримечание: ${c.s("note")}",
                color
            ))
        }
        return out
    }

    private fun purchaseSpec(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        val where = if (project != null) "WHERE pr.name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT s.id, s.supplier, s.name, s.total, s.currency, s.payment_date, s.delivery_date, s.fully_paid, s.received, s.note, pr.name AS proj FROM purchase_specifications s LEFT JOIN projects pr ON pr.id=s.project_id $where ORDER BY s.id DESC", args) { c ->
            val id = c.i("id")
            val sb = StringBuilder()
            sb.append("Проект: ${c.s("proj")}\nПоставщик: ${c.s("supplier")}\nСпецификация: ${c.s("name")}\n")
            sb.append("Сумма: ${fmtMoney(c.d("total"))} ${c.s("currency")}\nДата оплаты: ${c.s("payment_date")}\nДата поставки: ${c.s("delivery_date")}\n")
            sb.append(if (c.i("fully_paid") == 1) "✓ оплачен полностью" else "— не оплачен полностью")
            sb.append(if (c.i("received") == 1) " · ✓ получен" else " · — не получен")
            rows("SELECT name, quantity, price, total, delivery_term, delivery_unit FROM purchase_spec_items WHERE spec_id=? ORDER BY id", arrayOf(id.toString())) { it2 ->
                sb.append("\n  • ${it2.s("name")} · ${fmtMoney(it2.d("quantity"))} × ${fmtMoney(it2.d("price"))} = ${fmtMoney(it2.d("total"))} · срок ${it2.s("delivery_term")} ${it2.s("delivery_unit")}")
            }
            rows("SELECT number, date, amount, currency, percent, paid FROM purchase_payments WHERE spec_id=? ORDER BY number", arrayOf(id.toString())) { p ->
                sb.append("\n  💰 платёж №${p.i("number")} · ${p.s("date")} · ${fmtMoney(p.d("amount"))} ${p.s("currency")} · ${p.s("percent")}% · ${mark(p.i("paid"))}")
            }
            // --- Вложения счёта и его позиций ---
            var nFiles = 0
            val own = itemFiles("purchase_spec", id)
            if (own.isNotEmpty()) {
                sb.append("\n\n📎 Вложения счёта (${own.size}):")
                for (fl in own) {
                    nFiles++
                    sb.append("\n• ${fl.kind} · ${fl.title}")
                    if (fl.url.isNotEmpty()) sb.append("\n  ${fl.url}")
                    else sb.append("\n  файл на ПК${if (fl.size > 0) " · ${fl.size / 1024} КБ" else ""}")
                    if (fl.note.isNotEmpty()) sb.append("\n  ${fl.note}")
                }
            }
            rows("SELECT id, name FROM purchase_spec_items WHERE spec_id=? ORDER BY id",
                 arrayOf(id.toString())) { pi ->
                val pid2 = pi.i("id")
                val pf = itemFiles("purchase_spec_item", pid2)
                if (pf.isNotEmpty()) {
                    sb.append("\n\n📎 Позиция №$pid2 · ${short(pi.s("name"), 30)} (${pf.size}):")
                    for (fl in pf) {
                        nFiles++
                        sb.append("\n• ${fl.kind} · ${fl.title}")
                        if (fl.url.isNotEmpty()) sb.append("\n  ${fl.url}")
                        else sb.append("\n  файл на ПК${if (fl.size > 0) " · ${fl.size / 1024} КБ" else ""}")
                    }
                }
            }
            if (c.s("note").isNotEmpty()) sb.append("\nПримечание: ${c.s("note")}")
            out.add(TabRecord(
                "Счёт №$id · ${short(c.s("supplier"), 20)} · ${fmtMoney(c.d("total"))} ${c.s("currency")} · ${if (c.i("fully_paid") == 1) "✓" else "—"}" +
                    (if (nFiles > 0) " · 📎$nFiles" else ""),
                sb.toString(),
                if (c.i("fully_paid") == 1) 0xFFD9EAD3L else 0L
            ))
        }
        return out
    }

    private fun firstPaymentDate(project: String): String {
        var best: Date? = null
        rows("SELECT p.date FROM payments p JOIN projects pr ON pr.id=p.project_id WHERE pr.name=?", arrayOf(project)) { c ->
            val d = parseDate(c.s("date"))
            if (d != null) { val b = best; if (b == null || d.before(b)) best = d }
        }
        return fmtDate(best)
    }

    private fun deadlines(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        val where = if (project != null) "WHERE name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT name, contract_date, contract_amount, contract_currency, del_term, del_unit, del_base_date, confirmation_date, work_start, work_term, work_unit, delivery_address FROM projects $where ORDER BY name", args) { c ->
            val name = c.s("name")
            val baseType = c.s("del_base_date").ifEmpty { "От даты договора" }
            val baseDate = when (baseType) {
                "От даты подтверждения" -> c.s("confirmation_date")
                "От даты первого платежа" -> firstPaymentDate(name)
                else -> c.s("contract_date")
            }
            val delivery = calcDeadline(baseDate, c.s("del_term"), c.s("del_unit").ifEmpty { "Календарные дни" })
            val work = calcDeadline(c.s("work_start"), c.s("work_term"), c.s("work_unit").ifEmpty { "Календарные дни" })
            out.add(TabRecord(
                "$name · поставка → ${delivery.ifEmpty { "—" }}",
                "Проект: $name\nДоговор: ${c.s("contract_date")} · ${c.s("contract_amount")} ${c.s("contract_currency")}\n" +
                    "Поставка: ${c.s("del_term")} ${c.s("del_unit")}\nСчитать от: $baseType (${baseDate.ifEmpty { "нет даты" }})\nДата поставки: ${delivery.ifEmpty { "—" }}\n" +
                    "Работы: начало ${c.s("work_start")} + ${c.s("work_term")} ${c.s("work_unit")} → ${work.ifEmpty { "—" }}\n" +
                    "Дата подтверждения: ${c.s("confirmation_date").ifEmpty { "—" }}\nАдрес доставки: ${c.s("delivery_address")}"
            ))
        }
        return out
    }

    // ================= ПЛАН-ФАКТ v3 =================
    private data class PfWork(
        val id: Int, val number: Int, val name: String, val workType: String, val status: String, val note: String,
        val subproject: String, val responsible: String, val startPlan: String, val startFact: String,
        val dur: Double, val unit: String, val endPlan: String, val endFact: String, val comment: String,
        val progress: Int, val milestone: Boolean, val baseStart: String, val baseEnd: String,
        val blocked: Boolean, val reason: String, val blockedNote: String, val cost: Double,
        val linkBatch: Int, val autoDates: Boolean, val notifyDays: Int,
        val remindDate: String = "", val linkSpec: Int = 0
    )

    private fun pfOrderDates(batchId: Int): String {
        var eta = ""; var confirm = ""; var maxd = ""; var pay = ""; var od = ""
        val opt = listOf("eta_date" to "eta", "confirm_date" to "cd").filter { columnExists("orders", it.first) }
            .joinToString("") { ", MAX(${it.first}) AS ${it.second}" }
        rows("SELECT MAX(max_delivery_date) AS maxd, MAX(payment_date) AS pd, MAX(order_date) AS od$opt FROM orders WHERE order_batch_id=?", arrayOf(batchId.toString())) { c ->
            eta = c.s("eta"); confirm = c.s("cd"); maxd = c.s("maxd"); pay = c.s("pd"); od = c.s("od")
        }
        val end = eta.ifEmpty { maxd }
        val start = confirm.ifEmpty { pay.ifEmpty { od } }
        return "начало ${start.ifEmpty { "—" }} → окончание ${end.ifEmpty { "—" }}"
    }

    private fun planFact(project: String?): List<TabRecord> {
        if (!tableExists("plan_fact")) return listOf(TabRecord("Нет данных", "Таблица «План-Факт» отсутствует в базе"))
        val out = mutableListOf<TabRecord>()
        val today = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }.time

        if (tableExists("responsibles")) {
            val sb = StringBuilder("База ответственных:")
            var cnt = 0
            rows("SELECT name, position, email, phone FROM responsibles ORDER BY name") { c ->
                cnt++
                sb.append("\n\n• ${c.s("name")}")
                if (c.s("position").isNotEmpty()) sb.append(" · ${c.s("position")}")
                if (c.s("phone").isNotEmpty()) sb.append("\n  тел: ${c.s("phone")}")
                if (c.s("email").isNotEmpty()) sb.append("\n  e-mail: ${c.s("email")}")
            }
            if (cnt > 0) out.add(TabRecord("👥 База ответственных ($cnt)", sb.toString()))
        }
        if (tableExists("delay_reasons")) {
            val sb = StringBuilder("Справочник причин задержек:")
            var cnt = 0
            rows("SELECT name FROM delay_reasons ORDER BY name") { c -> cnt++; sb.append("\n• ${c.s("name")}") }
            if (cnt > 0) out.add(TabRecord("📋 Причины задержек ($cnt)", sb.toString()))
        }

        val pfCols = listOf("subproject", "responsible", "start_plan", "start_fact", "duration_qty",
            "duration_unit", "end_plan", "end_fact", "comment", "progress", "is_milestone",
            "baseline_start", "baseline_end", "is_blocked", "delay_reason", "blocked_note",
            "cost_weight", "link_order_batch", "auto_dates", "notify_days",
            "remind_date", "link_spec_id")
        val projects = if (project != null) listOf(project) else getProjectNames()
        for (name in projects) {
            val pid = projectId(name) ?: continue
            val extra = pfCols.filter { columnExists("plan_fact", it) }.joinToString("") { ", $it" }
            val works = mutableListOf<PfWork>()
            rows("SELECT id, number, name, work_type, status, note$extra FROM plan_fact WHERE project_id=? ORDER BY number", arrayOf(pid.toString())) { c ->
                val nd = c.i("notify_days")
                works.add(PfWork(
                    c.i("id"), c.i("number"), c.s("name"), c.s("work_type"), c.s("status"), c.s("note"),
                    c.s("subproject"), c.s("responsible"), c.s("start_plan"), c.s("start_fact"),
                    c.d("duration_qty"), c.s("duration_unit").ifEmpty { "Календарные дни" },
                    c.s("end_plan"), c.s("end_fact"), c.s("comment"), c.i("progress"), c.i("is_milestone") == 1,
                    c.s("baseline_start"), c.s("baseline_end"), c.i("is_blocked") == 1, c.s("delay_reason"),
                    c.s("blocked_note"), c.d("cost_weight"), c.i("link_order_batch"), c.i("auto_dates") == 1,
                    if (nd > 0) nd else 3,
                    c.s("remind_date"), c.i("link_spec_id")
                ))
            }
            if (works.isEmpty()) continue
            val byId = works.associateBy { it.id }
            val preds = HashMap<Int, MutableList<Pair<Int, String>>>()
            val succ = HashMap<Int, MutableList<Int>>()
            if (tableExists("plan_fact_links")) {
                rows("SELECT work_id, depends_on, link_type FROM plan_fact_links WHERE project_id=?", arrayOf(pid.toString())) { c ->
                    val w = c.i("work_id"); val d = c.i("depends_on")
                    preds.getOrPut(w) { mutableListOf() }.add(Pair(d, c.s("link_type")))
                    succ.getOrPut(d) { mutableListOf() }.add(w)
                }
            }
            val projEnd = works.mapNotNull { parseDate(it.endPlan) }.maxOrNull()
            var totalW = 0.0; var doneW = 0.0; var costW = 0.0; var doneCostW = 0.0
            var nDone = 0; var nInWork = 0; var nOverdue = 0; var nLate = 0; var nCrit = 0; var nBlocked = 0
            var maxBaseShift = 0
            class Acc { var works = 0; var days = 0.0; var overdue = 0; var blocked = 0; val iv = mutableListOf<Pair<Long, Long>>() }
            val workload = HashMap<String, Acc>()
            val delays = HashMap<String, IntArray>()
            val delayNums = HashMap<String, MutableList<String>>()
            val notes = mutableListOf<Triple<Int, Int, String>>()
            val recs = mutableListOf<TabRecord>()
            for (w in works) {
                val sp = parseDate(w.startPlan); val sf = parseDate(w.startFact)
                val ep = parseDate(w.endPlan); val ef = parseDate(w.endFact)
                val be = parseDate(w.baseEnd)
                val done = w.status in listOf("Выполнено", "Завершено")
                var prog = w.progress; if (done) prog = 100
                val weight = if (w.dur > 0) w.dur else 1.0
                totalW += weight; doneW += weight * prog / 100.0
                if (w.cost > 0) { costW += w.cost; doneCostW += w.cost * prog / 100.0 }
                val delta = when {
                    ef != null && ep != null -> daysBetween(ef, ep)
                    ep != null && !done -> daysBetween(today, ep)
                    done -> 0
                    else -> null
                }
                val baseShift = if (ep != null && be != null) daysBetween(ep, be) else null
                if (baseShift != null && baseShift > maxBaseShift) maxBaseShift = baseShift
                val forecast = if (sf != null && !done) calcDeadline(w.startFact, w.dur.toInt().toString(), w.unit) else ""
                val lateStart = sp != null && sf == null && sp.before(today) && !done
                var slack: Int? = null
                if (ep != null) {
                    val ss = succ[w.id]?.mapNotNull { byId[it]?.let { s -> parseDate(s.startPlan) } } ?: emptyList()
                    slack = if (ss.isNotEmpty()) daysBetween(ss.minOrNull()!!, ep) - 1
                            else if (projEnd != null) daysBetween(projEnd, ep) else null
                }
                val critical = slack != null && slack <= 0 && !done
                val light = when {
                    done -> "done"
                    w.blocked -> "blocked"
                    delta != null && delta > 0 -> "overdue"
                    ep != null && daysBetween(ep, today) in 0..3 -> "soon"
                    else -> "ok"
                }
                val color = when (light) {
                    "done" -> 0xFFD9EAD3L; "blocked" -> 0xFFD9D2E9L
                    "overdue" -> 0xFFF4CCCCL; "soon" -> 0xFFFFF2CCL; else -> 0L
                }
                val depends = preds[w.id]?.mapNotNull { l -> byId[l.first]?.let { "№${it.number}(${l.second})" } }
                    ?.joinToString(", ") ?: "—"
                if (done) nDone++; if (!done && sf != null) nInWork++
                if (light == "overdue") nOverdue++; if (lateStart) nLate++
                if (critical) nCrit++; if (w.blocked) nBlocked++
                val rk = w.responsible.ifEmpty { "— не назначен —" }
                if (!done) {
                    val a = workload.getOrPut(rk) { Acc() }
                    a.works++; a.days += if (w.unit == "Недели") w.dur * 7 else w.dur
                    if (light == "overdue") a.overdue++; if (w.blocked) a.blocked++
                    if (sp != null && ep != null) a.iv.add(sp.time to ep.time)
                }
                if (w.blocked || light == "overdue" || lateStart) {
                    val rs = w.reason.ifEmpty { "— причина не указана —" }
                    val dl = delays.getOrPut(rs) { IntArray(2) }
                    dl[0]++; dl[1] += (delta ?: 0).coerceAtLeast(0)
                    delayNums.getOrPut(rs) { mutableListOf() }.add(w.number.toString())
                }
                if (!done) {
                    if (w.blocked) notes.add(Triple(2, 0, "🔒 №${w.number} ${w.name}: заблокирована — ${w.reason.ifEmpty { "причина не указана" }}"))
                    if (sp != null && w.startFact.isEmpty()) {
                        val d = daysBetween(sp, today)
                        if (d < 0) notes.add(Triple(1, -d, "№${w.number} ${w.name}: старт просрочен на ${-d} дн (план ${w.startPlan})"))
                        else if (d <= 1) notes.add(Triple(4, d, "№${w.number} ${w.name}: старт ${if (d == 0) "сегодня" else "завтра"}"))
                    }
                    if (ep != null) {
                        val d = daysBetween(ep, today)
                        if (d < 0) notes.add(Triple(0, -d, "🔴 №${w.number} ${w.name}: ПРОСРОЧКА ${-d} дн (дедлайн ${w.endPlan})"))
                        else if (d <= w.notifyDays) notes.add(Triple(3, d, "№${w.number} ${w.name}: дедлайн через $d дн (${w.endPlan})"))
                    }
                    val rd = parseDate(w.remindDate)
                    if (rd != null) {
                        val dr = daysBetween(rd, today)
                        if (dr < 0) notes.add(Triple(1, -dr, "🔔 №${w.number} ${w.name}: напоминание просрочено на ${-dr} дн (${w.remindDate})"))
                        else if (dr <= 3) notes.add(Triple(1, dr, "🔔 №${w.number} ${w.name}: напоминание ${if (dr == 0) "сегодня" else "через $dr дн"} (${w.remindDate})"))
                    }
                }
                val marks = (if (w.blocked) "🔒 " else "") + (if (critical) "★ " else "") + (if (w.milestone) "⚑ " else "")
                val det = buildString {
                    append("Проект: $name\nРабота №${w.number}: ${w.name}\n")
                    append("Подпроект: ${w.subproject.ifEmpty { "—" }}\nТип: ${w.workType.ifEmpty { "—" }}\n")
                    append("Ответственный: ${w.responsible.ifEmpty { "—" }}\nСтатус: ${w.status}\n")
                    append("Начало план: ${w.startPlan.ifEmpty { "—" }}\nНачало факт: ${w.startFact.ifEmpty { "—" }}\n")
                    append("Выполнение: ${fmtMoney(w.dur)} ${w.unit}\n")
                    append("Окончание план: ${w.endPlan.ifEmpty { "—" }}\nОкончание факт: ${w.endFact.ifEmpty { "—" }}\n")
                    append("Готовность: $prog%\n")
                    if (delta != null) append("Отклонение: $delta дн.\n")
                    if (baseShift != null) append("Сдвиг базового плана: $baseShift дн.\n")
                    if (forecast.isNotEmpty()) append("Прогноз окончания: $forecast\n")
                    if (slack != null) append("Резерв: $slack дн.${if (critical) " ★ критическая" else ""}\n")
                    if (lateStart) append("⚠ Начало просрочено\n")
                    append("Зависит от: $depends\n")
                    if (w.baseStart.isNotEmpty()) append("Базовый план: ${w.baseStart} → ${w.baseEnd}\n")
                    if (w.blocked) {
                        append("🔒 Заблокирована: ${w.reason.ifEmpty { "причина не указана" }}\n")
                        if (w.blockedNote.isNotEmpty()) append("Примечание к блокировке: ${w.blockedNote}\n")
                    }
                    if (w.linkBatch > 0) {
                        append("Связан заказ: №${w.linkBatch} (${pfOrderDates(w.linkBatch)})\n")
                        if (w.autoDates) append("Автодаты из заказа: включены\n")
                    } else if (w.linkSpec > 0) {
                        append("Связан счёт (ЗАКУПКИ РОССИЯ): №${w.linkSpec}")
                        rows("SELECT supplier, name, total, currency FROM purchase_specifications WHERE id=?",
                             arrayOf(w.linkSpec.toString())) { sc ->
                            append(" · ${sc.s("supplier")} · ${sc.s("name")} · ${fmtMoney(sc.d("total"))} ${sc.s("currency")}")
                        }
                        append("\n")
                    }
                    if (w.remindDate.isNotEmpty()) append("🔔 Дата напоминания: ${w.remindDate}\n")
                    append("Уведомлять за: ${w.notifyDays} дн.\n")
                    if (w.cost > 0) append("Стоимость: ${fmtMoney(w.cost)} ₽\n")
                    if (w.comment.isNotEmpty()) append("Комментарии: ${w.comment}\n")
                    if (w.note.isNotEmpty()) append("Примечание: ${w.note}\n")
                }
                recs.add(TabRecord("$marks№${w.number} · ${short(w.name, 30)} · ${w.status} · $prog%", det, color))
            }
            val progress = if (totalW > 0) Math.round(doneW / totalW * 1000) / 10.0 else 0.0
            val progressCost = if (costW > 0) Math.round(doneCostW / costW * 1000) / 10.0 else progress
            out.add(TabRecord("📊 $name · готовность $progress%",
                "Проект: $name\nВсего работ: ${works.size}\nВыполнено: $nDone\nВ работе: $nInWork\nПросрочено: $nOverdue\nПросрочено начало: $nLate\nКритических: $nCrit\nЗаблокировано: $nBlocked\nГотовность (по длительности): $progress%\nГотовность (по стоимости): $progressCost%\nМакс. сдвиг базового плана: $maxBaseShift дн.",
                if (nOverdue > 0 || nBlocked > 0) 0xFFF4CCCCL else 0xFFD9EAD3L))
            out.addAll(recs)
            if (notes.isNotEmpty()) {
                val sb = StringBuilder("Уведомления · $name:")
                for (n in notes.sortedWith(compareBy({ it.first }, { -it.second }))) sb.append("\n\n${n.third}")
                out.add(TabRecord("🔔 Уведомления · $name (${notes.size})", sb.toString(), 0xFFF4CCCCL))
            }
            if (workload.isNotEmpty()) {
                val sb = StringBuilder("Загрузка ответственных · $name:")
                val items = workload.map { (rn, a) ->
                    val events = mutableListOf<Pair<Long, Int>>()
                    for ((s, e) in a.iv) { events.add(s to 1); events.add(e to -1) }
                    events.sortBy { it.first }
                    var cur = 0; var peak = 0
                    for ((_, d) in events) { cur += d; if (cur > peak) peak = cur }
                    val overload = peak > 3 || a.days > 60
                    Triple(rn, a, peak to overload)
                }.sortedWith(compareByDescending { it.third.second })
                for ((rn, a, po) in items) {
                    sb.append("\n\n• $rn${if (po.second) " ⚠ ПЕРЕГРУЗ" else ""}\n  работ ${a.works} · дней ${fmtMoney(a.days)} · просрочено ${a.overdue} · блокировано ${a.blocked} · пик параллельных ${po.first}")
                }
                out.add(TabRecord("👷 Загрузка · $name", sb.toString()))
            }
            if (delays.isNotEmpty()) {
                val sb = StringBuilder("Аналитика задержек · $name:")
                for ((rs, v) in delays.entries.sortedByDescending { it.value[1] }) {
                    sb.append("\n\n• $rs\n  работ ${v[0]} · дней просрочки ${v[1]} · № ${delayNums[rs]?.joinToString(", ") ?: ""}")
                }
                out.add(TabRecord("⏱ Задержки · $name", sb.toString()))
            }
            if (tableExists("plan_fact_audit")) {
                val sb = StringBuilder("История изменений · $name:")
                var cnt = 0
                rows("SELECT ts, number, field, old_value, new_value, author, device FROM plan_fact_audit WHERE project_id=? ORDER BY id DESC LIMIT 60", arrayOf(pid.toString())) { c ->
                    cnt++
                    sb.append("\n\n${c.s("ts")} · №${c.i("number")} · ${c.s("field")}\n  ${c.s("old_value").ifEmpty { "—" }} → ${c.s("new_value").ifEmpty { "—" }}\n  кто: ${c.s("author").ifEmpty { c.s("device") }}")
                }
                if (cnt > 0) out.add(TabRecord("📜 История изменений · $name ($cnt)", sb.toString()))
            }
        }
        if (out.isEmpty()) out.add(TabRecord("Нет данных", "В проектах нет работ План-Факт"))
        return out
    }


    private fun getOrdersCostCoef(project: String): Double {
        if (!columnExists("projects", "orders_cost_coef")) return 1.8
        var coef = 1.8
        rows("SELECT orders_cost_coef FROM projects WHERE name=?", arrayOf(project)) { c ->
            val v = c.d("orders_cost_coef")
            if (v > 0) coef = v
        }
        return coef
    }

    private fun budget(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!tableExists("currency_rates")) out.add(TabRecord("⚠️ Курсы валют", "Курсы не найдены в базе — пересчёт в рубли по курсу 1"))
        val projects = if (project != null) listOf(project) else getProjectNames()
        for (name in projects) {
            val pid = projectId(name) ?: continue
            val coef = getOrdersCostCoef(name)
            var planSell = 0.0; var income = 0.0
            var pbo = 0.0; var obs = 0.0; var pbs = 0.0; var recv = 0.0
            var paidSup = 0.0; var byFlag = 0.0; var unmarked = 0.0
            val detail = StringBuilder()
            rows("SELECT number, name, quantity, price, currency FROM specifications WHERE project_id=?", arrayOf(pid.toString())) { c ->
                val v = parseNum(c.s("quantity")) * parseNum(c.s("price")); val rv = v * getRate(c.s("currency")); planSell += rv
                detail.append("\n[План] ${c.s("name")} · ${fmtMoney(rv)} ₽")
            }
            rows("SELECT number, amount, currency, paid FROM payments WHERE project_id=?", arrayOf(pid.toString())) { c ->
                if (c.i("paid") == 1) {
                    val v = parseNum(c.s("amount")); val rv = v * getRate(c.s("currency")); income += rv
                    detail.append("\n[Клиент] платёж №${c.i("number")} · ${fmtMoney(rv)} ₽")
                }
            }
            rows("SELECT order_batch_id, article, name, quantity, price, currency, received FROM orders WHERE project_name=?", arrayOf(name)) { c ->
                val base = c.i("quantity") * parseNum(c.s("price")); val r = getRate(c.s("currency"))
                obs += base * r; val v = base * coef * r; pbo += v
                if (c.i("received") == 1) recv += v
                detail.append("\n[Заказ] №${c.i("order_batch_id")} ${c.s("article").ifEmpty { c.s("name") }} ×${fmtMoney(coef)} · ${fmtMoney(v)} ₽")
            }
            rows("SELECT id, supplier, name, total, quantity, price, currency, received FROM purchase_specifications WHERE project_id=?", arrayOf(pid.toString())) { c ->
                val sid = c.i("id"); val r = getRate(c.s("currency")); val isRec = c.i("received") == 1
                var base = c.d("total"); if (base <= 0) base = c.d("quantity") * c.d("price")
                if (base > 0) {
                    val rv = base * r; pbs += rv; if (isRec) recv += rv
                    detail.append("\n[Счёт] ${c.s("supplier")} · ${fmtMoney(rv)} ₽")
                } else {
                    rows("SELECT name, total, quantity, price FROM purchase_spec_items WHERE spec_id=?", arrayOf(sid.toString())) { it2 ->
                        var iv = it2.d("total"); if (iv <= 0) iv = it2.d("quantity") * it2.d("price")
                        if (iv > 0) {
                            val rv = iv * r; pbs += rv; if (isRec) recv += rv
                            detail.append("\n[Счёт] ${c.s("supplier")} · ${it2.s("name")} · ${fmtMoney(rv)} ₽")
                        }
                    }
                }
            }
            rows("SELECT pp.number, pp.amount, pp.currency, pp.paid, pp.spec_id, s.supplier FROM purchase_payments pp JOIN purchase_specifications s ON s.id=pp.spec_id WHERE s.project_id=?", arrayOf(pid.toString())) { c ->
                val v = parseNum(c.s("amount"))
                if (v > 0) {
                    val rv = v * getRate(c.s("currency")); paidSup += rv
                    if (c.i("paid") == 1) byFlag += rv else unmarked += rv
                    val mk = if (c.i("paid") == 1) "" else " (не отмечен)"
                    detail.append("\n[Поставщик] ${c.s("supplier")} счёт №${c.i("spec_id")} платёж №${c.i("number")}$mk · ${fmtMoney(rv)} ₽")
                }
            }
            val planBuy = pbo + pbs; val balance = income - paidSup; val markup = pbo - obs
            out.add(TabRecord("$name · баланс: ${fmtMoney(balance)} ₽",
                "Проект: $name\nКоэффициент заказов: ×${fmtMoney(coef)}\n\n" +
                    "План продажи: ${fmtMoney(planSell)} ₽\nОплачено клиентом: ${fmtMoney(income)} ₽\n\n" +
                    "Закупки (план, всего): ${fmtMoney(planBuy)} ₽\n  в т.ч. заказы (×${fmtMoney(coef)}): ${fmtMoney(pbo)} ₽\n  в т.ч. счета поставщиков: ${fmtMoney(pbs)} ₽\n  наценка: ${fmtMoney(markup)} ₽\n\n" +
                    "Оплачено поставщикам (по сумме): ${fmtMoney(paidSup)} ₽\n  отмечено «Оплачен»: ${fmtMoney(byFlag)} ₽\n  не отмечено: ${fmtMoney(unmarked)} ₽\n" +
                    "Баланс (клиент − поставщики): ${fmtMoney(balance)} ₽\n\n" +
                    "Получено (закупки): ${fmtMoney(recv)} ₽\nМаржа план: ${fmtMoney(planSell - planBuy)} ₽\nМаржа факт: ${fmtMoney(balance)} ₽\n\nРасшифровка:$detail",
                if (balance >= 0) 0xFFD9EAD3L else 0xFFF4CCCCL))
        }
        return out
    }

    private data class PriceRow(val article: String, val name: String, val manufacturer: String,
                                val supplier: String, val price: Double, val currency: String,
                                val date: String, val proj: String, val source: String)

    private fun priceHistory(project: String?): List<TabRecord> {
        val list = mutableListOf<PriceRow>()
        val where = if (project != null) "WHERE project_name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        if (tableExists("price_history")) {
            rows("SELECT article, name, manufacturer, supplier, price, currency, date, project_name, source FROM price_history $where", args) { c ->
                if (c.d("price") > 0) list.add(PriceRow(c.s("article"), c.s("name"), c.s("manufacturer"), c.s("supplier"), c.d("price"), c.s("currency"), c.s("date"), c.s("project_name"), c.s("source")))
            }
        }
        if (list.isEmpty()) {
            rows("SELECT article, name, manufacturer, supplier, price, currency, order_date, project_name FROM orders $where", args) { c ->
                val p = parseNum(c.s("price"))
                if (p > 0) list.add(PriceRow(c.s("article"), c.s("name"), c.s("manufacturer"), c.s("supplier"), p, c.s("currency"), c.s("order_date"), c.s("project_name"), "Заказ"))
            }
        }
        val groups = linkedMapOf<String, MutableList<PriceRow>>()
        for (p in list) {
            val key = p.article.trim().uppercase().ifEmpty { p.name.trim().uppercase() }
            if (key.isEmpty()) continue
            groups.getOrPut(key) { mutableListOf() }.add(p)
        }
        val out = mutableListOf<TabRecord>()
        for (key in groups.keys.sorted()) {
            val entries = groups[key] ?: continue
            val sorted = entries.sortedByDescending { parseDate(it.date)?.time ?: 0L }
            val last = sorted.first()
            val best = entries.minByOrNull { it.price } ?: last
            val prev = sorted.getOrNull(1)
            val delta = if (prev != null && prev.price > 0) (last.price - prev.price) / prev.price * 100 else null
            val arrow = if (delta != null) " · ${if (delta >= 0) "▲" else "▼"}${"%.1f".format(if (delta >= 0) delta else -delta)}%" else ""
            val sb = StringBuilder()
            sb.append("Артикул: ${last.article.ifEmpty { "—" }}\nНаименование: ${last.name}\nПроизводитель: ${last.manufacturer}\n")
            sb.append("Последняя цена: ${fmtMoney(last.price)} ${last.currency} (${last.date})\n")
            sb.append("Лучшая цена: ${fmtMoney(best.price)} ${best.currency} (${best.date})\n")
            sb.append("Записей: ${entries.size}")
            if (delta != null) sb.append("\nИзменение к предыдущей: ${"%.1f".format(delta)}%")
            sb.append("\n\nИстория:")
            for (e in sorted.take(30)) sb.append("\n• ${e.date} · ${fmtMoney(e.price)} ${e.currency} · ${e.supplier} · ${e.proj} · ${e.source}")
            out.add(TabRecord("${short(key, 25)} · ${fmtMoney(last.price)} ${last.currency}$arrow", sb.toString()))
        }
        if (out.isEmpty()) out.add(TabRecord("Нет данных", "В базе нет записей с ценами"))
        return out
    }

    // ================= ЗАКАЗЫ =================
    data class OrderBatch(
        val batchId: Int, val label: String, val orderDate: String, val project: String,
        val manufacturer: String, val subproject: String, val kd: String, val paymentDate: String,
        val deliveryDays: Int, val deliveryUnit: String, val minDate: String, val maxDate: String,
        val invoice: String, val supplier: String, val deliveryNumber: String,
        val received: Boolean, val partialReceived: Boolean, val receiptDate: String, val writeOffDate: String,
        val priceRequest: Boolean, val priceRequestNum: Int,
        val status: String, val etaDate: String, val confirmDate: String, val shipDate: String, val tracking: String
    )

    data class OrderItem(
        val id: Int, val article: String, val name: String, val nameEng: String,
        val quantity: Int, val deliveryTerm: Int, val deliveryUnit: String,
        val price: String, val currency: String, val note: String,
        val manufacturer: String, val subproject: String, val kd: String,
        val received: Boolean, val receiptDate: String, val qtyReceived: Double,
        val itemStatus: String
    ) {
        val rest: Double get() = quantity - qtyReceived
        val amount: Double get() = quantity * parsePrice()

        /** Свой парсер: вложенный data class не видит методы DatabaseHelper. */
        private fun parsePrice(): Double {
            val t = price.replace("\u00A0", "").replace(" ", "").replace("'", "")
            val c = t.filter { it.isDigit() || it == ',' || it == '.' || it == '-' }
            if (c.isEmpty()) return 0.0
            val lc = c.lastIndexOf(','); val ld = c.lastIndexOf('.')
            val norm = when {
                lc >= 0 && ld >= 0 -> if (lc > ld) c.replace(".", "").replace(',', '.') else c.replace(",", "")
                lc >= 0 -> c.replace(',', '.')
                else -> c
            }
            return norm.toDoubleOrNull() ?: 0.0
        }
    }

    fun batchOverdue(b: OrderBatch): Boolean {
        if (b.received) return false
        val d = parseDate(b.etaDate.ifEmpty { b.maxDate }) ?: return false
        val today = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }.time
        return d.before(today)
    }


    /** Тема и тело письма по работе План-Факта (как в Windows). */
    fun pfReport(project: String, number: Int): Pair<String, String>? {
        val pid = projectId(project) ?: return null
        val cols = listOf("subproject", "responsible", "start_plan", "start_fact", "duration_qty",
            "duration_unit", "end_plan", "end_fact", "comment", "progress", "is_blocked",
            "delay_reason", "cost_weight", "link_order_batch", "link_spec_id", "remind_date", "notify_days")
            .filter { columnExists("plan_fact", it) }
        val extra = cols.joinToString("") { ", $it" }
        var res: Pair<String, String>? = null
        rows("SELECT id, number, name, work_type, status$extra FROM plan_fact WHERE project_id=? AND number=?",
             arrayOf(pid.toString(), number.toString())) { c ->
            val name = c.s("name"); val sp = c.s("start_plan"); val ep = c.s("end_plan")
            val subject = "$project · $name · план ${sp.ifEmpty { "—" }} — ${ep.ifEmpty { "—" }}"
            val dur = "${fmtMoney(c.d("duration_qty"))} ${c.s("duration_unit")}".trim()
            val link = when {
                c.i("link_order_batch") > 0 -> "Заказ №${c.i("link_order_batch")}"
                c.i("link_spec_id") > 0 -> "Счёт №${c.i("link_spec_id")} (ЗАКУПКИ РОССИЯ)"
                else -> "—"
            }
            val body = buildString {
                append("Проект: $project\nРабота №${c.i("number")}: $name\n\n")
                append("=== Сроки ===\n")
                append("Начало план:       ${sp.ifEmpty { "—" }}\n")
                append("Начало факт:       ${c.s("start_fact").ifEmpty { "—" }}\n")
                append("Выполнение:        ${dur.ifEmpty { "—" }}\n")
                append("Окончание план:    ${ep.ifEmpty { "—" }}\n")
                append("Окончание факт:    ${c.s("end_fact").ifEmpty { "—" }}\n")
                append("Дата напоминания:  ${c.s("remind_date").ifEmpty { "—" }}\n\n")
                append("=== Состояние ===\n")
                append("Подпроект:         ${c.s("subproject").ifEmpty { "—" }}\n")
                append("Тип работ:         ${c.s("work_type").ifEmpty { "—" }}\n")
                append("Ответственный:     ${c.s("responsible").ifEmpty { "—" }}\n")
                append("Статус:            ${c.s("status")}\n")
                append("Выполнение, %:     ${c.i("progress")}\n")
                append("Заблокирована:     ${if (c.i("is_blocked") == 1) "да" else "нет"}\n")
                append("Причина задержки:  ${c.s("delay_reason").ifEmpty { "—" }}\n\n")
                append("=== Прочее ===\n")
                append("Стоимость (вес):   ${fmtMoney(c.d("cost_weight"))} ₽\n")
                append("Связь:             $link\n")
                append("Уведомлять за, дн: ${c.i("notify_days").let { if (it > 0) it else 3 }}\n\n")
                append("Комментарии:\n${c.s("comment").ifEmpty { "—" }}\n\n---\n")
                append("Письмо сформировано приложением «Управление проектами» (Android).")
            }
            res = Pair(subject, body)
        }
        return res
    }

    /** Номер работы из заголовка записи План-Факта: «★ №13 · …». */
    fun pfNumberFromTitle(title: String): Int? =
        Regex("№(\\d+)").find(title)?.groupValues?.get(1)?.toIntOrNull()


    // ================= КОМПЛЕКТЫ / ДУБЛИ / РЕЙТИНГ =================
    private fun artKey(s: String?): String =
        (s ?: "").uppercase().replace(Regex("[\\s\\-./_]"), "")

    /** Недостающие элементы комплектов по заказам проекта. */
    fun bomMissing(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("bom_kits") || !tableExists("bom_items")) {
            return listOf(TabRecord("Комплекты не заданы",
                "Справочник BOM заполняется в Windows: ЗАКАЗЫ → «Комплекты (BOM)».\n" +
                "После заполнения синхронизируйте базу."))
        }
        data class Kit(val id: Int, val name: String, val base: String)
        data class Part(val article: String, val name: String, val per: Double,
                        val unit: String, val optional: Boolean)
        val kits = mutableListOf<Kit>()
        rows("SELECT id, name, base_article FROM bom_kits") { c ->
            kits.add(Kit(c.i("id"), c.s("name"), c.s("base_article")))
        }
        val parts = HashMap<Int, MutableList<Part>>()
        rows("SELECT kit_id, article, name, qty_per, unit, is_optional FROM bom_items") { c ->
            parts.getOrPut(c.i("kit_id")) { mutableListOf() }
                .add(Part(c.s("article"), c.s("name"), c.d("qty_per"),
                          c.s("unit").ifEmpty { "шт" }, c.i("is_optional") == 1))
        }
        val where = if (project != null) "WHERE project_name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        val batches = mutableListOf<Pair<Int, String>>()
        rows("SELECT order_batch_id AS bid, MAX(project_name) AS proj, MAX(supplier) AS sup " +
             "FROM orders $where GROUP BY order_batch_id", args) { c ->
            batches.add(c.i("bid") to "${c.s("proj")} · ${c.s("sup")}")
        }
        var totalMissing = 0
        for ((bid, label) in batches) {
            val items = getOrderItems(bid)
            val have = HashMap<String, Double>()
            for (it in items) {
                val k = artKey(it.article)
                if (k.isNotEmpty()) have[k] = (have[k] ?: 0.0) + it.quantity
            }
            val sb = StringBuilder()
            var n = 0
            for (item in items) {
                val kit = kits.firstOrNull { k -> artKey(k.base) == artKey(item.article) } ?: continue
                for (part in parts[kit.id] ?: emptyList()) {
                    if (part.optional) continue
                    val need = part.per * item.quantity
                    val k = artKey(part.article)
                    val got = if (k.isNotEmpty()) have[k] ?: 0.0
                              else items.filter { x -> part.name.isNotEmpty() &&
                                   x.name.contains(part.name, true) }.sumOf { x -> x.quantity.toDouble() }
                    if (got + 1e-9 < need) {
                        n++
                        sb.append("\n• ${part.article.ifEmpty { part.name }} — нужно ${fmtMoney(need)} " +
                                  "${part.unit}, есть ${fmtMoney(got)} → не хватает ${fmtMoney(need - got)}" +
                                  "\n  комплект «${kit.name}» к ${item.article}")
                    }
                }
            }
            if (n > 0) {
                totalMissing += n
                out.add(TabRecord("⚠ Заказ №$bid · $label · не хватает $n",
                    "Заказ №$bid\n$label\n\nНЕ ХВАТАЕТ:$sb", 0xFFF4CCCCL))
            }
        }
        if (out.isEmpty()) out.add(TabRecord("✓ Комплектность в порядке",
            "По всем заказам обязательные элементы комплектов на месте."))
        else out.add(0, TabRecord("⚠ Всего недостающих позиций: $totalMissing",
            "Заказов с некомплектом: ${out.size}\n\nДобавить недостающее можно в Windows: " +
            "ЗАКАЗЫ → «Комплектность» → «Добавить недостающие позиции».", 0xFFF4CCCCL))
        return out
    }

    /** Артикулы, заказанные в двух и более заказах проекта. */
    fun orderDuplicates(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady()) return out
        data class Row(val bid: Int, val proj: String, val art: String, val name: String,
                       val qty: Int, val date: String, val sup: String, val rec: Boolean)
        val groups = LinkedHashMap<String, MutableList<Row>>()
        val where = if (project != null) "WHERE project_name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT order_batch_id AS bid, project_name AS proj, article, name, quantity, " +
             "order_date, supplier, received FROM orders $where", args) { c ->
            val art = c.s("article"); val k = artKey(art)
            if (k.isEmpty()) return@rows
            groups.getOrPut("${c.s("proj")}|$k") { mutableListOf() }
                .add(Row(c.i("bid"), c.s("proj"), art, c.s("name"), c.i("quantity"),
                         c.s("order_date"), c.s("supplier"), c.i("received") == 1))
        }
        for ((_, list) in groups) {
            val batches = list.map { it.bid }.distinct()
            if (batches.size < 2) continue
            val sb = StringBuilder()
            sb.append("Проект: ${list[0].proj}\nАртикул: ${list[0].art}\n")
            sb.append("Наименование: ${list[0].name}\n")
            sb.append("Заказов: ${batches.size} · всего ${list.sumOf { it.qty }} шт\n\nГде заказан:")
            for (r in list) sb.append("\n• №${r.bid} ×${r.qty} · ${r.date.ifEmpty { "—" }} · " +
                                      "${r.sup}${if (r.rec) " · ПОЛУЧЕНО" else ""}")
            sb.append("\n\nПроверьте, не покупаете ли дважды.")
            out.add(TabRecord("⚠ ${short(list[0].art, 22)} · ${batches.size} заказа · " +
                              "${list.sumOf { it.qty }} шт", sb.toString(), 0xFFFFF2CCL))
        }
        if (out.isEmpty()) out.add(TabRecord("✓ Дублей нет",
            "Ни один артикул не заказан в двух разных заказах."))
        return out
    }

    /** Рейтинг поставщиков: обещано → факт, %% просрочек, рост цен. */
    fun supplierRating(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady()) return out
        val today = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0)
            set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }.time
        class B { var promised: Date? = null; var fact: Date? = null; var received = false }
        class G {
            val batches = HashMap<Int, B>()
            val delays = mutableListOf<Int>()
            var late = 0; var openLate = 0
            val prices = HashMap<String, MutableList<Pair<String, Double>>>()
        }
        val groups = LinkedHashMap<String, G>()
        val hasEta = columnExists("orders", "eta_date")
        val etaSel = if (hasEta) ", MAX(eta_date) AS eta" else ""
        val where = if (project != null) "WHERE project_name=?" else ""
        val args = if (project != null) arrayOf(project) else emptyArray()
        rows("SELECT order_batch_id AS bid, MAX(supplier) AS sup, MAX(max_delivery_date) AS maxd, " +
             "MAX(receipt_date) AS rdate, MAX(received) AS rec$etaSel " +
             "FROM orders $where GROUP BY order_batch_id", args) { c ->
            val sup = c.s("sup").trim().ifEmpty { "— не указан —" }
            val g = groups.getOrPut(sup) { G() }
            val b = g.batches.getOrPut(c.i("bid")) { B() }
            val promised = parseDate(if (hasEta) c.s("eta").ifEmpty { c.s("maxd") } else c.s("maxd"))
            val fact = parseDate(c.s("rdate"))
            if (promised != null) b.promised = promised
            if (fact != null) b.fact = fact
            if (c.i("rec") == 1) b.received = true
        }
        rows("SELECT supplier, article, price, currency, order_date FROM orders $where", args) { c ->
            val sup = c.s("supplier").trim().ifEmpty { "— не указан —" }
            val k = artKey(c.s("article")); val price = parseNum(c.s("price"))
            if (k.isEmpty() || price <= 0) return@rows
            val g = groups.getOrPut(sup) { G() }
            g.prices.getOrPut(k) { mutableListOf() }
                .add(c.s("order_date") to price * getRate(c.s("currency")))
        }
        data class Res(val sup: String, val orders: Int, val closed: Int, val late: Int,
                       val pct: Double, val med: Int?, val avg: Double?, val worst: Int?,
                       val open: Int, val grow: Double?, val items: Int)
        val res = mutableListOf<Res>()
        for ((sup, g) in groups) {
            for ((_, b) in g.batches) {
                val pr = b.promised
                if (b.received && pr != null && b.fact != null) {
                    val d = daysBetween(b.fact!!, pr)
                    g.delays.add(d); if (d > 0) g.late++
                } else if (!b.received && pr != null && pr.before(today)) g.openLate++
            }
            val ds = g.delays.sorted()
            val growth = mutableListOf<Double>()
            for ((_, series) in g.prices) {
                if (series.size < 2) continue
                val sorted = series.sortedBy { it.first }
                val first = sorted.first().second; val last = sorted.last().second
                if (first > 0) growth.add((last - first) / first * 100)
            }
            res.add(Res(sup, g.batches.size, ds.size, g.late,
                if (ds.isNotEmpty()) g.late * 100.0 / ds.size else 0.0,
                if (ds.isNotEmpty()) ds[ds.size / 2] else null,
                if (ds.isNotEmpty()) ds.average() else null, ds.maxOrNull(), g.openLate,
                if (growth.isNotEmpty()) growth.average() else null, growth.size))
        }
        res.sortWith(compareByDescending<Res> { it.open }.thenByDescending { it.pct })
        for (r in res) {
            val color = when {
                r.open > 0 || r.pct >= 50 -> 0xFFF4CCCCL
                r.pct >= 20 || (r.grow ?: 0.0) >= 15 -> 0xFFFFF2CCL
                r.closed > 0 && r.late == 0 -> 0xFFD9EAD3L
                else -> 0L
            }
            val sb = StringBuilder()
            sb.append("Поставщик: ${r.sup}\nЗаказов: ${r.orders}\n")
            sb.append("Закрыто (получено с датами): ${r.closed}\n")
            sb.append("Просрочено: ${r.late} (${"%.1f".format(r.pct)}%)\n")
            if (r.med != null) sb.append("Просрочка медиана: ${r.med} дн\n")
            if (r.avg != null) sb.append("Просрочка средняя: ${"%.1f".format(r.avg)} дн\n")
            if (r.worst != null) sb.append("Худшая просрочка: ${r.worst} дн\n")
            sb.append("Открытых просроченных заказов: ${r.open}\n")
            if (r.grow != null) sb.append("Рост цен: ${"%+.1f".format(r.grow)}% " +
                                          "(по ${r.items} артикулам)\n")
            sb.append("\nОбещано — ETA или Max дата поставки; факт — дата получения.")
            out.add(TabRecord("${r.sup} · просрочек ${"%.0f".format(r.pct)}%" +
                              (if (r.open > 0) " · ⚠ ${r.open} открытых" else "") +
                              (if (r.grow != null) " · цены ${"%+.0f".format(r.grow)}%" else ""),
                sb.toString(), color))
        }
        if (out.isEmpty()) out.add(TabRecord("Нет данных", "В базе нет заказов с поставщиками"))
        return out
    }


    // ================= ВЛОЖЕНИЯ / КАЛЕНДАРЬ ПОСТАВЩИКА =================
    data class ItemFile(val id: Int, val kind: String, val title: String,
                        val path: String, val url: String, val size: Int,
                        val added: String, val note: String)

    fun itemFiles(entity: String, entityId: Int): List<ItemFile> {
        val out = mutableListOf<ItemFile>()
        if (!isDatabaseReady() || !tableExists("item_files")) return out
        rows("SELECT id, kind, title, path, url, size, added_at, note FROM item_files " +
             "WHERE entity=? AND entity_id=? ORDER BY kind, id",
             arrayOf(entity, entityId.toString())) { c ->
            out.add(ItemFile(c.i("id"), c.s("kind"), c.s("title"), c.s("path"), c.s("url"),
                             c.i("size"), c.s("added_at"), c.s("note")))
        }
        return out
    }

    fun filesCount(entity: String, entityId: Int): Int = itemFiles(entity, entityId).size

    fun supplierCountry(supplier: String): String {
        val sup = supplier.trim()
        if (!isDatabaseReady() || sup.isEmpty()) return "Россия"
        if (tableExists("supplier_country")) {
            var found = ""
            rows("SELECT country FROM supplier_country WHERE supplier=?", arrayOf(sup)) { c ->
                found = c.s("country")
            }
            if (found.isNotEmpty()) return found
        }
        val low = sup.lowercase()
        return when {
            listOf("китай", "china", "co.,ltd", "co., ltd", "shenzhen", "shanghai")
                .any { low.contains(it) } -> "Китай"
            listOf("turkey", "türkiye", "турци", " san. ", " tic. ", "a.ş")
                .any { low.contains(it) } -> "Турция"
            listOf("gmbh", "герман", "germany", " ag ", "siemens", "festo")
                .any { low.contains(it) } -> "Германия"
            else -> "Россия"
        }
    }

    private fun holidaySet(country: String): Set<String> {
        val out = HashSet<String>()
        if (!isDatabaseReady() || !tableExists("supplier_holidays")) return out
        rows("SELECT date FROM supplier_holidays WHERE country=?", arrayOf(country)) { c ->
            val d = c.s("date").trim()
            if (d.isNotEmpty()) out.add(d)
        }
        return out
    }

    fun isWorkday(d: Date, country: String): Boolean {
        val cal = Calendar.getInstance(); cal.time = d
        val dow = cal.get(Calendar.DAY_OF_WEEK)
        if (dow == Calendar.SATURDAY || dow == Calendar.SUNDAY) return false
        val hs = holidaySet(country)
        val short = SimpleDateFormat("dd.MM", Locale.getDefault()).format(d)
        val full = SimpleDateFormat("dd.MM.yyyy", Locale.getDefault()).format(d)
        return short !in hs && full !in hs
    }

    /** Срок с учётом выходных и праздников страны поставщика. */
    fun calcDateCountry(baseStr: String?, term: Int, unit: String?, country: String): String {
        val base = parseDate(baseStr) ?: return ""
        if (term <= 0) return ""
        val cal = Calendar.getInstance(); cal.time = base
        when (unit) {
            "Недели" -> cal.add(Calendar.DAY_OF_MONTH, term * 7)
            "Месяцы" -> cal.add(Calendar.MONTH, term)
            "Рабочие дни" -> {
                var added = 0; var guard = 0
                while (added < term && guard < 5000) {
                    cal.add(Calendar.DAY_OF_MONTH, 1)
                    if (isWorkday(cal.time, country)) added++
                    guard++
                }
            }
            else -> cal.add(Calendar.DAY_OF_MONTH, term)
        }
        var guard = 0
        while (!isWorkday(cal.time, country) && guard < 60) {
            cal.add(Calendar.DAY_OF_MONTH, 1); guard++
        }
        return SimpleDateFormat("dd.MM.yyyy", Locale.getDefault()).format(cal.time)
    }

    /** Пересчёт дат заказа по календарю поставщика: min/max с учётом праздников. */
    fun orderDatesByCountry(b: OrderBatch): String {
        val country = supplierCountry(b.supplier)
        val base = b.paymentDate.ifEmpty { b.orderDate }
        if (base.isEmpty()) return "Календарь «$country»: нет даты оплаты/заказа для расчёта"
        val items = getOrderItems(b.batchId)
        val terms = items.filter { it.deliveryTerm > 0 }
        val sb = StringBuilder("Календарь поставщика: $country\n")
        val deliveryEnd = calcDateCountry(base, b.deliveryDays, b.deliveryUnit, country)
        sb.append("Доставка ${b.deliveryDays} ${b.deliveryUnit} от $base → ${deliveryEnd.ifEmpty { "—" }}\n")
        if (terms.isEmpty()) {
            sb.append("Сроки позиций не заданы")
            return sb.toString()
        }
        val ends = terms.mapNotNull { item ->
            val d = calcDateCountry(base, item.deliveryTerm, item.deliveryUnit, country)
            parseDate(d)?.let { it to item }
        }
        if (ends.isEmpty()) return sb.toString()
        val mn = ends.minByOrNull { it.first.time }!!
        val mx = ends.maxByOrNull { it.first.time }!!
        sb.append("Min по календарю: ${fmtDate(mn.first)} (${short(mn.second.article, 18)})\n")
        sb.append("Max по календарю: ${fmtDate(mx.first)} (${short(mx.second.article, 18)})\n")
        val planMax = parseDate(b.maxDate)
        if (planMax != null) {
            val shift = daysBetween(mx.first, planMax)
            if (shift != 0) sb.append("Сдвиг к плану: ${if (shift > 0) "+" else ""}$shift дн " +
                                      "(праздники и выходные $country)")
            else sb.append("Совпадает с планом")
        }
        return sb.toString()
    }

    fun holidaysReport(country: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("supplier_holidays")) {
            return listOf(TabRecord("Календарь не заполнен",
                "Заполняется в Windows: ЗАКАЗЫ → «Календарь поставщика».\n" +
                "После заполнения синхронизируйте базу."))
        }
        val byCountry = LinkedHashMap<String, MutableList<Pair<String, String>>>()
        val where = if (country != null) "WHERE country=?" else ""
        val args = if (country != null) arrayOf(country) else emptyArray()
        rows("SELECT country, date, name FROM supplier_holidays $where ORDER BY country, date", args) { c ->
            byCountry.getOrPut(c.s("country")) { mutableListOf() }.add(c.s("date") to c.s("name"))
        }
        val today = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0)
            set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }.time
        for ((cn, list) in byCountry) {
            val sb = StringBuilder("Страна: $cn\nПраздников: ${list.size}\n")
            sb.append("\nБлижайшие нерабочие дни (30 дней вперёд):")
            var shown = 0
            val cal = Calendar.getInstance(); cal.time = today
            for (i in 0..30) {
                val d = cal.time
                if (!isWorkday(d, cn)) {
                    val key = SimpleDateFormat("dd.MM", Locale.getDefault()).format(d)
                    val full = SimpleDateFormat("dd.MM.yyyy", Locale.getDefault()).format(d)
                    val nm = list.firstOrNull { it.first == key || it.first == full }?.second
                        ?: "выходной"
                    sb.append("\n• $full · $nm")
                    shown++
                }
                cal.add(Calendar.DAY_OF_MONTH, 1)
            }
            if (shown == 0) sb.append("\n(нет)")
            sb.append("\n\nВсе даты:")
            for ((d, nm) in list) sb.append("\n• $d · $nm")
            sb.append("\n\nДД.ММ — ежегодно, полная дата — только в этом году.")
            out.add(TabRecord("$cn · ${list.size} праздников", sb.toString()))
        }
        if (out.isEmpty()) out.add(TabRecord("Нет данных", "Праздники не заданы"))
        else {
            val sups = LinkedHashMap<String, String>()
            rows("SELECT DISTINCT supplier FROM orders WHERE supplier IS NOT NULL AND supplier!=''") { c ->
                val sup = c.s("supplier")
                sups[sup] = supplierCountry(sup)
            }
            val sb = StringBuilder("Страна поставщика (влияет на расчёт сроков):")
            for ((sup, cn) in sups) sb.append("\n• $sup → $cn")
            out.add(0, TabRecord("🌍 Поставщики и страны (${sups.size})", sb.toString()))
        }
        return out
    }


    // ================= ТРАНСПОРТ · ОСНАСТКА · ЗАВИСИМОСТИ =================
    private fun trNum(v: Any?): Double {
        if (v == null) return 0.0
        val s = v.toString().replace(" ", "").replace("\u00a0", "").replace(",", ".").trim()
        return s.toDoubleOrNull() ?: 0.0
    }

    private fun trQty(v: Double): String =
        if (v == v.toLong().toDouble()) v.toLong().toString() else String.format("%.3f", v).trimEnd('0').trimEnd('.')

    private fun trMoney(v: Double): String = String.format("%,.2f", v).replace(',', ' ') + " ₽"

    private fun trDate(s: String?): String {
        val t = (s ?: "").trim()
        if (t.isEmpty()) return "—"
        val fmts = listOf("dd-MM-yy", "dd.MM.yyyy", "dd.MM.yy", "yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd")
        for (f in fmts) {
            try {
                val d = java.text.SimpleDateFormat(f, java.util.Locale.getDefault()).parse(t)
                if (d != null) return java.text.SimpleDateFormat("dd-MM-yy", java.util.Locale.getDefault()).format(d)
            } catch (e: Exception) { }
        }
        return t
    }

    private fun trTime(s: String?): String {
        val t = (s ?: "").trim()
        val m = Regex("^(\\d{1,2})[:.](\\d{2})").find(t) ?: return if (t.isEmpty()) "—" else t
        return m.groupValues[1].toInt().toString() + ":" + m.groupValues[2]
    }

    private fun trOrgField(name: String, field: String): String {
        if (!tableExists("transport_orgs") || name.isEmpty()) return ""
        var out = ""
        rows("SELECT $field AS v FROM transport_orgs WHERE name=?", arrayOf(name)) { c -> out = c.s("v") }
        return out
    }

    private fun trOrgList(orgId: Int, table: String, col: String): List<String> {
        val out = mutableListOf<String>()
        if (!tableExists(table)) return out
        rows("SELECT $col AS v FROM $table WHERE org_id=? ORDER BY $col", arrayOf(orgId.toString())) { c ->
            val v = c.s("v"); if (v.isNotEmpty()) out.add(v)
        }
        return out
    }

    data class TrPlace(val id: Int, val name: String, val weight: Double,
                       val len: Double, val wid: Double, val hei: Double, val note: String)

    private fun trPlaces(oid: Int): List<TrPlace> {
        val out = mutableListOf<TrPlace>()
        if (!tableExists("transport_items")) return out
        val hasPos = try {
            var p = false
            rows("PRAGMA table_info(transport_items)") { c -> if (c.s("name") == "pos") p = true }
            p
        } catch (e: Exception) { false }
        val order = if (hasPos) "pos, id" else "id"
        rows("SELECT id,name,weight,length,width,height,note FROM transport_items " +
             "WHERE order_id=? ORDER BY $order", arrayOf(oid.toString())) { c ->
            out.add(TrPlace(c.i("id"), c.s("name"), c.d("weight"), c.d("length"),
                            c.d("width"), c.d("height"), c.s("note")))
        }
        return out
    }

    /** ЗАКАЗ ТРАНСПОРТА: заявки с местами, габаритами, ИНН и итогами. */
    fun transportReport(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("transport_orders")) {
            return listOf(TabRecord("Транспорт не заполнен",
                "Заполняется в Windows: кнопка «ЗАКАЗ ТРАНСПОРТА».\nПосле заполнения синхронизируйте базу."))
        }
        val where = if (!project.isNullOrEmpty()) "WHERE project_name=?" else ""
        val args = if (!project.isNullOrEmpty()) arrayOf(project) else emptyArray()
        var totalW = 0.0; var totalV = 0.0; var totalN = 0
        rows("SELECT * FROM transport_orders $where ORDER BY id DESC", args) { c ->
            val oid = c.i("id")
            val fo = c.s("from_org"); val to = c.s("to_org")
            val fi = trOrgField(fo, "inn"); val ti = trOrgField(to, "inn")
            val places = trPlaces(oid)
            var w = 0.0; var v = 0.0; var lsum = 0.0; var mw = 0.0; var mh = 0.0
            for (p in places) {
                w += p.weight; v += p.len * p.wid * p.hei; lsum += p.len
                if (p.wid > mw) mw = p.wid
                if (p.hei > mh) mh = p.hei
            }
            totalW += w; totalV += v; totalN += places.size
            val sb = StringBuilder()
            sb.append("ЗАЯВКА №").append(oid).append("\n")
            sb.append("Дата заказа: ").append(trDate(c.s("order_date"))).append("\n")
            sb.append("Плательщик: ").append(c.s("payer")).append("\n")
            sb.append("Дата отправки: ").append(trDate(c.s("ship_date")))
              .append("   Время подачи: ").append(trTime(c.s("ship_time"))).append("\n")
            sb.append("Тип отправки: ").append(c.s("send_type")).append("\n")
            sb.append("Доставка: ").append(c.s("delivery")).append("\n")
            sb.append("Упаковка: ").append(c.s("packing")).append("\n")
            sb.append("Тип машины: ").append(c.s("truck_type")).append("\n")
            sb.append("ПРОЕКТ: ").append(c.s("project_name").ifEmpty { "без проекта" }).append("\n")
            sb.append("\nЗАБРАТЬ ГРУЗ\n")
            sb.append("Организация: ").append(fo).append("\n")
            sb.append("ИНН: ").append(fi.ifEmpty { "—" }).append("\n")
            sb.append("Адрес: ").append(c.s("from_addr")).append("\n")
            sb.append("Контакт: ").append(c.s("from_contact")).append("\n")
            sb.append("Телефон: ").append(c.s("from_phone")).append("\n")
            sb.append("\nОТДАТЬ ГРУЗ\n")
            sb.append("Организация: ").append(to).append("\n")
            sb.append("ИНН: ").append(ti.ifEmpty { "—" }).append("\n")
            sb.append("Адрес: ").append(c.s("to_addr")).append("\n")
            sb.append("Контакт: ").append(c.s("to_contact")).append("\n")
            sb.append("Телефон: ").append(c.s("to_phone")).append("\n")
            sb.append("\nРАЗМЕРЫ (порядок погрузки)\n")
            if (places.isEmpty()) sb.append("— места не заданы —\n")
            for ((idx, p) in places.withIndex()) {
                sb.append(idx + 1).append(". ").append(p.name).append("\n")
                sb.append("   ").append(trQty(p.weight)).append(" кг · ")
                  .append(trQty(p.len)).append("×").append(trQty(p.wid)).append("×")
                  .append(trQty(p.hei)).append(" м · объём ")
                  .append(trQty(p.len * p.wid * p.hei)).append(" м³")
                if (p.note.isNotEmpty()) sb.append(" · ").append(p.note)
                sb.append("\n")
            }
            sb.append("\nИтого: мест ").append(places.size).append(" · вес ").append(trQty(w))
              .append(" кг · объём ").append(trQty(v)).append(" м³\n")
            sb.append("Сумма длин ").append(trQty(lsum)).append(" м · макс Ш×В ")
              .append(trQty(mw)).append("×").append(trQty(mh)).append(" м\n")
            val dr = c.s("driver")
            if (dr.isNotEmpty()) {
                sb.append("\nВОДИТЕЛЬ И АВТО\n").append(dr).append("\n")
                sb.append("Телефон: ").append(c.s("driver_phone")).append("\n")
                if (c.s("driver_passport").isNotEmpty())
                    sb.append("Паспорт: ").append(c.s("driver_passport")).append("\n")
                if (c.s("driver_license").isNotEmpty())
                    sb.append("ВУ: ").append(c.s("driver_license")).append("\n")
                sb.append("Авто: ").append(c.s("car_model")).append(" ")
                  .append(c.s("car_number")).append("\n")
            }
            if (c.s("note").isNotEmpty()) sb.append("\nКомментарии:\n").append(c.s("note")).append("\n")
            if (c.s("driver_note").isNotEmpty())
                sb.append("\nКомментарии для водителя:\n").append(c.s("driver_note")).append("\n")
            out.add(TabRecord(
                "№$oid · ${trDate(c.s("ship_date"))} · ${short(to.ifEmpty { fo }, 22)} · ${trQty(w)} кг",
                sb.toString()))
        }
        if (out.isEmpty()) {
            out.add(TabRecord("Заявок нет", "В этом проекте заявок на транспорт нет."))
        } else {
            out.add(0, TabRecord("🚚 Итого по транспорту (${out.size})",
                "Заявок: ${out.size}\nМест всего: $totalN\nВес всего: ${trQty(totalW)} кг\n" +
                "Объём всего: ${trQty(totalV)} м³\n\n" +
                "Заявки создаются в Windows: «ЗАКАЗ ТРАНСПОРТА».\n" +
                "Текст заявки можно выделить и переслать водителю."))
        }
        return out
    }

    /** Справочники транспорта: организации с реквизитами, адреса, контакты, водители, машины. */
    fun transportDirs(): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("transport_orgs")) {
            return listOf(TabRecord("Справочники пусты", "Заполняются в Windows: «ЗАКАЗ ТРАНСПОРТА» → «Организации»."))
        }
        rows("SELECT * FROM transport_orgs ORDER BY name COLLATE NOCASE") { c ->
            val oid = c.i("id"); val nm = c.s("name")
            val sb = StringBuilder("Организация: $nm\n")
            sb.append("ИНН: ").append(c.s("inn").ifEmpty { "—" }).append("\n")
            sb.append("КПП: ").append(c.s("kpp").ifEmpty { "—" }).append("\n")
            sb.append("ОГРН: ").append(c.s("ogrn").ifEmpty { "—" }).append("\n")
            val la = c.s("legal_address")
            if (la.isNotEmpty()) sb.append("Юр. адрес: ").append(la).append("\n")
            val addrs = trOrgList(oid, "transport_addresses", "address")
            sb.append("\nАдреса (${addrs.size}):")
            if (addrs.isEmpty()) sb.append("\n— нет —")
            for (a in addrs) sb.append("\n• ").append(a)
            sb.append("\n\nКонтакты:")
            var nc = 0
            rows("SELECT name,phone,position FROM transport_contacts WHERE org_id=? ORDER BY name COLLATE NOCASE",
                 arrayOf(oid.toString())) { k ->
                nc++
                sb.append("\n• ").append(k.s("name"))
                if (k.s("phone").isNotEmpty()) sb.append(" · ").append(k.s("phone"))
                if (k.s("position").isNotEmpty()) sb.append(" · ").append(k.s("position"))
            }
            if (nc == 0) sb.append("\n— нет —")
            out.add(TabRecord("$nm · ИНН ${c.s("inn").ifEmpty { "—" }}", sb.toString()))
        }
        if (tableExists("transport_drivers")) {
            val sb = StringBuilder("Водители (запоминаются автоматически):")
            var n = 0
            rows("SELECT * FROM transport_drivers ORDER BY name COLLATE NOCASE") { c ->
                n++
                sb.append("\n\n• ").append(c.s("name"))
                if (c.s("phone").isNotEmpty()) sb.append("\n  тел: ").append(c.s("phone"))
                if (c.s("car_model").isNotEmpty() || c.s("car_number").isNotEmpty())
                    sb.append("\n  авто: ").append(c.s("car_model")).append(" ").append(c.s("car_number"))
                if (c.s("license").isNotEmpty()) sb.append("\n  ВУ: ").append(c.s("license"))
            }
            if (n > 0) out.add(TabRecord("👤 Водители ($n)", sb.toString()))
        }
        if (tableExists("transport_cars")) {
            val sb = StringBuilder("Машины:")
            var n = 0
            rows("SELECT * FROM transport_cars ORDER BY number COLLATE NOCASE") { c ->
                n++; sb.append("\n• ").append(c.s("number"))
                if (c.s("model").isNotEmpty()) sb.append(" · ").append(c.s("model"))
            }
            if (n > 0) out.add(TabRecord("🚛 Машины ($n)", sb.toString()))
        }
        for ((t, title) in listOf("transport_payers" to "Плательщики",
                                 "transport_send_types" to "Типы отправки",
                                 "transport_deliveries" to "Типы доставки",
                                 "transport_truck_types" to "Типы машин")) {
            if (!tableExists(t)) continue
            val sb = StringBuilder("$title:")
            var n = 0
            rows("SELECT name FROM $t ORDER BY name COLLATE NOCASE") { c ->
                n++; sb.append("\n• ").append(c.s("name"))
            }
            if (n > 0) out.add(TabRecord("$title ($n)", sb.toString()))
        }
        if (out.isEmpty()) out.add(TabRecord("Нет данных", "Справочники не заполнены"))
        return out
    }

    /** Расчёт оснастки: себестоимость по ставкам, коэффициенты, НДС. */
    fun toolingReport(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("tooling_items")) {
            return listOf(TabRecord("Расчёт оснастки не заполнен",
                "Заполняется в Windows: кнопка «Расчёт оснастки».\nПосле заполнения синхронизируйте базу."))
        }
        val s = HashMap<String, Double>()
        val def = mapOf("rate_day" to 7500.0, "rate_clamp" to 10000.0, "rate_pneum" to 105000.0,
                        "rate_motor" to 250000.0, "rate_kg" to 300.0, "rate_hour_mach" to 5000.0,
                        "rate_hour_ass" to 5000.0, "rate_scan" to 7500.0,
                        "coef_cost" to 1.25, "coef_sale" to 2.0, "vat" to 22.0)
        for ((k, v) in def) s[k] = v
        if (tableExists("tooling_settings")) {
            rows("SELECT * FROM tooling_settings WHERE id=1") { c ->
                for (k in def.keys) { val v = c.d(k); if (v != 0.0) s[k] = v }
            }
        }
        val cust = HashMap<Int, String>(); val mgr = HashMap<Int, String>()
        if (tableExists("customers")) rows("SELECT id,name FROM customers") { c -> cust[c.i("id")] = c.s("name") }
        if (tableExists("managers")) rows("SELECT id,name FROM managers") { c -> mgr[c.i("id")] = c.s("name") }
        val where = if (!project.isNullOrEmpty()) "WHERE project_name=?" else ""
        val args = if (!project.isNullOrEmpty()) arrayOf(project) else emptyArray()
        var sumSale = 0.0; var sumCost = 0.0
        rows("SELECT * FROM tooling_items $where ORDER BY number, id", args) { c ->
            val cd = c.d("c_days") * s.getValue("rate_day")
            val cl = c.d("cl_qty") * s.getValue("rate_clamp")
            val pn = c.d("pn_qty") * s.getValue("rate_pneum")
            val mo = c.d("mo_qty") * s.getValue("rate_motor")
            val mt = c.d("mt_kg") * s.getValue("rate_kg")
            val ma = c.d("ma_h") * s.getValue("rate_hour_mach")
            val asm = c.d("as_h") * s.getValue("rate_hour_ass")
            val sc = c.d("sc_days") * s.getValue("rate_scan")
            val paint = c.d("paint")
            val total = cd + cl + pn + mo + mt + ma + asm + sc + paint
            val tc = total * s.getValue("coef_cost")
            val sale = tc * s.getValue("coef_sale")
            val vat = sale * (1 + s.getValue("vat") / 100.0)
            sumCost += total; sumSale += sale
            val sb = StringBuilder()
            sb.append("ПОЗИЦИЯ №").append(c.i("number")).append(" · ").append(c.s("name")).append("\n")
            sb.append("Изготовление: ").append(c.s("make")).append("\n")
            sb.append("Заказчик: ").append(cust[c.i("customer_id")] ?: "—").append("\n")
            sb.append("Менеджер: ").append(mgr[c.i("manager_id")] ?: "—").append("\n")
            sb.append("Проект: ").append(c.s("project_name").ifEmpty { "без проекта" }).append("\n")
            sb.append("\nРАСЧЁТ СЕБЕСТОИМОСТИ\n")
            sb.append("Конструктор: ").append(trQty(c.d("c_days"))).append(" дн × ")
              .append(trMoney(s.getValue("rate_day"))).append(" = ").append(trMoney(cd)).append("\n")
            sb.append("Прижимы: ").append(trQty(c.d("cl_qty"))).append(" шт = ").append(trMoney(cl)).append("\n")
            sb.append("Пневматика: ").append(trQty(c.d("pn_qty"))).append(" шт = ").append(trMoney(pn)).append("\n")
            sb.append("Мотор: ").append(trQty(c.d("mo_qty"))).append(" шт = ").append(trMoney(mo)).append("\n")
            sb.append("Металл: ").append(trQty(c.d("mt_kg"))).append(" кг = ").append(trMoney(mt)).append("\n")
            sb.append("Обработка: ").append(trQty(c.d("ma_h"))).append(" ч = ").append(trMoney(ma)).append("\n")
            sb.append("Сборка: ").append(trQty(c.d("as_h"))).append(" ч = ").append(trMoney(asm)).append("\n")
            sb.append("3D сканирование: ").append(trQty(c.d("sc_days"))).append(" дн = ").append(trMoney(sc)).append("\n")
            sb.append("Покраска: ").append(trMoney(paint)).append("\n")
            sb.append("\nИтого с/с: ").append(trMoney(total)).append("\n")
            sb.append("С коэфф ").append(trQty(s.getValue("coef_cost"))).append(": ").append(trMoney(tc)).append("\n")
            sb.append("Продажа без НДС (×").append(trQty(s.getValue("coef_sale"))).append("): ")
              .append(trMoney(sale)).append("\n")
            sb.append("Цена с НДС ").append(trQty(s.getValue("vat"))).append("%: ").append(trMoney(vat)).append("\n")
            sb.append("\nСрок: ").append(trQty(c.d("term_qty"))).append(" ").append(c.s("term_unit")).append("\n")
            if (c.s("note").isNotEmpty()) sb.append("Примечание: ").append(c.s("note"))
            out.add(TabRecord("№${c.i("number")} · ${short(c.s("name"), 22)} · ${trMoney(sale)}", sb.toString()))
        }
        if (out.isEmpty()) out.add(TabRecord("Позиций нет", "В этом проекте расчётов оснастки нет."))
        else out.add(0, TabRecord("🧮 Итого по оснастке (${out.size})",
            "Позиций: ${out.size}\nСебестоимость: ${trMoney(sumCost)}\n" +
            "Продажа без НДС: ${trMoney(sumSale)}\n" +
            "Продажа с НДС: ${trMoney(sumSale * (1 + s.getValue("vat") / 100.0))}\n\n" +
            "Ставки и коэффициенты задаются в Windows: «Расчёт оснастки» → «Настройки»."))
        return out
    }

    /** Зависимости сроков План-Факта: FS/SS/FF/SF + задержка. */
    fun pfLinksReport(project: String?): List<TabRecord> {
        val out = mutableListOf<TabRecord>()
        if (!isDatabaseReady() || !tableExists("plan_fact_links")) {
            return listOf(TabRecord("Зависимости не заданы",
                "Задаются в Windows: План-Факт → «Зависимости…» или выделите 2 работы → «Связать FS»."))
        }
        var pid = 0
        if (!project.isNullOrEmpty()) {
            rows("SELECT id FROM projects WHERE name=?", arrayOf(project)) { c -> pid = c.i("id") }
        }
        val works = HashMap<Int, String>()
        val wargs = if (pid > 0) arrayOf(pid.toString()) else emptyArray()
        val wwhere = if (pid > 0) "WHERE project_id=?" else ""
        rows("SELECT id,number,name,start_plan,end_plan FROM plan_fact $wwhere", wargs) { c ->
            works[c.i("id")] = "№${c.i("number")} ${c.s("name")}"
        }
        val largs = if (pid > 0) arrayOf(pid.toString()) else emptyArray()
        val lwhere = if (pid > 0) "WHERE project_id=?" else ""
        val adj = HashMap<Int, MutableList<Int>>()
        var n = 0
        val sb = StringBuilder("Зависимости сроков (FS: начало ≥ окончание предшественника)\n")
        rows("SELECT * FROM plan_fact_links $lwhere ORDER BY id", largs) { c ->
            val w = c.i("work_id"); val p = c.i("depends_on")
            val wn = works[w]; val pn = works[p]
            if (wn != null && pn != null) {
                n++
                val t = c.s("link_type").ifEmpty { "FS" }.uppercase()
                val lag = c.i("lag_days")
                val eff = when (t) {
                    "SS" -> "начало ≥ начало предшественника"
                    "FF" -> "окончание ≥ окончание предшественника"
                    "SF" -> "окончание ≥ начало предшественника"
                    else -> "начало ≥ окончание предшественника"
                }
                sb.append("\n").append(n).append(". ").append(wn).append("\n   ← ").append(pn)
                  .append("\n   тип ").append(t).append(" · ").append(eff)
                if (lag != 0) sb.append(" + ").append(lag).append(" дн")
                sb.append("\n")
                adj.getOrPut(p) { mutableListOf() }.add(w)
            }
        }
        if (n == 0) {
            out.add(TabRecord("Зависимостей нет", "Для этого проекта связи не заданы."))
            return out
        }
        out.add(TabRecord("🔗 Зависимости ($n)", sb.toString()))
        val chain = StringBuilder("Цепочки исполнения (от работ без предшественников):\n")
        val hasPred = HashSet<Int>()
        for ((_, lst) in adj) for (x in lst) hasPred.add(x)
        var shown = 0
        for ((root, _) in adj) {
            if (root in hasPred) continue
            shown++
            chain.append("\n").append(works[root] ?: "№$root")
            var cur = root; var depth = 0
            val seen = HashSet<Int>()
            while (depth < 30) {
                val nxt = adj[cur]?.firstOrNull() ?: break
                if (nxt in seen) { chain.append("\n  ⚠ ЦИКЛ"); break }
                seen.add(nxt)
                chain.append("\n  → ").append(works[nxt] ?: "№$nxt")
                cur = nxt; depth++
            }
        }
        if (shown == 0) chain.append("\n(все работы имеют предшественников — проверьте циклы)")
        out.add(TabRecord("⛓ Цепочки ($shown)", chain.toString()))
        return out
    }

    fun getDistinctProjects(): List<String> = distinctValues("project_name")
    fun getDistinctManufacturers(): List<String> = distinctValues("manufacturer")
    fun getDistinctDeliveryNumbers(): List<String> = distinctValues("delivery_number")

    /** Итог заказа: Σ(кол-во × цена) по валютам + сумма в рублях. */
    fun orderTotal(batchId: Int): String {
        val per = linkedMapOf<String, Double>()
        for (it in getOrderItems(batchId)) {
            val cur = normCurrency(it.currency)
            per[cur] = (per[cur] ?: 0.0) + it.amount
        }
        if (per.isEmpty()) return "Позиций: 0 · суммы не заполнены"
        var rub = 0.0
        val parts = mutableListOf<String>()
        for ((cur, v) in per) {
            if (v == 0.0) continue
            parts.add("$cur ${fmtMoney(v)}")
            rub += v * getRate(cur)
        }
        val n = getOrderItems(batchId).size
        return "Позиций: $n · " + parts.joinToString(" · ") + " · ИТОГО в ₽: ${fmtMoney(rub)}"
    }

    private fun distinctValues(column: String): List<String> {
        val list = mutableListOf("Все")
        if (!isDatabaseReady()) return list
        rows("SELECT DISTINCT $column FROM orders WHERE $column IS NOT NULL AND $column != '' ORDER BY $column") { list.add(it.s(column)) }
        return list
    }

    fun getOrderBatches(): List<OrderBatch> {
        val list = mutableListOf<OrderBatch>()
        if (!isDatabaseReady()) return list
        val opt = listOf("status" to "st", "eta_date" to "eta", "confirm_date" to "cd",
                         "ship_date" to "sd", "tracking" to "tr", "partial_received" to "part")
            .filter { columnExists("orders", it.first) }
            .joinToString("") { ", MAX(${it.first}) AS ${it.second}" }
        rows("SELECT order_batch_id AS bid, MAX(order_date) AS od, MAX(project_name) AS proj, MAX(manufacturer) AS man, MAX(subproject) AS sub, MAX(kd) AS kd, MAX(payment_date) AS pd, MAX(delivery_days) AS dd, MAX(delivery_unit_order) AS du, MAX(min_delivery_date) AS mind, MAX(max_delivery_date) AS maxd, MAX(invoice_number) AS inv, MAX(supplier) AS sup, MAX(delivery_number) AS dn, MAX(received) AS rec, MAX(receipt_date) AS rdate, MAX(write_off_date) AS wdate, MAX(price_request) AS pr, MAX(price_request_num) AS prn$opt FROM orders GROUP BY order_batch_id ORDER BY order_batch_id DESC") { c ->
            val pr = c.i("pr") == 1; val prn = c.i("prn")
            list.add(OrderBatch(
                batchId = c.i("bid"), label = if (pr && prn > 0) "Z$prn" else c.s("bid"),
                orderDate = c.s("od"), project = c.s("proj"), manufacturer = c.s("man"),
                subproject = c.s("sub"), kd = c.s("kd"), paymentDate = c.s("pd"),
                deliveryDays = c.i("dd"), deliveryUnit = c.s("du"),
                minDate = c.s("mind"), maxDate = c.s("maxd"),
                invoice = c.s("inv"), supplier = c.s("sup"), deliveryNumber = c.s("dn"),
                received = c.i("rec") == 1, partialReceived = c.i("part") == 1,
                receiptDate = c.s("rdate"), writeOffDate = c.s("wdate"),
                priceRequest = pr, priceRequestNum = prn,
                status = c.s("st"), etaDate = c.s("eta"), confirmDate = c.s("cd"),
                shipDate = c.s("sd"), tracking = c.s("tr")
            ))
        }
        return list
    }

    fun getOrderItems(batchId: Int): List<OrderItem> {
        val list = mutableListOf<OrderItem>()
        val opt = StringBuilder()
        if (columnExists("orders", "qty_received")) opt.append(", IFNULL(qty_received,0) AS qrec")
        if (columnExists("orders", "item_status")) opt.append(", item_status AS ist")
        rows("SELECT id, article, name, name_eng, quantity, delivery_term, delivery_unit, price, currency, note, manufacturer, subproject, kd, received, receipt_date$opt FROM orders WHERE order_batch_id=? ORDER BY id", arrayOf(batchId.toString())) { c ->
            list.add(OrderItem(
                id = c.i("id"), article = c.s("article"), name = c.s("name"), nameEng = c.s("name_eng"),
                quantity = c.i("quantity"), deliveryTerm = c.i("delivery_term"), deliveryUnit = c.s("delivery_unit"),
                price = c.s("price"), currency = c.s("currency"), note = c.s("note"),
                manufacturer = c.s("manufacturer"), subproject = c.s("subproject"), kd = c.s("kd"),
                received = c.i("received") == 1, receiptDate = c.s("receipt_date"), qtyReceived = c.d("qrec"),
                itemStatus = c.s("ist")
            ))
        }
        return list
    }
}