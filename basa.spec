# -*- mode: python ; coding: utf-8 -*-
import os
import sys
sys.path.insert(0, os.path.abspath(SPECPATH))
from version import write_version_json

_info = write_version_json(os.path.join(SPECPATH, "version.json"), channel="build")
import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
print(f"[spec] Версия сборки: {_info['full']}")
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for pkg in ("holidays", "babel", "tkcalendar", "pdfminer", "pdfplumber",
            "pypdfium2", "deep_translator", "qrcode"):
    try:
        d, b, h = collect_all(pkg)

        datas += [("version.json", "."), ("VERSION", ".")]
    except Exception as e:
        print(f"[spec] пропускаю {pkg}: {e}")

hiddenimports += collect_submodules("tabs")
hiddenimports += collect_submodules("dialogs")
hiddenimports += ["sqlite3", "openpyxl", "docx", "PIL", "PIL._tkinter_finder",
                  "terminal_log", "cloud_sync", "reminders", "settings_dialog",
                  "config", "database", "utils"]
a = Analysis(["app.py"], pathex=[], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, hookspath=[], runtime_hooks=[],
             excludes=["matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6", "pytest", "IPython"],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="BasaProject",
          debug=False, strip=False, upx=False, console=False,
          icon="app.ico" if os.path.exists("app.ico") else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="BasaProject")
