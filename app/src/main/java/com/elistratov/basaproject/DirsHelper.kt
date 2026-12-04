package com.elistratov.basaproject

import android.content.Context

object DirsHelper {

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

    private fun has(ctx: Context, table: String): Boolean =
        q(ctx, "SELECT name FROM sqlite_master WHERE type='table' AND name=?", arrayOf(table)).isNotEmpty()

    private fun filt(list: List<DatabaseHelper.TabRecord>, s: String): List<DatabaseHelper.TabRecord> {
        val t = s.trim().lowercase()
        return if (t.isEmpty()) list else list.filter { (it.title + "\n" + it.details).lowercase().contains(t) }
    }

    fun nomenclature(ctx: Context, search: String): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "nomenclature")) return listOf(DatabaseHelper.TabRecord("Нет данных", "Справочник номенклатуры пуст"))
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        for (r in q(ctx, "SELECT id, manufacturer, article, name_rus, name_eng FROM nomenclature ORDER BY article")) {
            val aliases = q(ctx, "SELECT alias, supplier FROM nomenclature_aliases WHERE nomenclature_id=? ORDER BY alias", arrayOf(r["id"]!!))
            val det = StringBuilder("Артикул: ${r["article"]}\nПроизводитель: ${r["manufacturer"]}\nНаименование (рус): ${r["name_rus"]}\nНаименование (анг): ${r["name_eng"]}")
            if (aliases.isNotEmpty()) {
                det.append("\n\nАлиасы:")
                for (a in aliases) det.append("\n• ${a["alias"]}${if ((a["supplier"] ?: "").isNotEmpty()) " (${a["supplier"]})" else ""}")
            }
            out.add(DatabaseHelper.TabRecord("${r["article"]} · ${r["name_rus"]}", det.toString()))
        }
        return filt(out, search)
    }

    fun directories(ctx: Context, search: String): List<DatabaseHelper.TabRecord> {
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        if (has(ctx, "suppliers")) for (r in q(ctx, "SELECT * FROM suppliers ORDER BY name"))
            out.add(DatabaseHelper.TabRecord("🚚 ${r["name"]}",
                "Поставщик: ${r["name"]}\nКонтакт: ${r["contact"]}\nТелефон: ${r["phone"]}\nE-mail: ${r["email"]}\nАдрес: ${r["address"]}\nПримечание: ${r["note"]}"))
        if (has(ctx, "manufacturers")) for (r in q(ctx, "SELECT name FROM manufacturers ORDER BY name"))
            out.add(DatabaseHelper.TabRecord("🏭 ${r["name"]}", "Производитель: ${r["name"]}"))
        if (has(ctx, "subprojects")) for (r in q(ctx, "SELECT name, project_name FROM subprojects ORDER BY name"))
            out.add(DatabaseHelper.TabRecord("📁 ${r["name"]}", "Подпроект: ${r["name"]}\nПроект: ${r["project_name"].orEmpty().ifEmpty { "общий" }}"))
        if (has(ctx, "kd_directory")) for (r in q(ctx, "SELECT * FROM kd_directory ORDER BY kd_number"))
            out.add(DatabaseHelper.TabRecord("📐 ${r["kd_number"]}", "КД: ${r["kd_number"]}\nНазвание: ${r["kd_name"] ?: ""}\nПроект: ${r["project_name"].orEmpty().ifEmpty { "общий" }}"))
        if (has(ctx, "item_statuses")) for (r in q(ctx, "SELECT name FROM item_statuses ORDER BY name"))
            out.add(DatabaseHelper.TabRecord("🏷 ${r["name"]}", "Статус артикула: ${r["name"]}"))
        if (has(ctx, "nomenclature_aliases")) for (r in q(ctx,
            "SELECT a.alias, a.supplier, a.note, n.article FROM nomenclature_aliases a LEFT JOIN nomenclature n ON n.id=a.nomenclature_id ORDER BY a.alias"))
            out.add(DatabaseHelper.TabRecord("🔗 ${r["alias"]} → ${r["article"]}",
                "Алиас: ${r["alias"]}\nКанонический артикул: ${r["article"]}\nПоставщик: ${r["supplier"]}\nПримечание: ${r["note"]}"))
        if (out.isEmpty()) out.add(DatabaseHelper.TabRecord("Нет данных", "Справочники пусты"))
        return filt(out, search)
    }

    fun planTree(ctx: Context, project: String?, search: String): List<DatabaseHelper.TabRecord> {
        if (!has(ctx, "plan_fact")) return emptyList()
        val projects = if (project != null) listOf(project) else q(ctx, "SELECT name FROM projects ORDER BY name").map { it["name"]!! }
        val out = mutableListOf<DatabaseHelper.TabRecord>()
        for (name in projects) {
            val pid = q(ctx, "SELECT id FROM projects WHERE name=?", arrayOf(name)).firstOrNull()?.get("id") ?: continue
            val rows = q(ctx, "SELECT * FROM plan_fact WHERE project_id=? ORDER BY number", arrayOf(pid))
            if (rows.isEmpty()) continue
            val byId = rows.associateBy { it["id"] }
            val children = HashMap<String, MutableList<Map<String, String>>>()
            for (r in rows) {
                val p = r["parent_id"].orEmpty().ifEmpty { "0" }
                children.getOrPut(if (byId.containsKey(p)) p else "0") { mutableListOf() }.add(r)
            }
            val sb = StringBuilder("Дерево работ · $name:")
            val seen = HashSet<String>()
            fun walk(id: String, depth: Int) {
                for (r in children[id].orEmpty()) {
                    val rid = r["id"]!!
                    if (!seen.add(rid)) continue
                    sb.append("\n").append("    ".repeat(depth)).append(if (depth > 0) "↳ " else "")
                        .append("№${r["number"]} ${r["name"]} · ${r["status"]}")
                    if ((r["remind_date"] ?: "").isNotEmpty()) sb.append("\n").append("    ".repeat(depth + 1)).append("⏰ напоминание: ${r["remind_date"]}")
                    if ((r["link_spec_id"] ?: "0") != "0" && (r["link_spec_id"] ?: "").isNotEmpty()) sb.append("\n").append("    ".repeat(depth + 1)).append("🧾 счёт №${r["link_spec_id"]}")
                    if ((r["link_order_batch"] ?: "0") != "0" && (r["link_order_batch"] ?: "").isNotEmpty()) sb.append("\n").append("    ".repeat(depth + 1)).append("📦 заказ №${r["link_order_batch"]}")
                    walk(rid, depth + 1)
                }
            }
            walk("0", 0)
            out.add(DatabaseHelper.TabRecord("🌳 Дерево работ · $name", sb.toString()))
        }
        return filt(out, search)
    }
}