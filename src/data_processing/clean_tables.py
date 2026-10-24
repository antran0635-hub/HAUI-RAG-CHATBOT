import pdfplumber
import os
import json
import re

input_folder = "data/raw"
output_folder = "data/clean/tables"

os.makedirs(output_folder, exist_ok=True)


def clean_text(text):
    """Làm sạch một ô trong bảng."""

    if text is None:
        return ""

    # Chuyển về chuỗi
    text = str(text)

    # Thay xuống dòng bằng khoảng trắng
    text = text.replace("\n", " ")

    # Xóa nhiều khoảng trắng liên tiếp
    text = re.sub(r"\s+", " ", text)

    # Xóa khoảng trắng đầu/cuối
    text = text.strip()

    return text


def clean_table(table):
    """Chuẩn hóa toàn bộ bảng."""

    cleaned_table = []

    for row in table:

        cleaned_row = []

        for cell in row:
            cleaned_row.append(clean_text(cell))

        cleaned_table.append(cleaned_row)

    return cleaned_table


for filename in os.listdir(input_folder):

    if not filename.lower().endswith(".pdf"):
        continue

    pdf_path = os.path.join(input_folder, filename)

    print("\n========================================")
    print(f"Đang xử lý: {filename}")
    print("========================================")

    all_tables = []

    with pdfplumber.open(pdf_path) as pdf:

        for page_number, page in enumerate(pdf.pages, start=1):

            tables = page.extract_tables()

            for table_number, table in enumerate(tables, start=1):

                cleaned = clean_table(table)

                # Bỏ bảng rỗng
                if not cleaned:
                    continue

                table_data = {
                    "source": filename,
                    "page": page_number,
                    "table_number": table_number,
                    "data": cleaned
                }

                all_tables.append(table_data)

                print(
                    f"Trang {page_number} - "
                    f"Bảng {table_number}: "
                    f"{len(cleaned)} dòng"
                )

    # Tạo tên file JSON
    output_name = os.path.splitext(filename)[0] + "_tables.json"

    output_path = os.path.join(
        output_folder,
        output_name
    )

    # Lưu dữ liệu
    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            all_tables,
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"\nĐã lưu: {output_path}")


print("\n========================================")
print("ĐÃ HOÀN THÀNH CHUẨN HÓA BẢNG")
print("========================================")