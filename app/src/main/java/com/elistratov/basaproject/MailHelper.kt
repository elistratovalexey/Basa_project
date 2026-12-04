package com.elistratov.basaproject

import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import java.io.File
import java.text.SimpleDateFormat
import java.util.Locale

object MailHelper {

    private fun mailFile(context: Context): File = context.getDatabasePath("mail.db")

    private fun open(context: Context): SQLiteDatabase? {
        val f = mailFile(context)
        if (!f.exists() || f.length() < 100) return null
        return try {
            val db = SQLiteDatabase.openDatabase(f.absolutePath, null, SQLiteDatabase.OPEN_READONLY)
            val ok = db.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name='messages'", null)
                .use { it.moveToFirst() }
            if (ok) db else { db.close(); null }
        } catch (e: Exception) { null }
    }

    private fun Cursor.s(col: String): String { val i = getColumnIndex(col); return if (i >= 0 && !isNull(i)) getString(i) else "" }
    private fun Cursor.i(col: String): Int { val i = getColumnIndex(col); return if (i >= 0 && !isNull(i)) getInt(i) else 0 }

    private fun pd(s: String?): Long {
        if (s.isNullOrBlank()) return 0L
        return try { SimpleDateFormat("yyyy-MM-dd", Locale.US).parse(s.trim().take(10))?.time ?: 0L } catch (e: Exception) { 0L }
    }

    private fun short(s: String, n: Int) = if (s.length > n) s.take(n) + "…" else s
    private fun normInv(s: String) = s.uppercase().replace(Regex("[\\s\\-./]"), "")

    private fun pq(context: Context, sql: String, args: Array<String> = emptyArray()): List<Map<String, String>> {
        val out = mutableListOf<Map<String, String>>()
        try {
            val db = DatabaseHelper(context)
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

    fun records(context: Context, project: String?, search: String): List<DatabaseHelper.TabRecord> {
        val db = open(context) ?: return listOf(DatabaseHelper.TabRecord(
            "Переписка не загружена",
            "В облаке пока нет mail.db.gz.\n\nВ Windows-программе откройте вкладку «Переписка» и нажмите «Синхронизация», затем нажмите «Синхронизировать» здесь."))
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        try {
            val where = if (project != null) "WHERE project_name=?" else ""
            val args = if (project != null) arrayOf(project) else emptyArray()

            db.rawQuery("SELECT COUNT(*) n, SUM(CASE WHEN status='Новое' THEN 1 ELSE 0 END) new, " +
                "SUM(CASE WHEN needs_reply=1 AND replied_at='' AND direction='Входящее' AND status!='Закрыто' THEN 1 ELSE 0 END) wait, " +
                "SUM(CASE WHEN risk_flag=1 THEN 1 ELSE 0 END) risk, " +
                "SUM(CASE WHEN order_batch_id>0 THEN 1 ELSE 0 END) linked FROM messages $where", args).use { c ->
                if (c.moveToFirst()) out.add(DatabaseHelper.TabRecord(
                    "📊 Сводка переписки",
                    "Писем: ${c.i("n")}\nНовых: ${c.i("new")}\nБез ответа: ${c.i("wait")}\n⚠ Риски: ${c.i("risk")}\nПривязано к заказам: ${c.i("linked")}",
                    if (c.i("wait") > 0 || c.i("risk") > 0) 0xFFFFF2CCL else 0L))
            }

            // Надёжность поставщиков
            data class Agg(var n: Int = 0, var answered: Int = 0, var risk: Int = 0, var waiting: Int = 0, val hours: MutableList<Double> = mutableListOf())
            val byDomain = HashMap<String, Agg>()
            val threads = HashMap<String, MutableList<Pair<Long, String>>>()
            db.rawQuery("SELECT thread_id, project_id, sender_email, date_iso, direction, risk_flag, needs_reply, replied_at FROM messages $where", args).use { c ->
                while (c.moveToNext()) {
                    val key = "${c.i("project_id")}:${c.s("thread_id")}"
                    threads.getOrPut(key) { mutableListOf() }.add(pd(c.s("date_iso")) to c.s("direction"))
                    if (c.s("direction") == "Входящее") {
                        val em = c.s("sender_email")
                        val dom = if (em.contains("@")) em.substringAfterLast("@") else em.ifEmpty { "—" }
                        val a = byDomain.getOrPut(dom) { Agg() }
                        a.n++
                        if (c.i("risk_flag") == 1) a.risk++
                        if (c.i("needs_reply") == 1 && c.s("replied_at").isEmpty()) a.waiting++
                        val d0 = pd(c.s("date_iso"))
                        if (d0 > 0) {
                            val reply = threads[key]?.filter { it.second == "Исходящее" && it.first > d0 }?.minByOrNull { it.first }
                            if (reply != null) { a.answered++; a.hours.add((reply.first - d0) / 3600000.0) }
                        }
                    }
                }
            }
            if (byDomain.isNotEmpty()) {
                val sb = StringBuilder("Надёжность поставщиков (по домену почты):")
                for ((dom, a) in byDomain.entries.sortedByDescending { it.value.risk }.take(30)) {
                    val med = if (a.hours.isNotEmpty()) a.hours.sorted()[a.hours.size / 2] / 24.0 else null
                    sb.append("\n\n• $dom\n  писем ${a.n} · отвечено ${a.answered} · ждут ответа ${a.waiting} · ⚠ ${a.risk}")
                    if (med != null) sb.append("\n  ответ (медиана): ${"%.1f".format(med)} дн")
                }
                out.add(DatabaseHelper.TabRecord("📈 Надёжность поставщиков", sb.toString()))
            }

            // Инвойсы без заказа
            val known = HashSet<String>()
            for (r in pq(context, "SELECT DISTINCT invoice_number FROM orders WHERE invoice_number!=''")) known.add(normInv(r["invoice_number"]!!))
            for (r in pq(context, "SELECT DISTINCT invoice_number FROM purchase_payments WHERE invoice_number!=''")) known.add(normInv(r["invoice_number"]!!))
            val seenInv = HashSet<String>()
            val invWhere = if (project != null) "AND m.project_name=?" else ""
            db.rawQuery("SELECT e.value inv, m.project_name, m.date_sent, m.sender, m.subject, m.order_batch_id " +
                "FROM extracted e JOIN messages m ON m.id=e.msg_id WHERE e.kind='invoice' $invWhere ORDER BY m.date_iso DESC", args).use { c ->
                while (c.moveToNext()) {
                    if (c.i("order_batch_id") > 0) continue
                    val inv = c.s("inv"); val key = "${c.s("project_name")}:${normInv(inv)}"
                    if (!seenInv.add(key)) continue
                    val state = if (normInv(inv) in known) "есть в заказах — привяжите" else "НЕ ЗАВЕДЁН"
                    out.add(DatabaseHelper.TabRecord("🧾 $inv · ${c.s("project_name")} · $state",
                        "Проект: ${c.s("project_name")}\nИнвойс: $inv\nСостояние: $state\nДата: ${c.s("date_sent")}\nОт: ${c.s("sender")}\nТема: ${c.s("subject")}",
                        if (state == "НЕ ЗАВЕДЁН") 0xFFF4CCCCL else 0xFFFFF2CCL))
                }
            }

            // Заказы без переписки (старше 7 дней)
            val projIds = HashMap<String, String>()
            for (r in pq(context, "SELECT id, name FROM projects")) projIds[r["name"]!!] = r["id"]!!
            val now = System.currentTimeMillis()
            for (b in pq(context, "SELECT order_batch_id, MAX(project_name) proj, MAX(supplier) sup, MAX(invoice_number) inv, MAX(order_date) od FROM orders GROUP BY order_batch_id")) {
                val proj = b["proj"]!!
                if (project != null && proj != project) continue
                val pid = projIds[proj] ?: continue
                val batch = b["order_batch_id"]!!
                val cnt = db.rawQuery("SELECT COUNT(*) c FROM messages WHERE project_id=? AND order_batch_id=?", arrayOf(pid, batch))
                    .use { if (it.moveToFirst()) it.getInt(0) else 0 }
                if (cnt > 0) continue
                val d0 = pd(b["od"])
                val age = if (d0 > 0) ((now - d0) / 86400000L).toInt() else 0
                if (age < 7) continue
                out.add(DatabaseHelper.TabRecord("📭 Заказ №$batch · $proj · $age дн без писем",
                    "Проект: $proj\nЗаказ №$batch\nПоставщик: ${b["sup"]}\nИнвойс: ${b["inv"]}\nДата заказа: ${b["od"]}\nДней без переписки: $age", 0xFFFFF2CCL))
            }

            // Цены из писем (однозначные)
            db.rawQuery("SELECT DISTINCT m.id, m.project_name, m.order_batch_id, m.date_sent, m.sender FROM messages m " +
                "JOIN extracted e ON e.msg_id=m.id WHERE e.kind='amount' AND m.order_batch_id>0 $invWhere", args).use { c ->
                while (c.moveToNext()) {
                    val mid = c.i("id"); val batch = c.i("order_batch_id")
                    val amounts = mutableListOf<Pair<String, String>>()
                    db.rawQuery("SELECT value, extra FROM extracted WHERE msg_id=? AND kind='amount'", arrayOf(mid.toString())).use { e ->
                        while (e.moveToNext()) amounts.add(e.s("value") to e.s("extra"))
                    }
                    val items = pq(context, "SELECT article, name, quantity, currency FROM orders WHERE order_batch_id=?", arrayOf(batch.toString()))
                    if (amounts.size == 1 && items.size == 1) {
                        val it0 = items[0]
                        out.add(DatabaseHelper.TabRecord("💰 ${it0["article"]} · ${amounts[0].first} ${amounts[0].second.ifEmpty { it0["currency"] ?: "" }}",
                            "Проект: ${c.s("project_name")}\nЗаказ №$batch\nАртикул: ${it0["article"]}\nНаименование: ${it0["name"]}\nЦена из письма: ${amounts[0].first} ${amounts[0].second}\nДата: ${c.s("date_sent")}\nОт: ${c.s("sender")}\n\nВ Windows: «Аналитика переписки» → «Цены → в историю цен»"))
                    }
                }
            }

            // Письма (последнее в треде)
            val tw = if (project != null) "WHERE m.project_name=?" else ""
            db.rawQuery("SELECT m.*, (SELECT COUNT(*) FROM messages x WHERE x.project_id=m.project_id AND x.thread_id=m.thread_id) AS thread_n " +
                "FROM messages m $tw " + (if (project != null) "AND" else "WHERE") +
                " m.id=(SELECT x.id FROM messages x WHERE x.project_id=m.project_id AND x.thread_id=m.thread_id ORDER BY x.date_iso DESC, x.id DESC LIMIT 1) " +
                "ORDER BY m.date_iso DESC, m.id DESC LIMIT 300", args).use { c ->
                while (c.moveToNext()) {
                    val mid = c.i("id")
                    val wait = c.i("needs_reply") == 1 && c.s("replied_at").isEmpty() && c.s("direction") == "Входящее" && c.s("status") != "Закрыто"
                    val risk = c.i("risk_flag") == 1
                    val flags = (if (risk) "⚠" else "") + (if (wait) "✉" else "")
                    val color = when { risk -> 0xFFF4CCCCL; wait -> 0xFFFFF2CCL; else -> 0L }
                    val title = "$flags ${c.s("date_sent").ifEmpty { c.s("date_iso") }} · ${short(c.s("sender"), 20)} · ${short(c.s("subject"), 40)}"
                    val det = StringBuilder()
                    det.append("Проект: ${c.s("project_name")}\nДата: ${c.s("date_sent").ifEmpty { c.s("date_iso") }}\n")
                    det.append("От: ${c.s("sender")}\nКому: ${c.s("recipients")}\nТема: ${c.s("subject")}\n")
                    det.append("Направление: ${c.s("work_type").ifEmpty { "—" }}\nПоток: ${c.s("direction")}\nСтатус: ${c.s("status")}\n")
                    if (risk) det.append("⚠ Риски: ${c.s("risk_words")}\n")
                    if (wait) det.append("✉ Требует ответа\n")
                    if (c.i("order_batch_id") > 0) det.append("🔗 Заказ №${c.i("order_batch_id")}\n")
                    else if (c.i("spec_id") > 0) det.append("🔗 Счёт №${c.i("spec_id")} (ЗАКУПКИ РОССИЯ)\n")
                    if (c.s("invoice_number").isNotEmpty()) det.append("Инвойс: ${c.s("invoice_number")}\n")
                    if (c.s("note").isNotEmpty()) det.append("Заметка: ${c.s("note")}\n")
                    db.rawQuery("SELECT kind, value, extra FROM extracted WHERE msg_id=? ORDER BY kind, id", arrayOf(mid.toString())).use { e ->
                        var has = false
                        while (e.moveToNext()) {
                            if (!has) { det.append("\nИзвлечено:"); has = true }
                            det.append("\n• ${e.s("kind")}: ${e.s("value")}${if (e.s("extra").isNotEmpty()) " (${e.s("extra")})" else ""}")
                        }
                    }
                    db.rawQuery("SELECT name, size FROM attachments WHERE msg_id=? ORDER BY id", arrayOf(mid.toString())).use { a ->
                        var has = false
                        while (a.moveToNext()) {
                            if (!has) { det.append("\n\nВложения:"); has = true }
                            det.append("\n📎 ${a.s("name")} (${a.i("size") / 1024} КБ)")
                        }
                    }
                    if (c.i("thread_n") > 1) {
                        det.append("\n\nЦепочка (${c.i("thread_n")}):")
                        db.rawQuery("SELECT date_sent, date_iso, sender, subject FROM messages WHERE project_id=? AND thread_id=? ORDER BY date_iso, id LIMIT 20",
                            arrayOf(c.s("project_id"), c.s("thread_id"))).use { t ->
                            while (t.moveToNext()) det.append("\n• ${t.s("date_sent").ifEmpty { t.s("date_iso") }} · ${short(t.s("sender"), 20)} · ${short(t.s("subject"), 40)}")
                        }
                    }
                    db.rawQuery("SELECT body FROM bodies WHERE msg_id=?", arrayOf(mid.toString())).use { b ->
                        if (b.moveToFirst()) {
                            val body = b.s("body")
                            if (body.isNotEmpty()) det.append("\n\nТекст письма:\n${short(body, 1500)}")
                        }
                    }
                    out.add(DatabaseHelper.TabRecord(title, det.toString(), color))
                }
            }
        } catch (e: Exception) {
            out.add(DatabaseHelper.TabRecord("Ошибка чтения переписки", e.message ?: ""))
        } finally { db.close() }
        val q = search.trim().lowercase()
        return if (q.isEmpty()) out else out.filter { (it.title + "\n" + it.details).lowercase().contains(q) }
    }

    /** Адресная книга (Фамилия, Имя, e-mail) из mail.db. */
    fun addressBook(context: Context): DatabaseHelper.TabRecord? {
        val db = open(context) ?: return null
        return try {
            val sb = StringBuilder("Адресная книга:")
            var cnt = 0
            db.rawQuery("SELECT last_name, first_name, email, position, note FROM address_book " +
                "ORDER BY last_name, first_name, email", null).use { c ->
                while (c.moveToNext()) {
                    cnt++
                    val name = "${c.s("last_name")} ${c.s("first_name")}".trim()
                    sb.append("\n\n• ${if (name.isEmpty()) c.s("email") else name}")
                    sb.append("\n  ${c.s("email")}")
                    if (c.s("position").isNotEmpty()) sb.append("\n  ${c.s("position")}")
                    if (c.s("note").isNotEmpty()) sb.append("\n  ${c.s("note")}")
                }
            }
            if (cnt > 0) DatabaseHelper.TabRecord("📇 Адресная книга ($cnt)", sb.toString()) else null
        } catch (e: Exception) { null } finally { db.close() }
    }

    /** База отправителей (SMTP). Пароли НЕ читаются и не показываются. */
    fun senderAccounts(context: Context): DatabaseHelper.TabRecord? {
        val db = open(context) ?: return null
        return try {
            val sb = StringBuilder("База электронных почт (отправители):")
            var cnt = 0
            db.rawQuery("SELECT title, last_name, first_name, email, smtp_host, smtp_port, " +
                "is_default, local_only, note FROM sender_accounts " +
                "ORDER BY is_default DESC, title, email", null).use { c ->
                while (c.moveToNext()) {
                    cnt++
                    val name = "${c.s("last_name")} ${c.s("first_name")}".trim()
                    sb.append("\n\n• ${if (c.i("is_default") == 1) "⭐ " else ""}${if (name.isEmpty()) c.s("email") else name}")
                    if (c.s("title").isNotEmpty()) sb.append(" · ${c.s("title")}")
                    sb.append("\n  ${c.s("email")}")
                    sb.append("\n  SMTP ${c.s("smtp_host")}:${c.i("smtp_port")}")
                    sb.append("\n  пароль: ${if (c.i("local_only") == 1) "только на том ПК" else "в облаке"}")
                    if (c.s("note").isNotEmpty()) sb.append("\n  ${c.s("note")}")
                }
            }
            if (cnt > 0) DatabaseHelper.TabRecord("📤 База отправителей ($cnt)", sb.toString()) else null
        } catch (e: Exception) { null } finally { db.close() }
    }

    fun workNames(context: Context): DatabaseHelper.TabRecord? {
        val db = DatabaseHelper(context)
        if (!db.isDatabaseReady()) return null
        return try {
            val sb = StringBuilder("База наименований работ:")
            var cnt = 0
            db.readableDatabase.rawQuery("SELECT name, work_type, duration_qty, duration_unit FROM work_names ORDER BY name", null).use { c ->
                while (c.moveToNext()) {
                    cnt++
                    sb.append("\n\n• ${c.s("name")}")
                    if (c.s("work_type").isNotEmpty()) sb.append(" · ${c.s("work_type")}")
                    val d = c.getColumnIndex("duration_qty")
                    if (d >= 0 && !c.isNull(d) && c.getDouble(d) > 0) sb.append(" · ${c.getDouble(d)} ${c.s("duration_unit")}")
                }
            }
            if (cnt > 0) DatabaseHelper.TabRecord("📚 База наименований работ ($cnt)", sb.toString()) else null
        } catch (e: Exception) { null }
    }
}