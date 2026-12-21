"""Nhiệm vụ 2: Markdown sạch -> data/processed/haui_documents.json (mỗi trang một bản ghi).

Có bước LỌC NHIỄU và ghi báo cáo định lượng vào data/processed/noise_report.json:
  - page_number_line : số trang đứng riêng một dòng ở đầu trang (quy chế bộ GD&ĐT)
  - web_print_header : dòng "dd/mm/yyyy hh:mm:ss <số>" do in từ website (giữ ngày làm metadata published_at)
  - emphasis_markup  : ký hiệu in đậm/nghiêng do bộ chuyển PDF để lại (**, ***, _**, **_, _chữ_)
  - empty_table_row  : hàng bảng rỗng hoàn toàn (|||||)
  - html_br          : thẻ <br> trong ô bảng (đổi thành dấu cách)
  - nbsp             : ký tự khoảng trắng không ngắt (\\u00a0)
"""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

RAW_DIR = Path("data/raw")
MD_DIR = Path("data/clean/markdown")
OUT_PATH = Path("data/processed/haui_documents.json")
NOISE_REPORT = Path("data/processed/noise_report.json")
MIN_CHARS = 30  # trang ít chữ hơn mức này bị bỏ (trang trống)

MARKER = re.compile(r"<!--\s*trang\s+(\d+)\s*(\(OCR\))?\s*-->")
WEB_HEADER = re.compile(r"(\d{2})/(\d{2})/(\d{4}) (\d{2}:\d{2}:\d{2}) \d+")
PAGE_NUMBER = re.compile(r"\d{1,3}")
EMPTY_ROW = re.compile(r"\s*\|(\s*\|)+\s*")
PROTECTED = re.compile(r"\(\*{1,2}\)")          # giữ nguyên chú thích (*) và (**)
EMPHASIS = re.compile(r"_?\*{2,3}_?")
ITALIC = re.compile(r"(?<!\w)_([^_\s][^_\n]*?)_(?!\w)")
CATEGORIES = ["page_number_line", "web_print_header", "emphasis_markup",
              "empty_table_row", "html_br", "nbsp"]


def slugify(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def detect_doc_type(name: str) -> str:
    n = unicodedata.normalize("NFC", name).lower()
    if "kết quả xét tuyển" in n:
        return "ket_qua_xet_tuyen"
    if "quy chế" in n:
        return "quy_che_tuyen_sinh"
    if "đề án" in n:
        return "de_an_tuyen_sinh"
    return "khac"


def detect_year(name: str):
    m = re.search(r"20\d{2}", name)
    return int(m.group()) if m else None


def clean_page(text: str, stats: Counter, examples: dict):
    """Trả về (văn bản đã lọc nhiễu, published_at hoặc None)."""

    def note(category, sample=None, n=1):
        stats[category] += n
        if sample and len(examples[category]) < 3:
            examples[category].append(sample.strip()[:100])

    text = unicodedata.normalize("NFC", text)

    n_br = len(re.findall(r"<br\s*/?>", text))
    if n_br:
        note("html_br", n=n_br)
        text = re.sub(r"<br\s*/?>", " ", text)
    if "\u00a0" in text:
        note("nbsp", n=text.count("\u00a0"))
        text = text.replace("\u00a0", " ")

    lines = text.split("\n")
    first = next((i for i, l in enumerate(lines) if l.strip()), None)
    if first is not None and PAGE_NUMBER.fullmatch(lines[first].strip()):
        note("page_number_line", lines[first])
        del lines[first]

    published_at, kept = None, []
    for line in lines:
        m = WEB_HEADER.fullmatch(line.strip())
        if m:
            d, mo, y, t = m.groups()
            published_at = f"{y}-{mo}-{d}T{t}"
            note("web_print_header", line)
            continue
        if EMPTY_ROW.fullmatch(line):
            note("empty_table_row", line)
            continue
        kept.append(line)
    text = "\n".join(kept)

    held = {}

    def hold(m):
        key = f"\x00{len(held)}\x00"
        held[key] = m.group()
        return key

    text = PROTECTED.sub(hold, text)
    first_hit = EMPHASIS.search(text) or ITALIC.search(text)
    sample = text[max(0, first_hit.start() - 20): first_hit.end() + 40] if first_hit else None
    text, n_bold = EMPHASIS.subn("", text)
    text, n_italic = ITALIC.subn(r"\1", text)
    if n_bold + n_italic:
        note("emphasis_markup", sample, n_bold + n_italic)
        text = re.sub(r"(?m)^ +(?=\S)", "", text)  # bỏ khoảng trắng đầu dòng do ký hiệu để lại
    for key, value in held.items():
        text = text.replace(key, value)

    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), published_at


def split_pages(md_text: str):
    matches = list(MARKER.finditer(md_text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_text)
        yield int(m.group(1)), bool(m.group(2)), md_text[m.end():end]


def main() -> None:
    records, skipped = [], []
    report = {}

    for md_path in sorted(MD_DIR.glob("*.md")):
        stem = md_path.stem
        pdf_name = f"{stem}.pdf"
        doc_type, year = detect_doc_type(stem), detect_year(stem)
        pages = list(split_pages(md_path.read_text(encoding="utf-8")))

        pdf_path = RAW_DIR / pdf_name
        if pdf_path.exists():
            with pymupdf.open(pdf_path) as doc:
                if len(doc) != len(pages):
                    print(f"[CANH BAO] {pdf_name}: PDF {len(doc)} trang, Markdown {len(pages)} trang")

        stats, examples = Counter(), defaultdict(list)
        chars_before = chars_after = 0
        published_at = None
        for page_no, is_ocr, body in pages:
            text, pub = clean_page(body, stats, examples)
            published_at = published_at or pub
            chars_before += len(body)
            chars_after += len(text)
            if len(text) < MIN_CHARS:
                skipped.append((pdf_name, page_no))
                continue
            records.append({
                "id": f"{slugify(stem)}_p{page_no}",
                "source": pdf_name,
                "title": stem,
                "doc_type": doc_type,
                "year": year,
                "page": page_no,
                "ocr": is_ocr,
                "has_table": any(l.lstrip().startswith("|") for l in text.splitlines()),
                "published_at": None,  # điền ở bên dưới khi đã biết ngày đăng của cả tài liệu
                "text": text,
            })
        for r in records:
            if r["source"] == pdf_name:
                r["published_at"] = published_at
        report[pdf_name] = {
            "pages": len(pages),
            "chars_before": chars_before,
            "chars_after": chars_after,
            "removed": {c: stats.get(c, 0) for c in CATEGORIES},
            "examples": {c: examples[c] for c in CATEGORIES if examples[c]},
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    total = {c: sum(r["removed"][c] for r in report.values()) for c in CATEGORIES}
    NOISE_REPORT.write_text(
        json.dumps({"total_removed": total, "files": report}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Đã ghi {len(records)} bản ghi -> {OUT_PATH}")
    for source, n in Counter(r["source"] for r in records).items():
        print(f"  {source}: {n} trang")
    if skipped:
        print("Trang bị bỏ vì rỗng:", skipped)
    print(f"\nLọc nhiễu (chi tiết: {NOISE_REPORT}):")
    for name, info in report.items():
        parts = ", ".join(f"{c}={n}" for c, n in info["removed"].items() if n)
        diff = info["chars_before"] - info["chars_after"]
        print(f"  {name}: bỏ {diff} ký tự ({parts or 'không có nhiễu'})")
    print("  Tổng:", ", ".join(f"{c}={n}" for c, n in total.items()))


if __name__ == "__main__":
    main()
