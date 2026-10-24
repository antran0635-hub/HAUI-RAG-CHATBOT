import json
import os


# ==========================================
# CẤU HÌNH
# ==========================================

input_folder = "data/clean/metadata"
output_folder = "data/processed"

os.makedirs(output_folder, exist_ok=True)


# ==========================================
# TẠO DOCUMENT TỪ MỘT DÒNG BẢNG
# ==========================================

def row_to_document(headers, row, metadata):

    values = []

    row = list(row)

    # Nếu thiếu cột thì bổ sung
    while len(row) < len(headers):
        row.append("")

    # Nếu thừa cột thì cắt
    if len(row) > len(headers):
        row = row[:len(headers)]

    for header, value in zip(headers, row):

        if value is None or str(value).strip() == "":
            value = "Không có thông tin"

        values.append(
            f"{header}: {value}"
        )

    content = (
        f"Năm tuyển sinh: {metadata['year']}.\n"
        + "\n".join(values)
    )

    document = {
        "content": content,
        "metadata": {
            "source": metadata["source"],
            "page": metadata["page"],
            "year": metadata["year"],
            "category": metadata["category"],
            "table_number": metadata["table_number"]
        }
    }

    return document


# ==========================================
# XỬ LÝ TOÀN BỘ FILE JSON
# ==========================================

all_documents = []


for filename in os.listdir(input_folder):

    if not filename.endswith(".json"):
        continue

    input_path = os.path.join(
        input_folder,
        filename
    )

    print(f"\nĐang xử lý: {filename}")

    with open(
        input_path,
        "r",
        encoding="utf-8"
    ) as f:

        tables = json.load(f)

    file_documents = 0

    for table in tables:

        data = table.get("data", [])

        if len(data) < 2:
            continue

        # Dòng đầu tiên là tên các cột
        headers = data[0]

        # Các dòng còn lại là dữ liệu
        rows = data[1:]

        for row in rows:

            document = row_to_document(
                headers,
                row,
                table
            )

            all_documents.append(document)
            file_documents += 1

    print(
        f"Đã tạo {file_documents} documents"
    )


# ==========================================
# LƯU DỮ LIỆU
# ==========================================

output_path = os.path.join(
    output_folder,
    "haui_rag_documents.json"
)

with open(
    output_path,
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        all_documents,
        f,
        ensure_ascii=False,
        indent=2
    )


print("\n========================================")
print("ĐÃ CHUẨN BỊ DỮ LIỆU CHO RAG")
print("========================================")

print(
    f"Tổng số documents: {len(all_documents)}"
)

print(
    f"File đầu ra: {output_path}"
)