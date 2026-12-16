# -*- coding: utf-8 -*-
import ast, pathlib, re, sys, subprocess
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = pathlib.Path(r"F:\Basa_project")
TARGET = ROOT / "dialogs" / "update_dialog.py"
if not TARGET.exists():
    print("НЕТ dialogs/update_dialog.py")
    sys.exit(1)
print("ЦЕЛЬ:", TARGET.relative_to(ROOT))

s = TARGET.read_text(encoding="utf-8")
tree = ast.parse(s)

btns = []
for node in ast.walk(tree):
    if not isinstance(node, ast.Call):
        continue
    name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
    if name != "Button":
        continue
    kw = {k.arg: k.value for k in node.keywords}
    txt = kw["text"].value if "text" in kw and isinstance(kw["text"], ast.Constant) else None
    cmd = ast.get_source_segment(s, kw["command"]) if "command" in kw else None
    btns.append((node, txt, cmd))

print("=== Button-вызовы ===")
for node, txt, cmd in btns:
    print(" ", node.lineno, "| text=", repr(txt), "| command=", cmd)

pick = None
for b in btns:
    if b[1] and "Проверить" in str(b[1]):
        pick = b
        break
if pick is None:
    print("НЕТ кнопки с 'Проверить' — пришлите список выше")
    sys.exit(1)

node, txt, cmd = pick
if not cmd:
    print("у кнопки нет command=")
    sys.exit(1)
old = cmd.strip()
old_meth = old.split(".", 1)[1] if old.startswith("self.") else old
print("ВЫБРАНО:", repr(txt), "| обработчик:", old)

METHOD = None
for n in ast.parse((ROOT / "_patch.py").read_text(encoding="utf-8")).body:
    if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "METHOD" for t in n.targets):
        METHOD = ast.literal_eval(n.value)
if not METHOD:
    print("НЕ НАЙДЕН METHOD в _patch.py")
    sys.exit(1)

fb_old = ('                _ui(lambda: _mb.showerror("GitHub",\n'
          '                    "Не удалось проверить обновление:" + chr(10) + msg, parent=self))')
fb_new = ('                def _fb():\n'
          '                    try:\n'
          '                        self.' + old_meth + '()\n'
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
    offs = [0]
    for l in lines:
        offs.append(offs[-1] + len(l) + 1)
    a = offs[node.lineno - 1] + node.col_offset
    b = offs[node.end_lineno - 1] + node.end_col_offset
    seg = s[a:b]
    new_seg = re.sub(r"command\s*=\s*[\w\.]+", "command=self._gh_update", seg, count=1)
    s2 = s[:a] + new_seg + s[b:]

    t2 = ast.parse(s2)
    cls = None
    for n in ast.walk(t2):
        if isinstance(n, ast.ClassDef) and n.lineno <= node.lineno <= n.end_lineno:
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
    TARGET.with_suffix(".py.bak").write_text(s, encoding="utf-8")
    TARGET.write_text(s2, encoding="utf-8")
    print("OK: патч применён в класс", cls.name)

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

git("add", "dialogs/update_dialog.py")
git("commit", "-m", "Окно обновления: проверка через GitHub Releases, облако как запасной канал")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")