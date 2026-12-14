package com.elistratov.basaproject

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity

class SendMailActivity : AppCompatActivity() {

    companion object {
        fun start(ctx: Context, project: String, workNumber: Int) {
            ctx.startActivity(Intent(ctx, SendMailActivity::class.java).apply {
                putExtra("project", project); putExtra("number", workNumber)
            })
        }
    }

    private val db by lazy { DatabaseHelper(this) }
    private lateinit var spFrom: Spinner
    private lateinit var spTo: Spinner
    private lateinit var etTo: EditText
    private lateinit var etPass: EditText
    private lateinit var etSubject: EditText
    private lateinit var etBody: EditText
    private lateinit var status: TextView
    private var senders: List<MailSender.Sender> = emptyList()
    private var contacts: List<MailSender.Contact> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Отправить письмо по работе"
        val dp = { v: Int -> (resources.displayMetrics.density * v).toInt() }
        val match = LinearLayout.LayoutParams.MATCH_PARENT
        val wrap = LinearLayout.LayoutParams.WRAP_CONTENT

        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(10), dp(14), dp(10))
        }
        fun label(t: String) = TextView(this).apply { text = t; textSize = 13f; setPadding(0, dp(8), 0, dp(2)) }

        box.addView(label("От кого:"))
        spFrom = Spinner(this); box.addView(spFrom, LinearLayout.LayoutParams(match, wrap))
        etPass = EditText(this).apply {
            hint = "Пароль приложения (если не сохранён в базе)"
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
            setSingleLine()
        }
        box.addView(etPass, LinearLayout.LayoutParams(match, wrap))

        box.addView(label("Кому (из адресной книги):"))
        spTo = Spinner(this); box.addView(spTo, LinearLayout.LayoutParams(match, wrap))
        etTo = EditText(this).apply { hint = "или впишите e-mail (несколько через запятую)"; setSingleLine() }
        box.addView(etTo, LinearLayout.LayoutParams(match, wrap))

        box.addView(label("Тема:"))
        etSubject = EditText(this); box.addView(etSubject, LinearLayout.LayoutParams(match, wrap))

        box.addView(label("Текст письма:"))
        etBody = EditText(this).apply {
            gravity = android.view.Gravity.TOP
            minLines = 12; setTextIsSelectable(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
        }
        box.addView(etBody, LinearLayout.LayoutParams(match, wrap))

        val btn = Button(this).apply { text = "Отправить" }
        box.addView(btn, LinearLayout.LayoutParams(match, wrap).apply { topMargin = dp(10) })
        status = TextView(this).apply { textSize = 13f; setPadding(0, dp(8), 0, 0) }
        box.addView(status, LinearLayout.LayoutParams(match, wrap))

        setContentView(ScrollView(this).apply {
            addView(box, ViewGroup.LayoutParams(match, wrap))
        })

        senders = MailSender.senders(this)
        contacts = MailSender.contacts(this)
        if (senders.isEmpty()) status.text = MailSender.diagnostics(this)
        spFrom.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item,
            if (senders.isEmpty()) listOf("— нет отправителей —") else senders.map { it.label }).also {
            it.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        spTo.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item,
            listOf("— выбрать —") + contacts.map { it.label }).also {
            it.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
        spTo.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: AdapterView<*>?, v: android.view.View?, pos: Int, id: Long) {
                if (pos > 0) contacts.getOrNull(pos - 1)?.let { etTo.setText(it.email) }
            }
            override fun onNothingSelected(p: AdapterView<*>?) {}
        }
        spFrom.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: AdapterView<*>?, v: android.view.View?, pos: Int, id: Long) {
                val s = senders.getOrNull(pos)
                etPass.setText("")
                status.text = when {
                    s == null -> ""
                    s.password.isNotEmpty() -> "Пароль берётся из базы отправителей."
                    s.localOnly -> "⚠ Пароль хранится только на том ПК — введите его здесь."
                    else -> "⚠ Для этого отправителя пароль не задан."
                }
            }
            override fun onNothingSelected(p: AdapterView<*>?) {}
        }

        val project = intent.getStringExtra("project") ?: ""
        val number = intent.getIntExtra("number", 0)
        val rep = db.pfReport(project, number)
        if (rep != null) {
            etSubject.setText(rep.first); etBody.setText(rep.second)
        } else {
            status.text = "Не удалось прочитать работу №$number проекта $project"
        }
        val prefs = getSharedPreferences("app_settings", MODE_PRIVATE)
        prefs.getString("last_report_to", null)?.let { etTo.setText(it) }

        btn.setOnClickListener {
            val sender = senders.getOrNull(spFrom.selectedItemPosition)
            if (sender == null) { toast(MailSender.diagnostics(this)); return@setOnClickListener }
            val to = MailSender.emails(etTo.text.toString())
            if (to.isEmpty()) { toast("Укажите e-mail получателя"); return@setOnClickListener }
            val pass = etPass.text.toString().trim()
            val eff = if (pass.isNotEmpty()) sender.copy(password = pass) else sender
            btn.isEnabled = false
            status.text = "Отправка…"
            val subj = etSubject.text.toString()
            val body = etBody.text.toString()
            Thread {
                try {
                    MailSender.send(eff, to, subj, body)
                    prefs.edit().putString("last_report_to", to.first()).apply()
                    runOnUiThread {
                        status.text = "✓ Письмо отправлено: ${to.joinToString(", ")}"
                        btn.isEnabled = true
                        toast("Письмо отправлено")
                    }
                } catch (e: Exception) {
                    val m = e.message ?: e.toString()
                    runOnUiThread { status.text = "✗ $m"; btn.isEnabled = true }
                }
            }.start()
        }
    }

    override fun onResume() {
        super.onResume()
        val fresh = MailSender.senders(this)
        if (fresh.size != senders.size) {
            senders = fresh
            spFrom.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_item,
                if (senders.isEmpty()) listOf("— нет отправителей —") else senders.map { it.label }).also {
                it.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
            }
            status.text = if (senders.isEmpty()) MailSender.diagnostics(this) else ""
        }
    }

    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()
    override fun onDestroy() { super.onDestroy(); try { db.close() } catch (e: Exception) {} }
}