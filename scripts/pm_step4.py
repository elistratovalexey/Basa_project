import pathlib, re, shutil, sys
p = pathlib.Path('database.py'); s = p.read_text(encoding='utf-8')
if 'PM_STEP4' in s:
    print('ШАГ 4: уже применён'); sys.exit(0)
shutil.copy2(p, 'database.py.bak_pm4')
s2, cnt = re.subn(r'(?m)^(\s*)PF_FIELDS = \(', r'\1PF_BASE_FIELDS = (', s, count=1)
if not cnt: raise SystemExit('Не найдено определение PF_FIELDS')
s = s2
block = """    # ===== PM_STEP4: реестр пользовательских полей =====
    @property
    def PF_FIELDS(self):
        base = self.PF_BASE_FIELDS
        try:
            cols = {r[1] for r in self.conn.execute("PRAGMA table_info(plan_fact)")}
            rows = self.conn.execute(
                "SELECT key FROM pm_fields WHERE entity='plan_fact' AND visible=1 ORDER BY ord, id").fetchall()
            extra = tuple(r[0] for r in rows if r[0] in cols and r[0] not in base)
        except Exception:
            extra = ()
        return base + extra

    def _ensure_pm_fields_table(self):
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS pm_fields("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "entity TEXT NOT NULL, key TEXT NOT NULL, label TEXT NOT NULL,"
            "type TEXT NOT NULL, options TEXT DEFAULT '',"
            "width INTEGER DEFAULT 110, ord INTEGER DEFAULT 100, visible INTEGER DEFAULT 1,"
            "created_by TEXT, created_at TEXT, UNIQUE(entity, key))")
        self.conn.commit()

    def get_pm_fields(self, entity="plan_fact"):
        self._ensure_pm_fields_table()
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM pm_fields WHERE entity=? AND visible=1 ORDER BY ord, id", (entity,))]

    def get_pm_fields_all(self):
        self._ensure_pm_fields_table()
        return [dict(r) for r in self.conn.execute("SELECT * FROM pm_fields ORDER BY entity, ord, id")]

    def ensure_pm_columns(self):
        types = {"int": "INTEGER", "float": "REAL", "bool": "INTEGER"}
        for f in self.get_pm_fields_all():
            ent, key = f["entity"], f["key"]
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key or "") or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ent or ""):
                continue
            cols = {r[1] for r in self.conn.execute(f'PRAGMA table_info("{ent}")')}
            if cols and key not in cols:
                self.conn.execute(f'ALTER TABLE "{ent}" ADD COLUMN "{key}" {types.get(f["type"], "TEXT")} DEFAULT ""')
        self.conn.commit()

    def add_pm_field(self, entity, key, label, ftype="text", options="", width=110, ord_=100, device=""):
        import json as _json
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key or ""):
            return False, "Ключ поля: только латиница, цифры и _"
        if ftype not in ("text", "int", "float", "date", "bool", "list"):
            return False, "Неизвестный тип поля"
        if ftype == "list":
            try: _json.loads(options or "[]")
            except Exception: return False, "Список значений должен быть JSON-массивом"
        self._ensure_pm_fields_table()
        try:
            self.conn.execute(
                "INSERT INTO pm_fields(entity,key,label,type,options,width,ord,visible,created_by,created_at)"
                " VALUES(?,?,?,?,?,?,?,1,?,?)",
                (entity, key, label, ftype, options or "", int(width), int(ord_), device,
                 datetime.now().isoformat(timespec="seconds")))
            self.conn.commit()
        except sqlite3.IntegrityError:
            return False, "Поле с таким ключом уже есть"
        self.ensure_pm_columns()
        return True, ""

    def set_pm_field_visible(self, fid, visible):
        self.conn.execute("UPDATE pm_fields SET visible=? WHERE id=?", (1 if visible else 0, int(fid)))
        self.conn.commit()

"""
anchor = '    def update_plan_fact(self, project_id, number, data):'
if anchor not in s: raise SystemExit('Не найден def update_plan_fact')
s = s.replace(anchor, block + anchor, 1)
old = '        c.execute("CREATE INDEX IF NOT EXISTS idx_pf_links ON plan_fact_links(project_id, work_id)")\n        self.conn.commit()'
if old in s: s = s.replace(old, old + '\n        self.ensure_pm_columns()  # PM_STEP4', 1)
else: print('  внимание: хвост _ensure_plan_fact_v2 не найден')
p.write_text(s, encoding='utf-8'); print('ШАГ 4: реестр добавлен')