import sqlite3, sys, pathlib, shutil
db = pathlib.Path(sys.argv[1])
if not db.exists():
    print('БД не найдена:', db); sys.exit(1)
bak = db.with_suffix(db.suffix + '.bak_pm1')
if not bak.exists():
    shutil.copy2(db, bak); print('копия БД:', bak)
c = sqlite3.connect(str(db))
c.executescript("""
CREATE TABLE IF NOT EXISTS pm_fields(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity TEXT NOT NULL, key TEXT NOT NULL, label TEXT NOT NULL,
  type TEXT NOT NULL, options TEXT DEFAULT '',
  width INTEGER DEFAULT 110, ord INTEGER DEFAULT 100, visible INTEGER DEFAULT 1,
  created_by TEXT, created_at TEXT, UNIQUE(entity, key));
CREATE TABLE IF NOT EXISTS pm_schema_version(version INTEGER DEFAULT 1, updated_at TEXT);
CREATE TABLE IF NOT EXISTS sync_tombstones(
  tbl TEXT NOT NULL, row_key TEXT NOT NULL, ts TEXT NOT NULL, device TEXT DEFAULT '',
  PRIMARY KEY(tbl, row_key));
CREATE TABLE IF NOT EXISTS sync_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, device TEXT, action TEXT, details TEXT);
""")
for tbl in ('plan_fact', 'projects'):
    cols = [r[1] for r in c.execute(f'PRAGMA table_info({tbl})')]
    if not cols:
        print('нет таблицы', tbl); continue
    if 'updated_at' not in cols:
        c.execute(f'ALTER TABLE {tbl} ADD COLUMN updated_at TEXT DEFAULT ""')
        print('добавлена updated_at в', tbl)
    else:
        print('updated_at уже есть в', tbl)
c.execute("INSERT OR IGNORE INTO pm_schema_version(version, updated_at) VALUES(1, datetime('now'))")
c.commit()
print('таблицы:', [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'pm_%'")])
c.close()
