import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("INSERT OR IGNORE INTO pm_fields(entity,key,label,type,width,ord,visible,created_at) VALUES('plan_fact','test_pm','Тестовое поле PM','text',130,900,1,datetime('now'))")
c.commit()
print('реестр:', [r[0] for r in c.execute("SELECT key FROM pm_fields")])