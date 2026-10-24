import json
import os


# ==============================
# CẤU HÌNH
# ==============================

input_folder = "data/clean/tables"
output_folder = "data/clean/markdown"

os.makedirs(output_folder, exist_ok=True)


# ==============================
# CHUYỂN 1 BẢNG → MARKDOWN
# ==============================

def table_to_markdown(table_info):

    source = table_info["source"]
    page = table_info["page"]
    table_number = table_info["table_number"]
    data = table_info["data"]

    if not data:
        return ""

    # Dòng đầu tiên là tiêu đề
    headers = data[0]

    # Nếu có ô trống ở tiêu đề
    headers = [
        header if header else f"Cột {i + 1}"
        for i, header in enumerate(headers)
    ]

    result = []

    result.append(
        f"## Bảng {table_number} - Trang {page}"
    )

    result.append("")

    result.append(
        f"**Nguồn:** {source}"
    )

    result.append(
        f"**Trang:** {page}"
    )

    result.append("")

    # Tạo bảng Markdown

    result.append(
        "| " + " | ".join(headers) + " |"
    )

    result.append(
        "| " + " | ".join(["---"] * len(headers)) + " |"
    )

    # Các dòng dữ liệu
    for row in data[1:]:

        # Đảm bảo số lượng ô bằng số lượng cột
        row = list(row)

        while len(row) < len(headers):
            row.append("")

        if len(row) > len(headers):
            row = row[:len(headers)]

        result.append(
            "| " + " | ".join(row) + " |"
        )

    return "\n".join(result)


# ==============================
# XỬ LÝ TOÀN BỘ JSON
# ==============================

for filename in os.listdir(input_folder):

    if not filename.endswith(".json"):
        continue

    json_path = os.path.join(
        input_folder,
        filename
    )

    print(f"\nĐang xử lý: {filename}")

    with open(
        json_path,
        "r",
        encoding="utf-8"
    ) as f:

        tables = json.load(f)

    markdown_parts = []

    for table_info in tables:

        markdown = table_to_markdown(
            table_info
        )

        if markdown:
            markdown_parts.append(markdown)

    # Ghép các bảng
    final_markdown = "\n\n---\n\n".join(
        markdown_parts
    )

    # Tên file Markdown
    output_name = (
        os.path.splitext(filename)[0]
        + ".md"
    )

    output_path = os.path.join(
        output_folder,
        output_name
    )

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as f:

        f.write(final_markdown)

    print(f"Đã tạo: {output_path}")


print("\n========================================")
print("ĐÃ CHUYỂN JSON → MARKDOWN")
print("========================================")