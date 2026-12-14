# -*- coding: utf-8 -*-
"""OCR сканов и «факсимильных» счетов: pytesseract + рендер PDF через PyMuPDF.

Установка:
    pip install pytesseract pymupdf pillow
    Windows: https://github.com/UB-Mannheim/tesseract/wiki  (галочка Russian)
    Linux:   sudo apt install tesseract-ocr tesseract-ocr-rus
"""
import os
import shutil

TESS_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract", "/usr/local/bin/tesseract",
]


class OcrError(Exception):
    pass


def find_tesseract():
    exe = shutil.which("tesseract")
    if exe:
        return exe
    for p in TESS_CANDIDATES:
        if os.path.isfile(p):
            return p
    return None


def available():
    try:
        import pytesseract  # noqa
    except ImportError:
        return False, "Не установлен pytesseract:  pip install pytesseract"
    exe = find_tesseract()
    if not exe:
        return False, ("Не найден Tesseract OCR.\n"
                       "Windows: установите UB-Mannheim Tesseract (с русским языком).\n"
                       "Linux: sudo apt install tesseract-ocr tesseract-ocr-rus")
    return True, exe


def _prep(img):
    """Предобработка для факсимиле: ч/б, контраст, лёгкая бинаризация."""
    from PIL import ImageOps, ImageFilter
    img = img.convert("L")
    img = ImageOps.autocontrast(img, cutoff=1)
    img = img.filter(ImageFilter.SHARPEN)
    return img.point(lambda v: 0 if v < 170 else 255, "1")


def pdf_has_text(path, min_chars=40):
    try:
        import fitz
        doc = fitz.open(path)
        n = sum(len(page.get_text().strip()) for page in doc)
        doc.close()
        return n >= min_chars
    except Exception:
        return False


def pdf_to_images(path, dpi=300, max_pages=12):
    try:
        import fitz
    except ImportError:
        raise OcrError("Не установлен PyMuPDF:  pip install pymupdf")
    from PIL import Image
    out = []
    doc = fitz.open(path)
    zoom = dpi / 72.0
    for i, page in enumerate(doc):
        if i >= max_pages:
            break
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        out.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    doc.close()
    return out


def ocr_images(images, lang="rus+eng", progress=None):
    ok, info = available()
    if not ok:
        raise OcrError(info)
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = info
    parts = []
    for i, img in enumerate(images, 1):
        if progress:
            progress(f"OCR страницы {i}/{len(images)}…")
        try:
            parts.append(pytesseract.image_to_string(_prep(img), lang=lang, config="--psm 6"))
        except Exception:
            parts.append(pytesseract.image_to_string(img, lang="rus+eng"))
    return "\n".join(parts)


def ocr_file(path, lang="rus+eng", progress=None):
    """PDF без текстового слоя или картинка → текст."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        if pdf_has_text(path):
            return ""                      # текст уже есть, OCR не нужен
        return ocr_images(pdf_to_images(path), lang, progress)
    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"):
        from PIL import Image
        return ocr_images([Image.open(path)], lang, progress)
    raise OcrError(f"Формат {ext} не поддерживается OCR")