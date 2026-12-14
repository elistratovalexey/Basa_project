# -*- coding: utf-8 -*-
"""Проверка обновлений через GitHub Releases (Windows / Linux).

Не ломает существующее обновление из облака — работает параллельно.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import tkinter as tk
from tkinter import ttk, messagebox

REPO = "elistratovalexey/Basa_project"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
UA = "BasaProject-Updater/1.0"


class UpdateError(Exception):
    pass


# ======================================================================
def local_version():
    """Версия из штатного version.py (VERSION = base.build)."""
    try:
        from version import VERSION
        if VERSION:
            return str(VERSION)
    except Exception:
        pass
    return "0.0.0"


def local_build():
    """Номер сборки (число коммитов) — главный критерий сравнения."""
    try:
        from version import BUILD_NUMBER
        return int(BUILD_NUMBER or 0)
    except Exception:
        pass
    v = local_version()
    parts = re.findall(r"\d+", v)
    return int(parts[-1]) if parts else 0


def _nums(v):
    parts = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in (parts + ["0", "0", "0"])[:3])


def is_newer(remote, local):
    return _nums(remote) > _nums(local)


def _get(url, timeout=20, accept=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": accept or "application/vnd.github+json"})
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    return urllib.request.urlopen(req, timeout=timeout)


def check(timeout=20):
    """Возвращает dict релиза или None, если обновлений нет."""
    try:
        with _get(API_LATEST, timeout) as r:
            rel = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise UpdateError(f"GitHub недоступен: {type(e).__name__}: {e}")
    tag = (rel.get("tag_name") or "").lstrip("vV")
    if not tag:
        raise UpdateError("В релизе нет тега версии")
    assets = [{"name": a.get("name", ""), "url": a.get("browser_download_url", ""),
               "size": a.get("size", 0)} for a in rel.get("assets", [])]
    meta = next((a for a in assets if a["name"] == "release.json"), None)
    info = {"version": tag, "notes": rel.get("body") or "", "assets": assets,
            "published": rel.get("published_at") or "", "html_url": rel.get("html_url") or "",
            "version_code": 0}
    if meta:
        try:
            with _get(meta["url"], timeout, accept="application/octet-stream") as r:
                m = json.loads(r.read().decode("utf-8"))
            info["version"] = m.get("version") or tag
            info["version_code"] = int(m.get("versionCode") or 0)
            info["notes"] = m.get("notes") or info["notes"]
            info["sha256"] = m.get("sha256") or {}
        except Exception:
            pass
    info["local"] = local_version()
    info["local_build"] = local_build()
    remote_build = int(info.get("version_code") or 0)
    if remote_build <= 0:
        nums = re.findall(r"\d+", info["version"])
        remote_build = int(nums[-1]) if nums else 0
    info["remote_build"] = remote_build
    info["has_update"] = (remote_build > info["local_build"]) if (remote_build and info["local_build"]) \
                         else is_newer(info["version"], info["local"])
    return info


def pick_asset(info):
    """Ассет под текущую платформу."""
    system = platform.system()
    assets = info.get("assets", [])
    if system == "Windows":
        pats = (r"setup.*\.exe$", r".*\.exe$", r".*\.msi$")
    elif system == "Linux":
        pats = (r".*\.deb$", r".*linux.*\.tar\.gz$", r".*\.appimage$")
    else:
        pats = (r".*\.zip$", r".*\.tar\.gz$")
    for pat in pats:
        for a in assets:
            if re.search(pat, a["name"], re.I):
                return a
    return None


def download(url, dest, progress=None, sha256=None):
    with _get(url, timeout=120, accept="application/octet-stream") as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        h = hashlib.sha256()
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            got += len(chunk)
            if progress and total:
                progress(got, total)
    if sha256 and h.hexdigest().lower() != sha256.lower():
        os.remove(dest)
        raise UpdateError("Контрольная сумма не совпала — файл повреждён")
    return dest


def apply_update(path):
    """Запускает установщик / предлагает команду для Linux."""
    system = platform.system()
    if system == "Windows":
        os.startfile(path)                      # noqa
        return "Установщик запущен. Закройте программу и завершите установку."
    if path.endswith(".deb"):
        for cmd in (["pkexec", "dpkg", "-i", path],
                    ["x-terminal-emulator", "-e", f"sudo dpkg -i '{path}'; exec bash"]):
            try:
                subprocess.Popen(cmd)
                return "Установка запущена (введите пароль администратора)."
            except Exception:
                continue
        return f"Пакет сохранён:\n{path}\n\nУстановите вручную:\nsudo apt install '{path}'"
    if path.endswith((".tar.gz", ".tgz")):
        dst = os.path.join(os.path.expanduser("~"), "BasaProject-update")
        os.makedirs(dst, exist_ok=True)
        subprocess.Popen(["tar", "-xzf", path, "-C", dst])
        return f"Распаковано в:\n{dst}\n\nЗамените файлы программы и перезапустите."
    return f"Файл сохранён:\n{path}"


# ======================================================================
class GitHubUpdateDialog(tk.Toplevel):
    """Окно проверки/загрузки обновления с GitHub."""

    def __init__(self, parent, app=None):
        self._tk_alive = True
        self._tk_jobs = []
        super().__init__(parent)
        self.app = app
        self.info = None
        self.asset = None
        self._busy = False
        self.title("Обновление с GitHub")
        self.geometry("720x520")
        self.transient(parent)

        f = ttk.Frame(self, padding=12)
        f.pack(fill="x")
        self.lbl_cur = ttk.Label(f, text=f"Установлена версия: {local_version()}",
                                 font=("Arial", 10, "bold"))
        self.lbl_cur.pack(anchor="w")
        self.lbl_new = ttk.Label(f, text="Проверяю GitHub…", foreground="#0066cc")
        self.lbl_new.pack(anchor="w", pady=(4, 0))

        bf = ttk.LabelFrame(self, text="Что нового", padding=6)
        bf.pack(fill="both", expand=True, padx=12, pady=6)
        self.txt = tk.Text(bf, wrap=tk.WORD, height=12, state="disabled")
        vs = ttk.Scrollbar(bf, orient=tk.VERTICAL, command=self.txt.yview)
        self.txt.configure(yscroll=vs.set)
        self.txt.pack(side=tk.LEFT, fill="both", expand=True)
        vs.pack(side=tk.RIGHT, fill="y")

        self.pb = ttk.Progressbar(self, mode="determinate")
        self.pb.pack(fill="x", padx=12)
        bot = ttk.Frame(self, padding=12)
        bot.pack(fill="x")
        self.btn_get = ttk.Button(bot, text="Скачать и установить",
                                  command=self.fetch, state="disabled")
        self.btn_get.pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Проверить снова", command=self.start_check).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Страница релиза", command=self.open_page).pack(side=tk.LEFT, padx=4)
        ttk.Button(bot, text="Закрыть", command=self.destroy).pack(side=tk.RIGHT, padx=4)
        self.lbl_state = ttk.Label(self, padding=(12, 0, 12, 10), text="", foreground="gray")
        self.lbl_state.pack(fill="x")
        self.bind("<Escape>", lambda e: self.destroy())
        self.start_check()
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _tk_safe_after(self, ms, fn=None, *a):
        """after(), который не переживает закрытие окна."""
        if not getattr(self, "_tk_alive", False):
            return None
        try:
            if not self.winfo_exists():
                return None
            job = self.after(ms, self._tk_guard(fn), *a)
            self._tk_jobs.append(job)
            return job
        except tk.TclError:
            return None

    def _tk_guard(self, fn):
        def run():
            if not getattr(self, "_tk_alive", False):
                return
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            try:
                fn()
            except tk.TclError:
                pass
        return run

    def destroy(self):
        self._tk_alive = False
        for j in getattr(self, "_tk_jobs", []):
            try:
                self.after_cancel(j)
            except Exception:
                pass
        self._tk_jobs = []
        try:
            super().destroy()
        except tk.TclError:
            pass
    def _set_notes(self, text):
        self.txt.config(state="normal")
        self.txt.delete("1.0", tk.END)
        self.txt.insert("1.0", text or "(описание не заполнено)")
        self.txt.config(state="disabled")

    def start_check(self):
        if self._busy:
            return
        self._busy = True
        self.btn_get.config(state="disabled")
        self.lbl_new.config(text="Проверяю GitHub…", foreground="#0066cc")

        def work():
            try:
                info = check()
                self._tk_safe_after(0, lambda: self._checked(info))
            except Exception as e:
                m = str(e)
                self._tk_safe_after(0, lambda x=m: self._failed(x))
        threading.Thread(target=work, daemon=True).start()

    def _checked(self, info):
        self._busy = False
        self.info = info
        self.lbl_cur.config(text=f"Установлена: {info['local']} (сборка {info['local_build']})")
        self._set_notes(info.get("notes"))
        if not info["has_update"]:
            self.lbl_new.config(text=f"✓ Актуальная версия ({info['version']})", foreground="#198754")
            self.lbl_state.config(text="Обновление не требуется.")
            return
        self.asset = pick_asset(info)
        self.lbl_new.config(text=f"Доступна {info['version']} (сборка {info['remote_build']})",
                            foreground="#b02a37")
        if self.asset:
            mb = (self.asset["size"] or 0) / 1048576
            self.lbl_state.config(text=f"Файл: {self.asset['name']} · {mb:.1f} МБ")
            self.btn_get.config(state="normal")
        else:
            self.lbl_state.config(text="В релизе нет сборки для этой платформы — "
                                       "откройте страницу релиза.")

    def _failed(self, err):
        self._busy = False
        self.lbl_new.config(text="Ошибка проверки", foreground="#b02a37")
        self._set_notes(err)

    def open_page(self):
        import webbrowser
        url = (self.info or {}).get("html_url") or f"https://github.com/{REPO}/releases"
        webbrowser.open(url)

    def fetch(self):
        if self._busy or not self.asset:
            return
        self._busy = True
        self.btn_get.config(state="disabled")
        self.pb["value"] = 0
        dest = os.path.join(tempfile.gettempdir(), self.asset["name"])
        sha = (self.info.get("sha256") or {}).get(self.asset["name"])

        def prog(got, total):
            pct = got * 100 / max(total, 1)
            self._tk_safe_after(0, lambda p=pct: self.pb.configure(value=p))
            self._tk_safe_after(0, lambda g=got, t=total: self.lbl_state.config(
                text=f"Загрузка: {g / 1048576:.1f} / {t / 1048576:.1f} МБ"))

        def work():
            try:
                download(self.asset["url"], dest, prog, sha)
                msg = apply_update(dest)
                self._tk_safe_after(0, lambda: self._done(msg))
            except Exception as e:
                m = str(e)
                self._tk_safe_after(0, lambda x=m: self._dl_fail(x))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, msg):
        self._busy = False
        self.pb["value"] = 100
        self.lbl_state.config(text="Готово", foreground="#198754")
        if self.app is not None and hasattr(self.app, "log_action"):
            try:
                self.app.log_action(f"Обновление с GitHub: {self.info['version']}")
            except Exception:
                pass
        messagebox.showinfo("Обновление", msg, parent=self)

    def _dl_fail(self, err):
        self._busy = False
        self.btn_get.config(state="normal")
        self.lbl_state.config(text="Ошибка загрузки", foreground="#b02a37")
        messagebox.showerror("Обновление", err, parent=self)


def check_silent(on_update=None, log=print):
    """Тихая проверка при старте: вызывает on_update(info) только если есть новая версия."""
    def work():
        try:
            info = check(timeout=12)
            if info.get("has_update") and on_update:
                on_update(info)
        except Exception as e:
            log(f"[github_update] {e}")
    threading.Thread(target=work, daemon=True).start()