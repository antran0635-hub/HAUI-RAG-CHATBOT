from pathlib import Path
import re
import shutil
import unicodedata
import pymupdf
import pymupdf4llm
import pytesseract
from PIL import Image

# 1. CẤU HÌNH

RAW_DIR = Path("data/raw")
MD_DIR = Path("data/clean/markdown")
MANUAL_DIR = Path("data/clean/manual")

OCR_DPI = 300
OCR_MIN_COVER = 0.3
OCR_MAX_CHARS = 200

# Tìm chương trình Tesseract OCR
TESSERACT_PATH = (
    shutil.which("tesseract")
    or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH


# 2. LÀM SẠCH MARKDOWN

def clean_markdown(text: str) -> str:
    """Chuẩn hóa văn bản trước khi lưu Markdown."""

    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u00a0", " ")

    # Xóa khoảng trắng thừa ở cuối dòng
    text = re.sub(r"[ \t]+\n", "\n", text)
    # Giảm các dòng trống liên tiếp
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# 3. KIỂM TRA TRANG SCAN
def needs_ocr(
    page,
    min_cover: float = OCR_MIN_COVER,
    max_chars: int = OCR_MAX_CHARS
) -> bool:
    """
    Kiểm tra trang PDF có cần OCR không.

    Điều kiện:
    - Có ít văn bản trích xuất được.
    - Diện tích ảnh chiếm ít nhất min_cover diện tích trang.
    """
    page_text = page.get_text("text").strip()

    # Trang đã có đủ văn bản thì không cần OCR
    if len(page_text) >= max_chars:
        return False

    page_area = page.rect.width * page.rect.height

    if page_area <= 0:
        return False
    image_area = 0
    for img in page.get_images(full=True):
        image_rects = page.get_image_rects(img[0])
        for rect in image_rects:
            image_area += rect.width * rect.height
    # Không để tỷ lệ vượt quá 100%
    image_cover = min(image_area / page_area, 1.0)
    return image_cover >= min_cover

# 4. KIỂM TRA TESSERACT
def check_tesseract() -> None:
    """Kiểm tra Tesseract có tồn tại trước khi OCR."""
    if not Path(TESSERACT_PATH).is_file():
        raise FileNotFoundError(
            "Không tìm thấy Tesseract OCR.\n"
            "Hãy cài Tesseract hoặc kiểm tra lại đường dẫn:\n"
            f"{TESSERACT_PATH}"
        )

# 5. OCR TRANG PDF

def ocr_page(page) -> str:
    """Chuyển nội dung trang PDF scan thành văn bản."""
    check_tesseract()
    pix = page.get_pixmap(
        dpi=OCR_DPI,
        colorspace=pymupdf.csRGB,
        alpha=False
    )
    img = Image.frombytes(
        "RGB",
        (pix.width, pix.height),
        pix.samples
    )
    try:
        text = pytesseract.image_to_string(
            img,
            lang="vie",
            config="--psm 6"
        )
    except pytesseract.TesseractError as error:
        raise RuntimeError(
            "OCR thất bại. Hãy kiểm tra Tesseract và dữ liệu ngôn ngữ vie."
        ) from error
    return text

# 6. CHUYỂN MỘT FILE PDF
def convert(pdf_path: Path) -> None:
    """Chuyển một file PDF thành file Markdown."""
    MD_DIR.mkdir(parents=True, exist_ok=True)
    out_path = MD_DIR / f"{pdf_path.stem}.md"
    manual_path = MANUAL_DIR / f"{pdf_path.stem}.md"

    # Ưu tiên bản Markdown được xử lý thủ công
    if manual_path.is_file():
        shutil.copyfile(manual_path, out_path)
        print(
            f"[MANUAL] {pdf_path.name} -> {out_path}"
        )
        return
    parts = []
    ocr_pages = []

    # Tự động đóng PDF sau khi xử lý
    with pymupdf.open(pdf_path) as doc:
        if len(doc) == 0:
            raise ValueError("File PDF không có trang.")
        # Chuyển PDF sang Markdown theo từng trang
        chunks = pymupdf4llm.to_markdown(
            doc,
            page_chunks=True
        )
        if len(chunks) != len(doc):
            raise ValueError(
                "Số trang Markdown không khớp số trang PDF."
            )
        for page_no, chunk in enumerate(chunks, start=1):
            page = doc[page_no - 1]
            # Kiểm tra có cần OCR không
            if needs_ocr(page):
                text = ocr_page(page)
                tag = f"trang {page_no} (OCR)"
                ocr_pages.append(page_no)
            else:
                text = chunk.get("text", "")
                tag = f"trang {page_no}"
            # Làm sạch văn bản
            text = clean_markdown(text)
            # Giữ nguyên marker để build_documents.py đọc
            parts.append(
                f"<!-- {tag} -->\n\n{text}"
            )
    # Ghép toàn bộ các trang
    markdown_content = "\n\n".join(parts)
    # Ghi file tạm trước để tránh file đầu ra bị ghi dở
    temp_path = out_path.with_suffix(".md.tmp")
    temp_path.write_text(
        markdown_content,
        encoding="utf-8"
    )
    # Thay thế file Markdown chính
    temp_path.replace(out_path)

    # Thông báo kết quả
    print(
        f"[OK] {pdf_path.name}: "
        f"{len(parts)} trang -> {out_path}"
    )

    if ocr_pages:
        print(
            f"[OCR] Các trang cần kiểm tra lại: {ocr_pages}"
        )

# 7. CHẠY TOÀN BỘ PDF
def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    MD_DIR.mkdir(parents=True, exist_ok=True)
    pdf_files = sorted(RAW_DIR.glob("*.pdf"))
    if not pdf_files:
        print(f"Không tìm thấy file PDF trong: {RAW_DIR}")
        return
    print(f"Tìm thấy {len(pdf_files)} file PDF.")
    print("-" * 60)

    success = 0
    failed = 0

    for pdf in pdf_files:
        try:
            convert(pdf)
            success += 1
        except Exception as error:
            failed += 1
            print(f"[ERROR] Không xử lý được: {pdf.name}")
            print(f"        Lý do: {error}")
        print("-" * 60)
    print("KẾT QUẢ XỬ LÝ")
    print(f"Tổng số PDF: {len(pdf_files)}")
    print(f"Thành công: {success}")
    print(f"Thất bại: {failed}")

if __name__ == "__main__":
    main()
