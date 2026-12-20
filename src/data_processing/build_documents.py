
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf


# =========================
# 1. CẤU HÌNH
# =========================

RAW_DIR = Path("data/raw")
MD_DIR = Path("data/clean/markdown")
OUT_PATH = Path("data/processed/haui_documents.json")

MIN_CHARS = 30

# Nhận diện marker:
# <!-- trang 1 -->
# <!-- trang 2 (OCR) -->
MARKER = re.compile(
    r"<!--\s*trang\s+(\d+)\s*(\(OCR\))?\s*-->",
    re.IGNORECASE
)

# Nhận diện dòng phân cách trong bảng Markdown
TABLE_SEPARATOR = re.compile(
    r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$"
)


# =========================
# 2. CHUẨN HÓA TÊN
# =========================

def slugify(text: str) -> str:
    """Chuyển tên tài liệu thành chuỗi không dấu."""

    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    return re.sub(
        r"[^a-z0-9]+",
        "-",
        text.lower()
    ).strip("-")


# =========================
# 3. NHẬN DIỆN LOẠI TÀI LIỆU
# =========================

def detect_doc_type(name: str) -> str:
    """Xác định loại tài liệu dựa trên tên file."""

    name = unicodedata.normalize("NFC", name).lower()

    if "kết quả xét tuyển" in name:
        return "ket_qua_xet_tuyen"

    if "quy chế" in name:
        return "quy_che_tuyen_sinh"

    if "đề án" in name:
        return "de_an_tuyen_sinh"

    return "khac"


# =========================
# 4. NHẬN DIỆN NĂM
# =========================

def detect_year(name: str):
    """Tìm năm tuyển sinh trong tên tài liệu."""

    match = re.search(r"20\d{2}", name)

    return int(match.group()) if match else None


# =========================
# 5. LÀM SẠCH NỘI DUNG
# =========================

def clean_page(text: str) -> str:
    """Chuẩn hóa văn bản của một trang Markdown."""

    text = unicodedata.normalize("NFC", text)

    # Chuyển thẻ xuống dòng trong bảng thành khoảng trắng
    text = re.sub(
        r"<br\s*/?>",
        " ",
        text,
        flags=re.IGNORECASE
    )

    text = text.replace("\u00a0", " ")

    # Xóa khoảng trắng thừa cuối dòng
    text = re.sub(r"[ \t]+\n", "\n", text)

    # Giảm dòng trống liên tiếp
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# =========================
# 6. TÁCH NỘI DUNG THEO TRANG
# =========================

def split_pages(md_text: str):
    """
    Tách Markdown thành từng trang.

    Trả về:
    (số trang, trạng thái OCR, nội dung)
    """

    matches = list(MARKER.finditer(md_text))

    for index, match in enumerate(matches):

        start = match.end()

        if index + 1 < len(matches):
            end = matches[index + 1].start()
        else:
            end = len(md_text)

        page_no = int(match.group(1))
        is_ocr = bool(match.group(2))

        body = md_text[start:end]

        yield page_no, is_ocr, body


# =========================
# 7. KIỂM TRA BẢNG MARKDOWN
# =========================

def has_markdown_table(text: str) -> bool:
    """
    Kiểm tra nội dung có bảng Markdown hay không.

    Yêu cầu có:
    - Ít nhất một dòng chứa dấu |
    - Có dòng phân cách cột của bảng
    """

    lines = text.splitlines()

    for index, line in enumerate(lines):

        if "|" not in line:
            continue

        if index + 1 >= len(lines):
            continue

        next_line = lines[index + 1]

        if (
            "|" in next_line
            and TABLE_SEPARATOR.match(next_line)
        ):
            return True

    return False


# =========================
# 8. KIỂM TRA MARKER TRANG
# =========================

def validate_pages(pages, md_name: str) -> bool:
    """Kiểm tra số trang có hợp lệ và không bị trùng."""

    if not pages:
        print(
            f"[CANH BAO] {md_name}: "
            "Không tìm thấy marker trang."
        )
        return False

    page_numbers = [page[0] for page in pages]

    if any(page_no <= 0 for page_no in page_numbers):
        print(
            f"[CANH BAO] {md_name}: "
            "Có số trang không hợp lệ."
        )
        return False

    if len(page_numbers) != len(set(page_numbers)):
        print(
            f"[CANH BAO] {md_name}: "
            "Có số trang bị trùng."
        )
        return False

    return True


# =========================
# 9. XỬ LÝ MỘT FILE MARKDOWN
# =========================

def process_markdown(md_path: Path):
    """Chuyển một file Markdown thành các bản ghi tài liệu."""

    stem = md_path.stem
    pdf_name = f"{stem}.pdf"

    doc_type = detect_doc_type(stem)
    year = detect_year(stem)

    md_text = md_path.read_text(encoding="utf-8")

    pages = list(split_pages(md_text))

    if not validate_pages(pages, md_path.name):
        return []

    # Kiểm tra số trang với PDF gốc nếu có
    pdf_path = RAW_DIR / pdf_name

    if pdf_path.is_file():

        try:
            with pymupdf.open(pdf_path) as pdf:
                pdf_page_count = len(pdf)

            if pdf_page_count != len(pages):
                print(
                    f"[CANH BAO] {pdf_name}: "
                    f"PDF có {pdf_page_count} trang, "
                    f"Markdown có {len(pages)} trang."
                )

            # Kiểm tra số trang vượt quá PDF gốc
            invalid_pages = [
                page_no
                for page_no, _, _ in pages
                if page_no > pdf_page_count
            ]

            if invalid_pages:
                print(
                    f"[CANH BAO] {pdf_name}: "
                    f"Trang không tồn tại trong PDF: {invalid_pages}"
                )

        except Exception as error:
            print(
                f"[CANH BAO] Không kiểm tra được PDF "
                f"{pdf_name}: {error}"
            )

    else:
        print(
            f"[CANH BAO] Không tìm thấy PDF gốc: {pdf_name}"
        )

    if year is None:
        print(
            f"[CANH BAO] {pdf_name}: "
            "Không xác định được năm từ tên file."
        )

    if doc_type == "khac":
        print(
            f"[CANH BAO] {pdf_name}: "
            "Chưa xác định được loại tài liệu."
        )

    records = []

    for page_no, is_ocr, body in pages:

        text = clean_page(body)

        # Bỏ qua trang quá ít nội dung
        if len(text) < MIN_CHARS:
            print(
                f"[BO QUA] {pdf_name}, "
                f"trang {page_no}: nội dung quá ngắn."
            )
            continue

        # Tạo ID từ tên tài liệu và số trang
        record_id = f"{slugify(pdf_name)}_p{page_no}"

        record = {
            "id": record_id,
            "source": pdf_name,
            "title": stem,
            "doc_type": doc_type,
            "year": year,
            "page": page_no,
            "ocr": is_ocr,
            "has_table": has_markdown_table(text),
            "text": text
        }

        records.append(record)

    return records

# =========================
# 10. CHẠY TOÀN BỘ MARKDOWN
# =========================

def main() -> None:

    MD_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    md_files = sorted(MD_DIR.glob("*.md"))

    if not md_files:
        print(
            f"Không tìm thấy file Markdown trong: {MD_DIR}"
        )
        return

    print(f"Tìm thấy {len(md_files)} file Markdown.")
    print("=" * 60)

    all_records = []
    failed_files = []

    # Xử lý từng tài liệu
    for md_path in md_files:

        try:
            records = process_markdown(md_path)

            all_records.extend(records)

            print(
                f"[OK] {md_path.name}: "
                f"{len(records)} bản ghi."
            )

        except Exception as error:

            failed_files.append(md_path.name)

            print(
                f"[ERROR] {md_path.name}: {error}"
            )

        print("-" * 60)

    # Kiểm tra ID trùng
    ids = [record["id"] for record in all_records]

    duplicate_ids = [
        record_id
        for record_id, count in Counter(ids).items()
        if count > 1
    ]

    if duplicate_ids:
        raise ValueError(
            "Phát hiện ID bị trùng. "
            f"Cần kiểm tra: {duplicate_ids}"
        )

    # Ghi JSON ra file tạm trước
    temp_path = OUT_PATH.with_suffix(".json.tmp")
    temp_path.write_text(
        json.dumps(
            all_records,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # Thay thế file JSON cũ khi ghi thành công
    temp_path.replace(OUT_PATH)

    # 11. THỐNG KÊ KẾT QUẢ

    print("\nKẾT QUẢ XỬ LÝ")
    print("=" * 60)

    print(f"Tổng số file Markdown: {len(md_files)}")
    print(f"Tổng số bản ghi: {len(all_records)}")
    print(f"Số file lỗi: {len(failed_files)}")

    print("\nTHỐNG KÊ THEO TÀI LIỆU:")

    for source, count in Counter(
        record["source"] for record in all_records
    ).items():

        print(f"  {source}: {count} trang")

    print("\nTHỐNG KÊ THEO LOẠI TÀI LIỆU:")

    for doc_type, count in Counter(
        record["doc_type"] for record in all_records
    ).items():

        print(f"  {doc_type}: {count} bản ghi")

    print("\nTHỐNG KÊ OCR:")

    ocr_count = sum(
        1 for record in all_records
        if record["ocr"]
    )

    print(f"  Số trang OCR: {ocr_count}")
    print(f"  Số trang trích xuất thường: {len(all_records) - ocr_count}")

    print(f"\nĐã lưu dữ liệu tại: {OUT_PATH}")

    if failed_files:
        print("\nCÁC FILE BỊ LỖI:")

        for filename in failed_files:
            print(f"  - {filename}")

if __name__ == "__main__":
    main()
