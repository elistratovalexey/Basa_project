import pathlib, shutil, sys
p = pathlib.Path('tabs/plan_fact.py'); s = p.read_text(encoding='utf-8')
if 'PM_STEP5' in s:
    print('ШАГ 5: уже применён'); sys.exit(0)
shutil.copy2(p, 'tabs/plan_fact.py.bak_pm5')
n = 0
def rep(old, new):
    global s, n
    if old in s: s = s.replace(old, new, 1); n += 1
    else: print('  пропущено:', old.strip().splitlines()[0][:70])
rep('("remind", "Напоминание", 95)]',
    '("remind", "Напоминание", 95)]\n'
    '        # PM_STEP5: колонки из реестра (в конец — индексы старых не сдвигаются)\n'
    '        self._pm_fields = []\n'
    '        try:\n'
    '            self._pm_fields = self.db_manager.get_pm_fields("plan_fact")\n'
    '        except Exception:\n'
    '            self._pm_fields = []\n'
    '        self._PF_EDIT_COLS = dict(self._PF_EDIT_COLS)\n'
    '        for _f in self._pm_fields:\n'
    '            cols = cols + (_f["key"],)\n'
    '            heads.append((_f["key"], _f["label"], int(_f.get("width") or 110)))\n'
    '            self._PF_EDIT_COLS[len(cols) - 1] = (_f["key"], {"date": "date", "int": "int",\n'
    '                                                 "float": "float", "bool": "int",\n'
    '                                                 "list": "pm_list"}.get(_f["type"], "text"))')
rep('                r.get("remind_date") or ""))',
    '                r.get("remind_date") or "",\n'
    '                *[self._pm_cell(r, _f) for _f in getattr(self, "_pm_fields", [])]))')
rep('    def on_select(self, event=None):',
    '    def _pm_cell(self, row, f):  # PM_STEP5\n'
    '        v = row.get(f["key"])\n'
    '        if v is None: return ""\n'
    '        if f["type"] == "bool":\n'
    '            return "да" if str(v).strip() not in ("", "0", "False") else ""\n'
    '        if f["type"] == "float": return f"{_num(v):g}"\n'
    '        return str(v)\n'
    '\n'
    '    def on_select(self, event=None):')
rep('        combo_kinds = ("workname", "worktype", "workstatus", "responsible", "subproject")',
    '        combo_kinds = ("workname", "worktype", "workstatus", "responsible", "subproject", "pm_list")')
rep('            ed = ttk.Combobox(tree, values=self._pf_editor_values(kind),',
    '            ed = ttk.Combobox(tree, values=self._pf_editor_values(kind, field),')
rep('    def _pf_editor_values(self, kind):',
    '    def _pf_editor_values(self, kind, field=None):\n'
    '        if kind == "pm_list":  # PM_STEP5\n'
    '            import json as _json\n'
    '            f = next((x for x in getattr(self, "_pm_fields", []) if x["key"] == field), None)\n'
    '            try:\n'
    '                return [""] + [str(x) for x in _json.loads((f or {}).get("options") or "[]")]\n'
    '            except Exception:\n'
    '                return [""]')
p.write_text(s, encoding='utf-8'); print('ШАГ 5: замен', n, '(ожидалось 6)')