"""
Дзюкард — OCR скриншотов + парсеры кешбеков под банки.
"""
import os
import re
from datetime import date

try:
    from PIL import Image, ImageOps
    import pytesseract
    HAS_OCR = True
except ImportError:
    HAS_OCR = False

# Windows: раскомментируй и укажи путь
# pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def recognize_text(image_path):
    if not HAS_OCR:
        raise RuntimeError(
            "OCR не установлен. pip install pytesseract pillow\n"
            "Tesseract: https://github.com/UB-Mannheim/tesseract/wiki"
        )
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Файл не найден: {image_path}")
    img = Image.open(image_path)
    w, h = img.size
    if w < 1200:
        img = img.resize((w * 2, h * 2), Image.LANCZOS)
    img = ImageOps.grayscale(img)
    img = ImageOps.autocontrast(img)
    try:
        return pytesseract.image_to_string(img, lang="rus+eng")
    except Exception as e:
        raise RuntimeError(f"Ошибка Tesseract: {e}\nПроверь язык rus.")


def _norm(text):
    text = text.replace("—", "-").replace("–", "-").replace("−", "-")
    return re.sub(r"[ \t]+", " ", text)


def _extract_rate(line):
    m = re.search(r"(\d{1,2}(?:[.,]\d)?)\s*%", line)
    if m:
        rate = float(m.group(1).replace(",", "."))
        if 0 < rate <= 50:
            return rate
    return None


def _clean_category(s):
    s = re.sub(r"[^А-Яа-яA-Za-z\s\-/]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -/")
    return s.lower()


def _find_limit(text, patterns):
    for p in patterns:
        m = re.search(p, text)
        if m:
            num = m.group(1).replace(" ", "").replace(",", ".")
            try:
                val = float(num)
                if 100 <= val <= 100000:
                    return val
            except ValueError:
                pass
    return None


def _date_from_day(day):
    today = date.today()
    for month_offset in (0, 1):
        month = today.month + month_offset
        year = today.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        try:
            candidate = date(year, month, day)
            if candidate >= today:
                return candidate.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _next_date(day, month):
    today = date.today()
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return None
    if candidate < today:
        try:
            candidate = date(today.year + 1, month, day)
        except ValueError:
            return None
    return candidate.strftime("%Y-%m-%d")


def _find_due(text):
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", text)
    if m:
        d, mo, y = m.group(1), m.group(2), m.group(3)
        if len(y) == 2:
            y = "20" + y
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    m = re.search(r"(\d{1,2})\.(\d{1,2})", text)
    if m:
        try:
            res = _next_date(int(m.group(1)), int(m.group(2)))
            if res:
                return res
        except ValueError:
            pass
    months = {
        "январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5,
        "июн": 6, "июл": 7, "август": 8, "сентябр": 9, "октябр": 10,
        "ноябр": 11, "декабр": 12,
    }
    m = re.search(r"(\d{1,2})\s+([А-Яа-я]+)", text)
    if m:
        day = int(m.group(1))
        word = m.group(2).lower()
        for stem, num in months.items():
            if word.startswith(stem):
                return _next_date(day, num)
    return None


def _universal_cashback(text):
    result = {}
    lines = text.splitlines()
    for i, line in enumerate(lines):
        rate = _extract_rate(line)
        if rate is None:
            continue
        idx = line.find("%")
        cat = _clean_category(line[:idx])
        if len(cat) < 3:
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines) and "%" not in lines[j]:
                    candidate = _clean_category(lines[j])
                    if len(candidate) >= 3:
                        cat = candidate
                        break
        if len(cat) >= 3:
            result[cat] = rate
    return result


def parse_by_bank(bank_name, text):
    text = _norm(text)
    cashback = _universal_cashback(text)
    limit = _find_limit(text, [
        r"[Лл]имит[^\d]{0,20}(\d[\d\s]{2,7})",
        r"макс[^\d]{0,20}(\d[\d\s]{2,7})",
        r"(\d[\d\s]{2,7})\s*бонус",
    ])
    due = _find_due(text)
    b = bank_name.lower().strip()
    if ("т-банк" in b or "тин" in b or "tbank" in b) and not due:
        m = re.search(r"до\s+(\d{1,2})\s*числа", text)
        if m:
            due = _date_from_day(int(m.group(1)))
    return {"cashback": cashback, "limit": limit, "due": due}