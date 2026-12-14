# -*- coding: utf-8 -*-
import ast, pathlib, re, sys, subprocess
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = pathlib.Path(r"F:\Basa_project")
P = ROOT / "app_update.py"
s = P.read_text(encoding="utf-8")

METHOD = None
for n in ast.parse((ROOT / "_patch.py").read_text(encoding="utf-8")).body:
    if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "METHOD" for t in n.targets):
        METHOD = ast.literal_eval(n.value)
if not METHOD:
    print("НЕ НАЙДЕН METHOD в _patch.py")
    sys.exit(1)

tree = ast.parse(s)
btns = []
for node in ast.walk(tree):
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        seg = ast.get_source_segment(s, node)
        if seg and "Button(" in seg:
            btns.append((node.lineno, node.end_lineno, seg))

print("=== Кнопки в app_update.py ===")
for a, b, seg in btns:
    print(a, ":", " ".join(seg.split())[:160])

target = None
for a, b, seg in btns:
    if "Проверить" in seg:
        target = (a, b, seg)
        break
if target is None:
    print("НЕТ кнопки с 'Проверить' — пришлите список выше")
    sys.exit(1)

a, b, seg = target
mc = re.search(r"command\s*=\s*([A-Za-z_][\w\.]*)", seg)
if not mc:
    print("в кнопке нет command=:", seg)
    sys.exit(1)
print("ВЫБРАНА кнопка, старый обработчик:", mc.group(1))

if "_gh_update" in s:
    print("патч уже применён")
else:
    lines = s.split("\n")
    ind = re.match(r"\s*", lines[a - 1]).group(0)
    new_btn = seg.replace(mc.group(0), "command=self._gh_update", 1)
    cloud = seg.replace("Проверить обновление", "Проверить в облаке")
    if cloud == seg:
        cloud = seg.replace("Проверить", "Облако:")

    def with_ind(t):
        p = t.split("\n")
        return [ind + p[0]] + p[1:]

    lines[a - 1:b] = with_ind(new_btn) + with_ind(cloud)
    s2 = "\n".join(lines)
    t2 = ast.parse(s2)
    cls = next(n for n in t2.body if isinstance(n, ast.ClassDef))
    first = next(f for f in cls.body if isinstance(f, ast.FunctionDef))
    l2 = s2.split("\n")
    at = first.lineno - 1
    l2[at:at] = METHOD.rstrip("\n").split("\n")
    s2 = "\n".join(l2)
    ast.parse(s2)
    (ROOT / "app_update.py.bak").write_text(s, encoding="utf-8")
    P.write_text(s2, encoding="utf-8")
    print("OK: патч применён, бэкап app_update.py.bak")

import py_compile
py_compile.compile(str(P), doraise=True)
print("OK: синтаксис проверен")

def git(*a):
    r = subprocess.run(("git",) + a, cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(a), "->", r.returncode)
    for t in (r.stdout, r.stderr):
        if t and t.strip():
            print("   ", t.strip()[:300])
    return r

git("add", "app_update.py")
git("commit", "-m", "Обновление: проверка через GitHub Releases, облако отдельной кнопкой")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")