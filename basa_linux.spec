# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules

ONEFILE = os.environ.get("BASA_ONEFILE", "0") == "1"
APP = "basa-project"

hidden = []
for pkg in ("tabs", "dialogs"):
    if os.path.isdir(pkg):
        hidden += collect_submodules(pkg)
hidden += ["version","database","utils","paths","config","cloud_sync","reminders",
           "mail_db","mail_sync","mail_client","mail_extract","mail_analytics","mail_send",
           "ocr_utils","openpyxl","openpyxl.cell._writer",
           "PIL","PIL.Image","PIL.ImageOps","PIL.ImageFilter","fitz","pytesseract",
           "tkinter","tkinter.ttk","tkinter.filedialog","tkinter.messagebox",
           "tkinter.simpledialog","sqlite3","smtplib","imaplib","webbrowser"]

datas = [(f, ".") for f in ("icon.png","icon.ico","requirements.txt","version.json","VERSION") if os.path.isfile(f)]
datas += [(d, d) for d in ("res","assets","data") if os.path.isdir(d)]

a = Analysis(["app.py"], pathex=["."], binaries=[], datas=datas,
             hiddenimports=hidden, hookspath=[], runtime_hooks=[],
             excludes=["pytest","unittest","pydoc","matplotlib","IPython","jupyter"],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts,
          a.binaries if ONEFILE else [],
          a.datas if ONEFILE else [],
          [], exclude_binaries=not ONEFILE, name=APP,
          debug=False, strip=False, upx=False, console=False,
          icon="icon.ico" if os.path.isfile("icon.ico") else None)
if not ONEFILE:
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP)
