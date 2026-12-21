"""So số thập phân (điểm, học phí, chỉ tiêu...) giữa PDF gốc và Markdown theo từng trang.

Nếu một trang trong Markdown có ít số thập phân hơn hẳn trang PDF tương ứng thì nhiều khả năng
một cột của bảng đã bị mất khi trích xuất. Trang bị gắn cờ chỉ là nghi ngờ: hãy mở PDF đối chiếu.
"""
import re
from pathlib import Path

import pymupdf

RAW_DIR = Path("data/raw")
MD_DIR = Path("data/clean/markdown")
DECIMAL = re.compile(r"\d+[.,]\d{1,2}\b")
MIN_NUMBERS = 10   # trang PDF có ít số thập phân hơn mức này thì bỏ qua
KEEP_RATIO = 0.9   # Markdown phải giữ lại ít nhất 90% số thập phân của PDF


def md_pages(md_path: Path) -> dict:
    text = md_path.read_text(encoding="utf-8")
    parts = re.split(r"<!--\s*trang\s+(\d+)\s*(?:\(OCR\))?\s*-->", text)
    return {int(n): body for n, body in zip(parts[1::2], parts[2::2])}


def main() -> None:
    for pdf in sorted(RAW_DIR.glob("*.pdf")):
        md = MD_DIR / f"{pdf.stem}.md"
        if not md.exists():
            print(f"{pdf.name}: chưa có file Markdown")
            continue
        pages = md_pages(md)
        flagged = []
        with pymupdf.open(pdf) as doc:
            for i, page in enumerate(doc, start=1):
                src = len(DECIMAL.findall(page.get_text()))
                out = len(DECIMAL.findall(pages.get(i, "")))
                if src >= MIN_NUMBERS and out < src * KEEP_RATIO:
                    flagged.append((i, src, out))
        if flagged:
            print(f"{pdf.name}: CÓ {len(flagged)} trang nghi ngờ mất số")
            for i, src, out in flagged:
                print(f"  trang {i}: PDF có {src} số thập phân, Markdown chỉ có {out}")
        else:
            print(f"{pdf.name}: OK")


if __name__ == "__main__":
    main()
