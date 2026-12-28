import sqlite3, sys
c = sqlite3.connect(sys.argv[1]); c.row_factory = sqlite3.Row
c.execute("INSERT OR IGNORE INTO pm_fields(entity,key,label,type,width,ord,visible,created_at) VALUES('plan_fact','test_pm','Тестовое поле PM','text',130,900,1,datetime('now'))")
c.commit()
print('поля реестра:', [dict(r)['key'] for r in c.execute("SELECT key FROM pm_fields")])
print('колонки plan_fact (хвост):', [r[1] for r in c.execute("PRAGMA table_info(plan_fact)")][-6:])
print('последние правки:', [tuple(r) for r in c.execute("SELECT number, name, updated_at FROM plan_fact ORDER BY updated_at DESC LIMIT 3")])