package com.elistratov.basaproject

import android.content.Context
import android.util.Base64
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.PrintWriter
import java.net.Socket
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import javax.net.ssl.SSLSocketFactory

/** Минимальный SMTP-клиент: 465 (SSL) и 587 (STARTTLS), AUTH LOGIN, UTF-8. */
object MailSender {

    data class Sender(
        val id: Int, val email: String, val login: String, val password: String,
        val host: String, val port: Int, val ssl: Boolean,
        val displayName: String, val title: String, val localOnly: Boolean, val isDefault: Boolean
    ) {
        val label: String
            get() {
                val n = displayName.ifEmpty { title.ifEmpty { email } }
                return if (isDefault) "⭐ $n <$email>" else "$n <$email>"
            }
    }

    data class Contact(val name: String, val email: String) {
        val label: String get() = if (name.isEmpty()) email else "$name <$email>"
    }

    private fun b64(s: String) = Base64.encodeToString(s.toByteArray(Charsets.UTF_8), Base64.NO_WRAP)

    /** Почему список отправителей пуст — точная причина. */
    fun diagnostics(context: Context): String {
        val f = context.getDatabasePath("mail.db")
        if (!f.exists()) return "На телефоне нет mail.db.\nWindows: «Переписка → Синхронизация», затем здесь «Синхронизировать»."
        if (f.length() < 100) return "mail.db повреждена (${f.length()} байт). Повторите синхронизацию."
        val db = MailDb.open(context) ?: return "mail.db не открывается. Повторите синхронизацию."
        return try {
            val tables = HashSet<String>()
            db.rawQuery("SELECT name FROM sqlite_master WHERE type='table'", null).use { c ->
                while (c.moveToNext()) tables.add(c.getString(0))
            }
            if ("sender_accounts" !in tables)
                return "В mail.db нет таблицы sender_accounts.\nОбновите Windows-программу, добавьте отправителя и нажмите «Переписка → Синхронизация»."
            val n = db.rawQuery("SELECT COUNT(*) FROM sender_accounts", null).use { if (it.moveToFirst()) it.getInt(0) else 0 }
            if (n == 0) return "База отправителей пуста (0 записей).\nДобавьте отправителя в Windows и синхронизируйте «Переписку»."
            val withPass = db.rawQuery("SELECT COUNT(*) FROM sender_accounts WHERE IFNULL(password,'')!=''", null)
                .use { if (it.moveToFirst()) it.getInt(0) else 0 }
            "Записей: $n, с паролем в базе: $withPass.\nЕсли пароль хранится только на ПК — введите его в поле «Пароль»."
        } catch (e: Exception) {
            "Ошибка чтения sender_accounts: ${e.message}"
        } finally { db.close() }
    }

    private fun cols(db: android.database.sqlite.SQLiteDatabase, table: String): Set<String> {
        val out = HashSet<String>()
        try {
            db.rawQuery("PRAGMA table_info($table)", null).use { c ->
                while (c.moveToNext()) out.add(c.getString(1))
            }
        } catch (e: Exception) { }
        return out
    }

    /** Отправители из mail.db (пароль читается, но нигде не отображается). */
    fun senders(context: Context): List<Sender> {
        val out = mutableListOf<Sender>()
        val db = MailDb.open(context) ?: return out
        try {
            val have = cols(db, "sender_accounts")
            if ("email" !in have) return out
            fun pick(vararg names: String): String =
                names.firstOrNull { it in have } ?: names.last()
            val sql = "SELECT " + listOf(
                pick("id"), pick("email"), pick("login"), pick("password"),
                pick("smtp_host"), pick("smtp_port"), pick("smtp_ssl"),
                pick("last_name"), pick("first_name"), pick("title"),
                pick("local_only"), pick("is_default")
            ).distinct().joinToString(", ") + " FROM sender_accounts"
            db.rawQuery(sql, null).use { c ->
                fun s(col: String): String {
                    val i = c.getColumnIndex(col); return if (i >= 0 && !c.isNull(i)) c.getString(i) else ""
                }
                fun i(col: String): Int {
                    val i = c.getColumnIndex(col); return if (i >= 0 && !c.isNull(i)) c.getInt(i) else 0
                }
                while (c.moveToNext()) {
                    val name = "${s("last_name")} ${s("first_name")}".trim()
                    out.add(
                        Sender(
                            id = i("id"), email = s("email"),
                            login = s("login").ifEmpty { s("email") }, password = s("password"),
                            host = s("smtp_host").ifEmpty { "smtp.mail.ru" },
                            port = i("smtp_port").let { if (it > 0) it else 465 },
                            ssl = if ("smtp_ssl" in have) i("smtp_ssl") == 1 else true,
                            displayName = name, title = s("title"),
                            localOnly = i("local_only") == 1, isDefault = i("is_default") == 1
                        )
                    )
                }
            }
            out.sortWith(compareByDescending<Sender> { it.isDefault }.thenBy { it.title })
        } catch (e: Exception) {
            android.util.Log.e("MailSender", "senders: ${e.message}")
        } finally { db.close() }
        return out
    }

    /** Получатели из адресной книги. */
    fun contacts(context: Context): List<Contact> {
        val out = mutableListOf<Contact>()
        val db = MailDb.open(context) ?: return out
        try {
            val have = cols(db, "address_book")
            if ("email" !in have) return out
            val ln = if ("last_name" in have) "last_name" else "''"
            val fn = if ("first_name" in have) "first_name" else "''"
            db.rawQuery("SELECT $ln AS ln, $fn AS fn, email FROM address_book ORDER BY ln, fn, email", null).use { c ->
                while (c.moveToNext()) {
                    val name = "${c.getString(0) ?: ""} ${c.getString(1) ?: ""}".trim()
                    val em = c.getString(2) ?: ""
                    if (em.isNotEmpty()) out.add(Contact(name, em))
                }
            }
        } catch (e: Exception) {
            android.util.Log.e("MailSender", "contacts: ${e.message}")
        } finally { db.close() }
        return out
    }

    fun emails(text: String): List<String> =
        Regex("[\\w.+-]+@[\\w-]+\\.[\\w.-]+").findAll(text).map { it.value.lowercase() }.distinct().toList()

    class SmtpError(msg: String) : Exception(msg)

    /** Отправка. Вызывать из фонового потока. */
    fun send(sender: Sender, to: List<String>, subject: String, body: String) {
        if (to.isEmpty()) throw SmtpError("Не указан получатель")
        if (sender.password.isEmpty()) {
            throw SmtpError(
                if (sender.localOnly)
                    "Пароль для ${sender.email} хранится только на том ПК.\n" +
                        "Введите его в поле «Пароль» на этом экране или снимите галочку " +
                        "«только на этом ПК» в Windows-программе."
                else "Для ${sender.email} не задан пароль приложения (база отправителей)."
            )
        }
        val plain = Socket()
        plain.connect(java.net.InetSocketAddress(sender.host, sender.port), 30000)
        plain.soTimeout = 45000
        var sock: Socket = plain
        try {
            var rd = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))
            var wr = PrintWriter(sock.getOutputStream(), true, Charsets.UTF_8)

            fun reply(): String {
                val sb = StringBuilder()
                while (true) {
                    val line = rd.readLine() ?: break
                    sb.append(line).append('\n')
                    if (line.length < 4 || line[3] != '-') break
                }
                return sb.toString().trim()
            }

            fun cmd(c: String, expect: Int): String {
                wr.print("$c\r\n"); wr.flush()
                val r = reply()
                val code = r.take(3).toIntOrNull() ?: 0
                if (code != expect) throw SmtpError("SMTP «${c.take(20)}» → $r")
                return r
            }

            fun expect(prefix: String, r: String) {
                if (!r.startsWith(prefix)) throw SmtpError("SMTP: $r")
            }

            expect("220", reply())
            cmd("EHLO basaproject.local", 250)

            if (!sender.ssl && sender.port == 587) {
                cmd("STARTTLS", 220)
                val factory = SSLSocketFactory.getDefault() as SSLSocketFactory
                val ssl = factory.createSocket(sock, sender.host, sender.port, true)
                    as javax.net.ssl.SSLSocket
                ssl.startHandshake()
                sock = ssl
                rd = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))
                wr = PrintWriter(sock.getOutputStream(), true, Charsets.UTF_8)
                cmd("EHLO basaproject.local", 250)
            }

            cmd("AUTH LOGIN", 334)
            cmd(b64(sender.login), 334)
            wr.print(b64(sender.password) + "\r\n"); wr.flush()
            val ok = reply()
            if (!ok.startsWith("235")) throw SmtpError("Авторизация не прошла: $ok")

            cmd("MAIL FROM:<${sender.email}>", 250)
            for (rcpt in to) cmd("RCPT TO:<$rcpt>", 250)
            cmd("DATA", 354)

            val date = SimpleDateFormat("EEE, dd MMM yyyy HH:mm:ss Z", Locale.US).format(Date())
            val from = if (sender.displayName.isEmpty()) sender.email
            else "=?UTF-8?B?${b64(sender.displayName)}?= <${sender.email}>"
            val head = buildString {
                append("From: $from\r\n")
                append("To: ${to.joinToString(", ")}\r\n")
                append("Subject: =?UTF-8?B?${b64(subject)}?=\r\n")
                append("Date: $date\r\n")
                append("MIME-Version: 1.0\r\n")
                append("Content-Type: text/plain; charset=UTF-8\r\n")
                append("Content-Transfer-Encoding: base64\r\n")
                append("\r\n")
            }
            wr.print(head); wr.flush()
            val bodyB64 = b64(body.replace("\n", "\r\n"))
            var i = 0
            while (i < bodyB64.length) {
                val end = minOf(i + 76, bodyB64.length)
                wr.print(bodyB64.substring(i, end) + "\r\n"); wr.flush()
                i = end
            }
            wr.print(".\r\n"); wr.flush()
            val done = reply()
            if (!done.startsWith("250")) throw SmtpError("Письмо не принято: $done")
            try { cmd("QUIT", 221) } catch (e: Exception) { }
        } finally {
            try { sock.close() } catch (e: Exception) { }
            if (sock !== plain) try { plain.close() } catch (e: Exception) { }
        }
    }
}

/** Открытие mail.db только для чтения. */
object MailDb {
    fun open(context: Context): android.database.sqlite.SQLiteDatabase? {
        val f = context.getDatabasePath("mail.db")
        if (!f.exists() || f.length() < 100) return null
        return try {
            android.database.sqlite.SQLiteDatabase.openDatabase(
                f.absolutePath, null, android.database.sqlite.SQLiteDatabase.OPEN_READONLY
            )
        } catch (e: Exception) { null }
    }
}