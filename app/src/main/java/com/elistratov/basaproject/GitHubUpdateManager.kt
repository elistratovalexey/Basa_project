package com.elistratov.basaproject

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.appcompat.app.AlertDialog
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** Обновление APK из GitHub Releases. Облако остаётся запасным каналом. */
object GitHubUpdateManager {

    private const val REPO = "elistratovalexey/Basa_project"
    private const val API = "https://api.github.com/repos/$REPO/releases/latest"
    private const val UA = "BasaProject-Updater/1.0"

    enum class Result { UPDATE, NONE, ERROR }

    data class Info(
        val version: String, val versionCode: Int, val notes: String,
        val apkUrl: String, val apkName: String, val apkSize: Long,
        val sha256: String, val pageUrl: String, val local: String, val localCode: Int
    )

    private fun http(url: String, accept: String): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        c.setRequestProperty("User-Agent", UA)
        c.setRequestProperty("Accept", accept)
        c.connectTimeout = 20000
        c.readTimeout = 60000
        c.instanceFollowRedirects = true
        return c
    }

    private fun readText(url: String, accept: String = "application/vnd.github+json"): String {
        val c = http(url, accept)
        try {
            if (c.responseCode !in 200..299) throw Exception("HTTP ${c.responseCode}")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally { c.disconnect() }
    }

    private fun nums(v: String): List<Int> =
        Regex("\\d+").findAll(v).map { it.value.toInt() }.toList().let {
            if (it.size >= 3) it.take(3) else it + List(3 - it.size) { 0 }
        }

    private fun newer(remote: String, local: String): Boolean {
        val a = nums(remote); val b = nums(local)
        for (i in 0..2) { if (a[i] != b[i]) return a[i] > b[i] }
        return false
    }

    private fun localVersion(ctx: Context): Pair<String, Int> = try {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        val code = if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode.toInt() else pi.versionCode
        (pi.versionName ?: "0.0.0") to code
    } catch (e: Exception) { "0.0.0" to 0 }

    /** Проверка в фоновом потоке. Колбэк — в главном потоке. */
    fun check(ctx: Context, cb: (Result, String, Info?) -> Unit) {
        val main = Handler(Looper.getMainLooper())
        Thread {
            try {
                val rel = JSONObject(readText(API))
                var tag = rel.optString("tag_name").trimStart('v', 'V')
                var notes = rel.optString("body")
                var code = 0
                var sha = ""
                val assets = rel.optJSONArray("assets")
                var apkUrl = ""; var apkName = ""; var apkSize = 0L
                var metaUrl = ""
                if (assets != null) for (i in 0 until assets.length()) {
                    val a = assets.getJSONObject(i)
                    val nm = a.optString("name")
                    when {
                        nm.equals("release.json", true) -> metaUrl = a.optString("browser_download_url")
                        nm.endsWith(".apk", true) -> {
                            apkUrl = a.optString("browser_download_url"); apkName = nm
                            apkSize = a.optLong("size")
                        }
                    }
                }
                if (metaUrl.isNotEmpty()) {
                    try {
                        val m = JSONObject(readText(metaUrl, "application/octet-stream"))
                        tag = m.optString("version", tag)
                        code = m.optInt("versionCode", 0)
                        notes = m.optString("notes", notes)
                        sha = m.optJSONObject("sha256")?.optString(apkName) ?: ""
                    } catch (e: Exception) { }
                }
                val (lv, lc) = localVersion(ctx)
                val has = if (code > 0 && lc > 0) code > lc else newer(tag, lv)
                val info = Info(tag, code, notes, apkUrl, apkName, apkSize, sha,
                    rel.optString("html_url"), lv, lc)
                val msg = when {
                    !has -> "Установлена актуальная версия $lv"
                    apkUrl.isEmpty() -> "В релизе $tag нет APK"
                    else -> "Доступна версия $tag (установлена $lv)"
                }
                val res = if (has && apkUrl.isNotEmpty()) Result.UPDATE
                          else if (has) Result.ERROR else Result.NONE
                main.post { cb(res, msg, info) }
            } catch (e: Exception) {
                main.post { cb(Result.ERROR, "GitHub: ${e.message}", null) }
            }
        }.start()
    }

    /** Скачивание APK с прогрессом; колбэк в главном потоке. */
    fun download(ctx: Context, info: Info,
                 progress: (Int) -> Unit, done: (File?, String) -> Unit) {
        val main = Handler(Looper.getMainLooper())
        Thread {
            var file: File? = null
            try {
                val dir = File(ctx.cacheDir, "updates").apply { mkdirs() }
                file = File(dir, info.apkName.ifEmpty { "update.apk" })
                val c = http(info.apkUrl, "application/octet-stream")
                val total = if (c.contentLengthLong > 0) c.contentLengthLong else info.apkSize
                c.inputStream.use { inp ->
                    file.outputStream().use { out ->
                        val buf = ByteArray(256 * 1024)
                        var got = 0L
                        while (true) {
                            val n = inp.read(buf)
                            if (n <= 0) break
                            out.write(buf, 0, n)
                            got += n
                            if (total > 0) {
                                val pct = (got * 100 / total).toInt()
                                main.post { progress(pct) }
                            }
                        }
                    }
                }
                c.disconnect()
                if (info.sha256.isNotEmpty()) {
                    val md = java.security.MessageDigest.getInstance("SHA-256")
                    file.inputStream().use { ins ->
                        val b = ByteArray(256 * 1024)
                        while (true) { val n = ins.read(b); if (n <= 0) break; md.update(b, 0, n) }
                    }
                    val hex = md.digest().joinToString("") { "%02x".format(it) }
                    if (!hex.equals(info.sha256, true)) {
                        file.delete()
                        throw Exception("Контрольная сумма не совпала")
                    }
                }
                main.post { done(file, "Загружено: ${file!!.name}") }
            } catch (e: Exception) {
                file?.delete()
                main.post { done(null, "Ошибка: ${e.message}") }
            }
        }.start()
    }

    /** Диалог с предложением обновиться. */
    fun prompt(ctx: Context, info: Info, onInstall: (File) -> Unit) {
        val mb = info.apkSize / 1048576.0
        AlertDialog.Builder(ctx)
            .setTitle("Обновление ${info.version}")
            .setMessage("Установлена: ${info.local}\nДоступна: ${info.version}" +
                        (if (mb > 0) "\nРазмер: ${"%.1f".format(mb)} МБ" else "") +
                        "\n\n${info.notes.take(1200)}")
            .setPositiveButton("Скачать") { _, _ ->
                val pd = android.app.ProgressDialog(ctx).apply {
                    setProgressStyle(android.app.ProgressDialog.STYLE_HORIZONTAL)
                    max = 100; setCancelable(false); setTitle("Загрузка APK"); show()
                }
                download(ctx, info, { p -> pd.progress = p }, { f, msg ->
                    pd.dismiss()
                    android.widget.Toast.makeText(ctx, msg, android.widget.Toast.LENGTH_LONG).show()
                    if (f != null) onInstall(f)
                })
            }
            .setNegativeButton("Позже", null)
            .show()
    }

    fun install(ctx: Context, file: File) {
        if (Build.VERSION.SDK_INT >= 26 && !ctx.packageManager.canRequestPackageInstalls()) {
            AlertDialog.Builder(ctx)
                .setTitle("Разрешите установку")
                .setMessage("Разрешите установку из этого приложения, затем повторите.")
                .setPositiveButton("Настройки") { _, _ ->
                    ctx.startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:${ctx.packageName}")))
                }.setNegativeButton("Отмена", null).show()
            return
        }
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fileprovider", file)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        })
    }
}