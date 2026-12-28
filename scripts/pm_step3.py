import pathlib, re, shutil, sys
p = pathlib.Path('cloud_sync.py'); s = p.read_text(encoding='utf-8')
if 'PM_STEP3' in s:
    print('ШАГ 3: уже применён'); sys.exit(0)
shutil.copy2(p, 'cloud_sync.py.bak_pm3')
n = 0
def rep(old, new):
    global s, n
    if old in s: s = s.replace(old, new, 1); n += 1
    else: print('  пропущено:', old.strip().splitlines()[0][:60])
rep('    "plan_fact": ["project_id", "number"],',
    '    "plan_fact": ["project_id", "number"],\n'
    '    "pm_fields": ["entity", "key"],            # PM_STEP3\n'
    '    "pm_schema_version": ["version"],')
rep('                    ops, conflicts = compute_merge(lc, rc, bc)\n'
    '                    result["ops"], result["conflicts"] = ops, conflicts',
    '                    ops, conflicts = compute_merge(lc, rc, bc)\n'
    '                    result["ops"] = schema_union_ops(self.snap_local, self.snap_remote) + ops  # PM_STEP3\n'
    '                    result["conflicts"] = conflicts')
rep('            tbl, cols = o["table"], o["cols"]\n            if o["op"] == "upsert":',
    '            tbl, cols = o["table"], o["cols"]\n'
    '            if o["op"] == "add_column":  # PM_STEP3\n'
    '                col = o.get("column", "")\n'
    '                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", col) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tbl):\n'
    '                    have = {r[1] for r in conn.execute(f\'PRAGMA table_info("{tbl}")\')}\n'
    '                    if have and col not in have:\n'
    '                        typ = (o.get("type") or "TEXT").upper()\n'
    '                        if typ not in ("TEXT", "INTEGER", "REAL", "NUMERIC", "BLOB"): typ = "TEXT"\n'
    '                        conn.execute(f\'ALTER TABLE "{tbl}" ADD COLUMN "{col}" {typ} DEFAULT ""\')\n'
    '                continue\n'
    '            if o["op"] == "upsert":')
helper = """

def schema_union_ops(local_path, remote_path):  # PM_STEP3
    if not local_path or not os.path.exists(local_path) or not os.path.exists(remote_path):
        return []
    lc = sqlite3.connect(local_path); rc = sqlite3.connect(remote_path)
    ops = []
    try:
        ltables = {r[0] for r in lc.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for (tbl,) in rc.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if tbl in SKIP_TABLES or tbl not in ltables: continue
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tbl): continue
            have = {r[1] for r in lc.execute(f'PRAGMA table_info("{tbl}")')}
            for r in rc.execute(f'PRAGMA table_info("{tbl}")'):
                name, typ = r[1], (r[2] or "TEXT")
                if name not in have and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    ops.append({"op": "add_column", "table": tbl, "cols": [], "column": name, "type": typ})
    finally:
        lc.close(); rc.close()
    return ops
"""
if not re.search(r'(?m)^import re$', s): s = re.sub(r'(?m)^import ', 'import re\nimport ', s, count=1)
s = s.replace('\ndef compute_merge', helper + '\ndef compute_merge', 1)
p.write_text(s, encoding='utf-8'); print('ШАГ 3: замен', n, '(ожидалось 3)')