import sqlite3, os, sys
for p in sys.argv[1:]:
    if not os.path.exists(p):
        print(p, '— нет файла'); continue
    try:
        c = sqlite3.connect(p)
        n = c.execute("SELECT COUNT(*) FROM plan_fact").fetchone()[0]
        pr = c.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        cols = [r[1] for r in c.execute("PRAGMA table_info(plan_fact)")]
        print(f"{p}\n  размер {os.path.getsize(p)//1024} КБ | проектов {pr} | работ {n} | updated_at {'есть' if 'updated_at' in cols else 'НЕТ'} | test_pm {'есть' if 'test_pm' in cols else 'нет'}")
        c.close()
    except Exception as e:
        print(p, 'ошибка', e)