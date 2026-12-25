# -*- coding: utf-8 -*-
"""Панель вложенных файлов с предпросмотром: изображения, PDF, текст, docx, xlsx."""
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

IMG = (".png", ".gif", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff")
TXT = (".txt", ".csv", ".log", ".md", ".json", ".xml", ".ini")


def human(n):
    n = float(n or 0)
    for u in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024:
            return "%.0f %s" % (n, u)
        n /= 1024
    return "%.1f ТБ" % n


def extract(path, limit=12000):
    """('text', строка) | ('pil', Image) | ('none', сообщение) — выполняется в потоке."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in TXT:
            with open(path, encoding="utf-8", errors="replace") as f:
                return ("text", f.read(limit))
        if ext in IMG:
            try:
                from PIL import Image
                im = Image.open(path)
                im.load()
                return ("pil", im)
            except ImportError:
                if ext in (".png", ".gif"):
                    return ("tkimg", path)
                return ("none", "Для просмотра %s нужен Pillow:\npy -m pip install pillow" % ext)
        if ext == ".pdf":
            try:
                import pypdfium2 as pdfium
                from PIL import Image
                doc = pdfium.PdfDocument(path)
                page = doc[0]
                bmp = page.render(scale=1.6)
                im = bmp.to_pil()
                return ("pil", im)
            except Exception:
                try:
                    import pdfplumber
                    with pdfplumber.open(path) as pdf:
                        t = (pdf.pages[0].extract_text() or "")[:limit]
                    return ("text", t or "PDF без текстового слоя — нажмите «Открыть».")
                except Exception:
                    return ("none", "PDF: установите pypdfium2 + pillow\npy -m pip install pypdfium2 pillow")
        if ext == ".docx":
            try:
                import docx
                d = docx.Document(path)
                parts = [p.text for p in d.paragraphs if p.text.strip()]
                for t in d.tables[:4]:
                    for row in t.rows[:40]:
                        parts.append(" | ".join(c.text.strip() for c in row.cells))
                return ("text", "\n".join(parts)[:limit] or "Документ пуст.")
            except Exception as e:
                return ("none", "docx: %s" % e)
        if ext in (".xlsx", ".xlsm"):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(path, data_only=True)
                ws = wb.worksheets[0]
                out = []
                for r in ws.iter_rows(max_row=60, values_only=True):
                    out.append(" | ".join("" if c is None else str(c) for c in r))
                return ("text", "\n".join(out)[:limit])
            except Exception as e:
                return ("none", "xlsx: %s" % e)
    except Exception as e:
        return ("none", str(e))
    return ("none", "Предпросмотр недоступен для %s.\nНажмите «Открыть»." % ext)


def attach_preview(win, db, entity, entity_id, project="", host_btn_text="Сохранить"):
    """Панель «Вложенные файлы» над рядом кнопок окна."""
    def all_w(w):
        out = []
        def walk(x):
            for c in x.winfo_children():
                out.append(c); walk(c)
        walk(w)
        return out

    btn = None
    for w in all_w(win):
        if isinstance(w, (ttk.Button, tk.Button)):
            try:
                if str(w.cget("text")).strip() == host_btn_text:
                    btn = w
                    break
            except Exception:
                pass
    host = btn.master.master if btn is not None else win
    box = ttk.LabelFrame(host, text="Вложенные файлы", padding=6)
    placed = False
    if btn is not None:
        try:
            box.pack(fill="both", expand=False, padx=10, pady=(0, 6), before=btn.master)
            placed = True
        except Exception:
            placed = False
    if not placed:
        try:
            box.pack(side=tk.BOTTOM, fill="x", padx=10, pady=(0, 6))
        except Exception:
            try:
                box.grid(row=98, column=0, columnspan=8, sticky="ew", padx=10, pady=6)
            except Exception:
                return False

    left = ttk.Frame(box); left.pack(side=tk.LEFT, fill="y")
    lb = tk.Listbox(left, width=38, height=6, exportselection=False)
    lb.pack(fill="y", expand=True)
    right = ttk.Frame(box); right.pack(side=tk.LEFT, fill="both", expand=True, padx=(8, 0))
    txt = tk.Text(right, height=6, wrap=tk.WORD)
    img_lbl = ttk.Label(right, anchor="center")
    txt.pack(fill="both", expand=True)
    txt.config(state="disabled")

    bar = ttk.Frame(box); bar.pack(side=tk.BOTTOM, fill="x", pady=(4, 0))
    state = {"rows": [], "photo": None, "busy": False}

    def show_text(s):
        img_lbl.pack_forget()
        txt.pack(fill="both", expand=True)
        txt.config(state="normal")
        txt.delete("1.0", tk.END)
        txt.insert("1.0", s)
        txt.config(state="disabled")

    def show_img(im):
        try:
            from PIL import ImageTk
            im = im.copy()
            im.thumbnail((520, 190))
            state["photo"] = ImageTk.PhotoImage(im)
            txt.pack_forget()
            img_lbl.configure(image=state["photo"])
            img_lbl.pack(fill="both", expand=True)
        except Exception as e:
            show_text("Не удалось показать изображение: %s" % e)

    def preview(ev=None):
        sel = lb.curselection()
        if not sel:
            return
        r = state["rows"][sel[0]]
        path = r.get("path") or ""
        if not path or not os.path.isfile(path):
            show_text(r.get("url") or "Файл не найден на диске.")
            return
        show_text("Загрузка…")

        def work():
            kind, payload = extract(path)

            def done():
                state["busy"] = False
                if kind == "text":
                    show_text(payload)
                elif kind == "pil":
                    show_img(payload)
                elif kind == "tkimg":
                    try:
                        state["photo"] = tk.PhotoImage(file=payload)
                        txt.pack_forget()
                        img_lbl.configure(image=state["photo"])
                        img_lbl.pack(fill="both", expand=True)
                    except Exception as e:
                        show_text(str(e))
                else:
                    show_text(payload)
            try:
                win.after(0, done)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def reload_files():
        lb.delete(0, tk.END)
        try:
            state["rows"] = [dict(r) for r in db.get_item_files(entity, entity_id)]
        except Exception:
            state["rows"] = []
        for r in state["rows"]:
            p = r.get("path") or ""
            size = human(os.path.getsize(p)) if p and os.path.isfile(p) else ("ссылка" if r.get("url") else "—")
            lb.insert(tk.END, "%s · %s · %s" % (r.get("kind") or "Файл",
                                              r.get("title") or os.path.basename(p) or r.get("url"), size))
        box.configure(text="Вложенные файлы (%d)" % len(state["rows"]))
        if state["rows"]:
            lb.selection_set(0)
            preview()
        else:
            show_text("Файлов нет. Нажмите «Добавить файл» или кнопку «Файл».")

    def open_sel():
        sel = lb.curselection()
        if not sel:
            return
        r = state["rows"][sel[0]]
        target = r.get("path") or r.get("url")
        if not target:
            return
        if str(target).startswith(("http://", "https://")):
            import webbrowser
            webbrowser.open(target)
            return
        try:
            os.startfile(target)
        except Exception as e:
            messagebox.showerror("Открыть", str(e), parent=win)

    def add_file():
        p = filedialog.askopenfilename(parent=win, title="Файл к рейсу")
        if not p:
            return
        try:
            db.add_item_file(entity, entity_id, "Прочее", src_path=p,
                             title=os.path.basename(p), project_name=project or "")
        except Exception as e:
            messagebox.showerror("Файл", str(e), parent=win)
            return
        reload_files()

    def manage():
        try:
            from dialogs.item_files_dialog import ItemFilesDialog
            ItemFilesDialog(win, db, entity, entity_id,
                            title="Рейс №%s" % entity_id, project_name=project or "")
        except Exception as e:
            messagebox.showerror("Файлы", str(e), parent=win)
            return
        reload_files()

    ttk.Button(bar, text="Открыть", command=open_sel).pack(side=tk.LEFT, padx=2)
    ttk.Button(bar, text="Добавить файл", command=add_file).pack(side=tk.LEFT, padx=2)
    ttk.Button(bar, text="Все файлы / удалить", command=manage).pack(side=tk.LEFT, padx=2)
    ttk.Button(bar, text="Обновить", command=reload_files).pack(side=tk.LEFT, padx=2)
    lb.bind("<<ListboxSelect>>", preview)
    lb.bind("<Double-1>", lambda e: open_sel())
    reload_files()
    return box
