# -*- coding: utf-8 -*-
import pathlib, re, subprocess, sys
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
ROOT = pathlib.Path(r"F:\Basa_project")
URL = "https://maven-central.storage-download.googleapis.com/maven2/"
changed = []

# 1. Зеркало Maven Central первым в каждом блоке repositories
targets = [p for p in (ROOT / "settings.gradle.kts", ROOT / "settings.gradle",
                       ROOT / "build.gradle.kts", ROOT / "build.gradle",
                       ROOT / "app" / "build.gradle.kts", ROOT / "app" / "build.gradle")
           if p.exists()]
if not targets:
    print("НЕТ gradle-файлов — проверьте путь репозитория")
    sys.exit(1)
for p in targets:
    s = p.read_text(encoding="utf-8")
    if "storage-download.googleapis.com" in s:
        print("–", p.name, "зеркало уже есть")
        continue
    kts = p.name.endswith(".kts")
    out, hit = [], 0
    for l in s.split("\n"):
        out.append(l)
        m = re.match(r"^(\s*)repositories\s*\{\s*$", l)
        if m:
            ind = m.group(1) + "    "
            out.append(ind + ('maven { url = uri("%s") }' % URL if kts
                              else "maven { url '%s' }" % URL))
            hit += 1
    if hit:
        p.with_suffix(p.suffix + ".bak_dep").write_text(s, encoding="utf-8")
        p.write_text("\n".join(out), encoding="utf-8")
        changed.append("%s: блоков repositories — %d" % (p.name, hit))
        print("OK:", p.name, "→ зеркало добавлено в", hit, "блок(ов)")
    else:
        print("–", p.name, "блоков repositories нет")

# 2. Таймауты HTTP для Gradle
gp = ROOT / "gradle.properties"
txt = gp.read_text(encoding="utf-8") if gp.exists() else ""
add = []
for k, v in (("systemProp.org.gradle.internal.http.connectionTimeout", "120000"),
             ("systemProp.org.gradle.internal.http.socketTimeout", "120000"),
             ("systemProp.org.gradle.internal.repository.max.tentatives", "5"),
             ("systemProp.org.gradle.internal.repository.initial.backoff", "2000")):
    if k not in txt:
        add.append("%s=%s" % (k, v))
if add:
    gp.write_text((txt.rstrip() + "\n\n" + "\n".join(add) + "\n").lstrip(), encoding="utf-8")
    print("OK: gradle.properties →", ", ".join(a.split("=")[0].split(".")[-1] for a in add))

# 3. Workflow: свежие actions + повторы сборки
W = ROOT / ".github" / "workflows"
UP = {"actions/checkout@v4": "actions/checkout@v5",
      "actions/setup-java@v4": "actions/setup-java@v5",
      "actions/setup-python@v5": "actions/setup-python@v6",
      "gradle/actions/setup-gradle@v3": "gradle/actions/setup-gradle@v4"}
RETRY = ["for i in 1 2 3; do",
         "  gradle assembleDebug --no-daemon && exit 0",
         '  echo "::warning::Сборка не удалась (попытка $i) — пауза 90 с"',
         "  sleep 90",
         "done",
         "exit 1"]
for p in sorted(W.glob("*.yml")):
    s = p.read_text(encoding="utf-8")
    orig = s
    for a, b in UP.items():
        s = s.replace(a, b)
    lines = s.split("\n")
    out = []
    for l in lines:
        m = re.match(r"^(\s*)run:\s*gradle assembleDebug --no-daemon\s*$", l)
        if m:
            ind = m.group(1)
            out.append(ind + "run: |")
            for r in RETRY:
                out.append(ind + "  " + r)
        else:
            out.append(l)
    s = "\n".join(out)
    if s != orig:
        p.with_suffix(".yml.bak_dep").write_text(orig, encoding="utf-8")
        p.write_text(s, encoding="utf-8")
        print("OK:", p.name, "→ actions обновлены, повторы сборки добавлены")

print("\nИзменено:", "; ".join(changed) if changed else "репозитории уже с зеркалом")

def git(*a):
    r = subprocess.run(("git",) + a, cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("git", " ".join(a), "->", r.returncode)
    for t in (r.stdout, r.stderr):
        if t and t.strip():
            print("   ", t.strip()[:300])
    return r

git("add", "-A")
git("commit", "-m", "CI: зеркало Maven Central, повторы сборки, таймауты, свежие actions")
git("push")
base = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
build = git("rev-list", "--count", "HEAD").stdout.strip()
tag = "v" + base + "." + build
print("НОВЫЙ ТЕГ:", tag)
git("tag", tag)
git("push", "origin", tag)
print("Готово: https://github.com/elistratovalexey/Basa_project/actions")