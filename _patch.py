# -*- coding: utf-8 -*-
import ast, pathlib, re, subprocess, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = pathlib.Path(r"F:\Basa_project")
P = ROOT / "app_update.py"
orig = P.read_text(encoding="utf-8")

METHOD = r'''    def _gh_update(self):
        """Проверка обновлений через GitHub Releases (основной канал)."""
        import json as _json, os as _os, re as _re, tempfile as _tf, threading as _th
        import urllib.request as _u, webbrowser as _wb
        from tkinter import messagebox as _mb
        REPO = "elistratovalexey/Basa_project"
        API = "https://api.github.com/repos/" + REPO + "/releases/latest"
        PAGE = "https://github.com/" + REPO + "/releases"
        try:
            from version import VERSION as _cur
        except Exception:
            _cur = "0.0.0"

        def _ui(fn):
            try:
                if self.winfo_exists():
                    fn()
            except Exception:
                pass

        def _nums(v):
            p = _re.findall(r"\d+", str(v or ""))
            return tuple(int(x) for x in (p + ["0", "0", "0"])[:3])

        def _finish(dest):
            _mb.showinfo("GitHub", "Загружено:" + chr(10) + dest + chr(10) + chr(10) +
                         "Запускаю установку. Закройте программу.", parent=self)
            try:
                _os.startfile(dest)
            except Exception:
                _wb.open(dest)

        def _dl(url, dest):
            try:
                r = _u.Request(url, headers={"User-Agent": "BasaUpdater"})
                with _u.urlopen(r, timeout=300) as resp, open(dest, "wb") as f:
                    while True:
                        chunk = resp.read(262144)
                        if not chunk:
                            break
                        f.write(chunk)
                _ui(lambda: _finish(dest))
            except Exception as e:
                msg = str(e)
                _ui(lambda: _mb.showerror("GitHub", "Ошибка загрузки:" + chr(10) + msg, parent=self))

        def _ask(tag, name, url, dest):
            if _mb.askyesno("Обновление " + tag,
                            "Установлена: " + _cur + chr(10) + "Доступна: " + tag + chr(10) +
                            "Файл: " + name + chr(10) + chr(10) + "Скачать и установить?",
                            parent=self):
                _th.Thread(target=lambda: _dl(url, dest), daemon=True).start()

        def _work():
            try:
                req = _u.Request(API, headers={"User-Agent": "BasaUpdater",
                                               "Accept": "application/vnd.github+json"})
                rel = _json.loads(_u.urlopen(req, timeout=25).read().decode("utf-8"))
                tag = (rel.get("tag_name") or "").lstrip("vV")
                assets = rel.get("assets") or []
                pick = None
                for a in assets:
                    if (a.get("name") or "").lower().endswith(".exe"):
                        pick = a
                        break
                if pick is None:
                    for a in assets:
                        if (a.get("name") or "").lower().endswith(".zip"):
                            pick = a
                            break
                if _nums(tag) <= _nums(_cur):
                    _ui(lambda: _mb.showinfo("GitHub",
                        "Установлена актуальная версия " + _cur + chr(10) +
                        "На GitHub: " + tag, parent=self))
                    return
                if pick is None:
                    _ui(lambda: _mb.showwarning("GitHub",
                        "Версия " + tag + " есть, но сборки для Windows нет.", parent=self))
                    _wb.open(rel.get("html_url") or PAGE)
                    return
                name = pick.get("name") or "update.exe"
                url = pick.get("browser_download_url")
                dest = _os.path.join(_tf.gettempdir(), name)
                _ui(lambda: _ask(tag, name, url, dest))
            except Exception as e:
                msg = str(e)
                _ui(lambda: _mb.showerror("GitHub",
                    "Не удалось проверить обновление:" + chr(10) + msg, parent=self))

        _th.Thread(target=_work, daemon=True).start()

'''

if "_gh_update" in orig:
    print("патч уже применён")
else:
    rx = re.compile(r'(text="Проверить обновление",\s*command=)(self\.\w+)')
    m = rx.search(orig)
    if not m:
        print("ОШИБКА: не найдена кнопка 'Проверить обновление'")
        sys.exit(1)
    old = m.group(2)
    print("старый обработчик:", old)
    tree = ast.parse(orig)
    cls = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
    first = next(f for f in cls.body if isinstance(f, ast.FunctionDef))
    lines = orig.split("\n")
    at = first.lineno - 1
    lines[at:at] = METHOD.rstrip("\n").split("\n")
    s = "\n".join(lines)
    s = rx.sub(lambda mm: mm.group(1) + "self._gh_update", s, count=1)
    out, done = [], False
    for l in s.split("\n"):
        out.append(l)
        if not done and 'text="Проверить обновление"' in l:
            c = l.replace('text="Проверить обновление"', 'text="Проверить в облаке"')
            c = re.sub(r"command=self\.\w+", "command=" + old, c)
            out.append(c)
            done = True
    s = "\n".join(out)
    ast.parse(s)
    (ROOT / "app_update.py.bak").write_text(orig, encoding="utf-8")
    P.write_text(s, encoding="utf-8")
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
            print("   ", t.strip()[:400])
    return r

git("rm", "--cached", "version.json")
gi = ROOT / ".gitignore"
txt = gi.read_text(encoding="utf-8") if gi.exists() else ""
if "version.json" not in txt.split("\n"):
    gi.write_text(txt + "\nversion.json\n", encoding="utf-8")
vj = ROOT / "version.json"
if vj.exists():
    vj.unlink()

git("add", "app_update.py", ".gitignore")
git("commit", "-m", "Обновление: проверка через GitHub Releases; version.json не в git")
git("push")

base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово. Релиз: https://github.com/elistratovalexey/Basa_project/actions")