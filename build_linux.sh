#!/usr/bin/env bash
# Сборщик для Ubuntu: check | run | exe | onefile | deb | apk | all | clean
set -euo pipefail
APP=basa-project
VER=$(date +%Y.%m.%d)
cd "$(dirname "$0")"
V=.venv-build
PY=$V/bin/python
MODE=${1:-all}

sys_deps() {
  local need=()
  python3 -c 'import tkinter' 2>/dev/null || need+=(python3-tk)
  python3 -m venv --help >/dev/null 2>&1 || need+=(python3-venv)
  command -v dpkg-deb >/dev/null || need+=(dpkg-dev)
  if ((${#need[@]})); then
    echo "== ставлю: ${need[*]}"
    sudo apt-get update -qq && sudo apt-get install -y "${need[@]}"
  fi
}

mkvenv() {
  if [[ ! -x $PY ]]; then
    echo "== создаю $V"
    python3 -m venv "$V"
    "$PY" -m pip install -q -U pip wheel setuptools
  fi
  if [[ -f requirements.txt ]]; then "$PY" -m pip install -q -r requirements.txt || true; fi
  "$PY" -m pip install -q pyinstaller openpyxl pillow pymupdf pytesseract
  echo "== $("$PY" -V)"
}

check() {
  echo "== проверка синтаксиса"
  "$PY" - <<'PY'
import ast, pathlib, sys
SKIP = {".venv-build",".venv","venv","venv_win",".git","build","dist",
        "__pycache__","app","gradle",".gradle","logs","backups"}
bad = []
fs = [p for p in pathlib.Path(".").rglob("*.py") if not any(x in p.parts for x in SKIP)]
for p in fs:
    try: ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
    except SyntaxError as e: bad.append(f"{p}:{e.lineno}: {e.msg}")
print("файлов:", len(fs), "| ошибок:", len(bad))
for b in bad: print("  ERROR", b)
sys.exit(1 if bad else 0)
PY
  if [[ -f preflight_check.py ]]; then echo "== preflight"; "$PY" preflight_check.py; fi
}

build_exe() {
  local one=${1:-0}
  mkvenv; check
  echo "== фиксирую версию"
  "$PY" version.py --write || true
  "$PY" version.py
  echo "== PyInstaller (onefile=$one)"
  BASA_ONEFILE=$one "$PY" -m PyInstaller --noconfirm --clean basa_linux.spec
  if [[ $one == 0 ]]; then
    printf '#!/usr/bin/env bash\ncd "$(dirname "$0")"\nexec ./%s "$@"\n' "$APP" > "dist/$APP/Запуск.sh"
    chmod +x "dist/$APP/Запуск.sh"
    tar -czf "dist/$APP-linux-$VER.tar.gz" -C dist "$APP"
    echo "✓ dist/$APP-linux-$VER.tar.gz"
  fi
  echo "✓ dist/$APP"
}

build_deb() {
  [[ -d dist/$APP ]] || build_exe 0
  echo "== .deb"
  local P=build/deb A; A=$(dpkg --print-architecture)
  rm -rf "$P"; mkdir -p "$P/DEBIAN" "$P/opt/$APP" "$P/usr/bin" "$P/usr/share/applications"
  cp -a "dist/$APP/." "$P/opt/$APP/"
  { printf 'Package: %s\nVersion: %s\nSection: office\nPriority: optional\n' "$APP" "$VER"
    printf 'Architecture: %s\nDepends: libtk8.6 | libtk8.7\n' "$A"
    printf 'Maintainer: Alexey Elistratov <elistratov@vektor-grupp.ru>\n'
    printf 'Description: Управление проектами\n Учёт проектов, заказов, закупок, склада, План-Факт, переписка.\n'
  } > "$P/DEBIAN/control"
  printf '#!/usr/bin/env bash\nexec /opt/%s/%s "$@"\n' "$APP" "$APP" > "$P/usr/bin/$APP"
  chmod 755 "$P/usr/bin/$APP"
  printf '[Desktop Entry]\nType=Application\nName=Управление проектами\nExec=/opt/%s/%s\nTerminal=false\nCategories=Office;ProjectManagement;\n' "$APP" "$APP" \
    > "$P/usr/share/applications/$APP.desktop"
  dpkg-deb --build --root-owner-group "$P" "dist/${APP}_${VER}_${A}.deb"
  echo "✓ dist/${APP}_${VER}_${A}.deb"
}

case "$MODE" in
  check)   mkvenv; check ;;
  run)     mkvenv; exec "$PY" app.py ;;
  exe)     sys_deps; build_exe 0 ;;
  onefile) sys_deps; build_exe 1 ;;
  deb)     sys_deps; build_deb ;;
  apk)     chmod +x gradlew 2>/dev/null || true; ./gradlew assembleDebug --no-daemon ;;
  all)     sys_deps; build_exe 0; build_deb ;;
  clean)   rm -rf build dist "$V"; echo "✓ очищено" ;;
  *)       echo "режим: check|run|exe|onefile|deb|apk|all|clean"; exit 1 ;;
esac
