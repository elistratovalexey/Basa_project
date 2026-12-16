# -*- coding: utf-8 -*-
import ast, pathlib, re, sys, subprocess
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = pathlib.Path(r"F:\Basa_project")
SKIP = {".git", "build", "dist", "__pycache__", "app", "gradle", ".gradle", "logs", "backups", ".venv-build"}
files = [p for p in ROOT.rglob("*.py") if not any(x in p.parts for x in SKIP)]

hits = []
for p in files:
    try:
        t = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        continue
    if "Проверить обновление" in t:
        hits.append(p)
print("=== Файлы с текстом 'Проверить обновление' ===")
for p in hits:
    print("  ", p.relative_to(ROOT))
if not hits:
    print("  НИ ОДНОГО — пришлите вывод поиска ниже")
    sys.exit(1)

TARGET = hits[0]
s = TARGET.read_text(encoding="utf-8")
tree = ast.parse(s)

btns = []
for node in ast.walk(tree):
    if not isinstance(node, ast.Call):
        continue
    fn = node.func
    name = getattr(fn, "attr", None) or getattr(fn, "id", None)
    if name != "Button":
        continue
    kw = {k.arg: k.value for k in node.keywords}
    txt = None
    if "text" in kw and isinstance(kw["text"], ast.Constant):
        txt = kw["text"].value
    cmd = ast.get_source_segment(s, kw["command"]) if "command" in kw else None
    btns.append((node.lineno, node.end_lineno, txt, cmd))

print("=== Button-вызовы в", TARGET.name, "===")
for ln, el, txt, cmd in btns:
    print("  строка", ln, "| text=", repr(txt), "| command=", cmd)

pick = None
for b in btns:
    if b[2] and "Проверить" in str(b[2]):
        pick = b
        break
if pick is None:
    print("НЕТ кнопки с 'Проверить' — пришлите список выше")
    sys.exit(1)

ln, el, txt, cmd = pick
if not cmd:
    print("у кнопки нет command=")
    sys.exit(1)
old = cmd.strip()
print("ВЫБРАНО:", repr(txt), "обработчик:", old)

METHOD = None
for n in ast.parse((ROOT / "_patch.py").read_text(encoding="utf-8")).body:
    if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "METHOD" for t in n.targets):
        METHOD = ast.literal_eval(n.value)
if not METHOD:
    print("НЕ НАЙДЕН METHOD в _patch.py")
    sys.exit(1)

fb_old = '                _ui(lambda: _mb.showerror("GitHub",\n                    "Не удалось проверить обновление:" + chr(10) + msg, parent=self))'
fb_new = ('                def _fb():\n'
          '                    try:\n'
          '                        self.' + old.replace("self.", "", 1) + '()\n'
          '                    except Exception:\n'
          '                        pass\n'
          '                _ui(_fb)')
if fb_old in METHOD:
    METHOD = METHOD.replace(fb_old, fb_new, 1)
    print("fallback на облако добавлен")

if "_gh_update" in s:
    print("патч уже применён")
else:
    lines = s.split("\n")
    seg = "\n".join(lines[ln - 1:el])
    new_seg = re.sub(r"command\s*=\s*[A-Za-z_][\w\.]*", "command=self._gh_update", seg, count=1)
    lines[ln - 1:el] = new_seg.split("\n")
    s2 = "\n".join(lines)
    t2 = ast.parse(s2)
    cls = None
    for n in ast.walk(t2):
        if isinstance(n, ast.ClassDef):
            seg2 = ast.get_source_segment(s2, n) or ""
            if "_gh_update" in seg2 or "Проверить" in seg2:
                cls = n
                break
    if cls is None:
        cls = next(n for n in t2.body if isinstance(n, ast.ClassDef))
    first = next(f for f in cls.body if isinstance(f, ast.FunctionDef))
    l2 = s2.split("\n")
    at = first.lineno - 1
    l2[at:at] = METHOD.rstrip("\n").split("\n")
    s2 = "\n".join(l2)
    ast.parse(s2)
    TARGET.with_suffix(".py.bak2").write_text(s, encoding="utf-8")
    TARGET.write_text(s2, encoding="utf-8")
    print("OK: патч применён ->", TARGET.name)

import py_compile
py_compile.compile(str(TARGET), doraise=True)
print("OK: синтаксис проверен")

def git(*a):
    r = subprocess.run(("git",) + a, cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(a), "->", r.returncode)
    for t in (r.stdout, r.stderr):
        if t and t.strip():
            print("   ", t.strip()[:300])
    return r

git("add", str(TARGET.relative_to(ROOT)))
git("commit", "-m", "Обновление: проверка GitHub Releases, облако как запасной канал")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")