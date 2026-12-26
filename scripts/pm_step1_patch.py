import pathlib, shutil, sys
p = pathlib.Path('database.py')
s = p.read_text(encoding='utf-8')
if 'PM_STEP1' in s:
    print('database.py уже пропатчен'); sys.exit(0)
shutil.copy2(p, 'database.py.bak_pm1')
n = 0
def rep(old, new, where=None):
    global s, n
    if where:
        i = s.find(where)
        if i < 0:
            print('  не найден блок:', where); return
        seg = s[i:i+2500]
        if old in seg:
            s = s[:i] + seg.replace(old, new, 1) + s[i+2500:]; n += 1
        else:
            print('  пропущено в блоке', where, ':', old[:50])
    else:
        if old in s:
            s = s.replace(old, new, 1); n += 1
        else:
            print('  пропущено:', old[:60])

old1 = """("baseline_end", "TEXT DEFAULT ''")):"""
new1 = """("baseline_end", "TEXT DEFAULT ''"),
                         ("updated_at", "TEXT DEFAULT ''")):  # PM_STEP1"""
rep(old1, new1)
rep('cols = ("project_id", "number") + self.PF_FIELDS + ("baseline_start", "baseline_end")',
    'cols = ("project_id", "number") + self.PF_FIELDS + ("baseline_start", "baseline_end", "updated_at")',
    'def add_plan_fact')
rep('[d["start_plan"], d["end_plan"]]',
    '[d["start_plan"], d["end_plan"], datetime.now().isoformat(timespec="seconds")]',
    'def add_plan_fact')
rep('sets = ",".join(f"{k}=?" for k in self.PF_FIELDS)',
    'sets = ",".join(f"{k}=?" for k in self.PF_FIELDS) + ",updated_at=?"',
    'def update_plan_fact')
rep('[d[k] for k in self.PF_FIELDS] + [project_id, number])',
    '[d[k] for k in self.PF_FIELDS] + [datetime.now().isoformat(timespec="seconds"), project_id, number])',
    'def update_plan_fact')
rep('c.execute("DELETE FROM plan_fact WHERE project_id=? AND number=?", (project_id, number))',
    'c.execute("DELETE FROM plan_fact WHERE project_id=? AND number=?", (project_id, number))\n'
    '        try:  # PM_STEP1: удаление не должно «воскресать» при слиянии\n'
    '            from cloud_sync import mark_deleted\n'
    '            mark_deleted(self.conn, "plan_fact", {"project_id": project_id, "number": number})\n'
    '        except Exception as e:\n'
    '            print("[pm] tombstone:", e)',
    'def delete_plan_fact')
p.write_text(s, encoding='utf-8')
print('замен:', n, '(ожидалось 6)')
