import os
import json
import re
import pymupdf


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
OUTPUT_DIR = os.path.join(BASE_DIR, "data", "processed")

os.makedirs(OUTPUT_DIR, exist_ok=True)


FILES = [
    {
        "filename": "Kết quả xét tuyển Đại học chính quy năm 2024.pdf",
        "year": "2024",
        "category": "ket_qua_xet_tuyen"
    },
    {
        "filename": "Kết quả xét tuyển đại học chính quy năm 2026.pdf",
        "year": "2026",
        "category": "ket_qua_xet_tuyen"
    }
]


def clean_text(text):
    """Làm sạch văn bản PDF."""

    # Thay nhiều khoảng trắng bằng 1 khoảng trắng
    text = re.sub(r"[ \t]+", " ", text)

    # Xóa quá nhiều dòng trống
    text = re.sub(r"\n\s*\n+", "\n\n", text)

    return text.strip()


all_documents = []


for file_info in FILES:

    pdf_path = os.path.join(
        RAW_DIR,
        file_info["filename"]
    )

    print("=" * 50)
    print(f"Đang xử lý: {file_info['filename']}")

    if not os.path.exists(pdf_path):
        print("KHÔNG TÌM THẤY FILE!")
        continue

    doc = pymupdf.open(pdf_path)

    count = 0

    for page_number, page in enumerate(doc, start=1):

        text = page.get_text("text")

        text = clean_text(text)

        # Bỏ những trang gần như không có nội dung
        if len(text) < 50:
            continue

        document = {
            "text": text,
            "metadata": {
                "source": file_info["filename"],
                "page": page_number,
                "year": file_info["year"],
                "category": file_info["category"]
            }
        }

        all_documents.append(document)
        count += 1

    doc.close()

    print(f"Đã tạo {count} documents")


output_file = os.path.join(
    OUTPUT_DIR,
    "haui_result_2024_2026_documents.json"
)


with open(
    output_file,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        all_documents,
        f,
        ensure_ascii=False,
        indent=2
    )


print("=" * 50)
print("HOÀN THÀNH")
print(f"Tổng documents: {len(all_documents)}")
print(f"File: {output_file}")