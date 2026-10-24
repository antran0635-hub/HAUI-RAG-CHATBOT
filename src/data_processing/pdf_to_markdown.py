from pathlib import Path
import re
import shutil
import unicodedata

import pymupdf
import pymupdf4llm
import pytesseract
from PIL import Image

pytesseract.pytesseract.tesseract_cmd = (
    shutil.which("tesseract")
    or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

RAW_DIR = Path("data/raw")
MD_DIR = Path("data/clean/markdown")
MANUAL_DIR = Path("data/clean/manual")  # bản chép tay, ưu tiên hơn OCR
OCR_DPI = 300


def clean_markdown(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def needs_ocr(page, min_cover=0.3, max_chars=200) -> bool:
    """Trang có ảnh lớn và rất ít chữ thật -> coi là scan."""
    if len(page.get_text().strip()) >= max_chars:
        return False
    page_area = page.rect.width * page.rect.height
    covered = sum(
        r.width * r.height
        for img in page.get_images(full=True)
        for r in page.get_image_rects(img[0])
    )
    return covered / page_area >= min_cover


def ocr_page(page) -> str:
    pix = page.get_pixmap(dpi=OCR_DPI)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return pytesseract.image_to_string(img, lang="vie", config="--psm 6")


def convert(pdf_path: Path) -> None:
    manual = MANUAL_DIR / f"{pdf_path.stem}.md"
    if manual.exists():
        shutil.copyfile(manual, MD_DIR / manual.name)
        print(f"{pdf_path.name}: dùng bản chép tay -> {MD_DIR / manual.name}")
        return

    doc = pymupdf.open(pdf_path)
    chunks = pymupdf4llm.to_markdown(doc, page_chunks=True)
    parts, ocr_pages = [], []

    for page_no, chunk in enumerate(chunks, start=1):
        page = doc[page_no - 1]
        if needs_ocr(page):
            text, tag = ocr_page(page), f"trang {page_no} (OCR)"
            ocr_pages.append(page_no)
        else:
            text, tag = chunk["text"], f"trang {page_no}"
        parts.append(f"<!-- {tag} -->\n\n{clean_markdown(text)}")

    out_path = MD_DIR / f"{pdf_path.stem}.md"
    out_path.write_text("\n\n".join(parts), encoding="utf-8")
    print(f"{pdf_path.name}: {len(chunks)} trang -> {out_path}")
    if ocr_pages:
        print(f"  [OCR] Các trang đã OCR (cần kiểm tra lại bằng tay): {ocr_pages}")


if __name__ == "__main__":
    MD_DIR.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(RAW_DIR.glob("*.pdf")):
        convert(pdf)