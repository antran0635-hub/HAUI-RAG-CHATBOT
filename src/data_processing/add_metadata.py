import os
import re
import json

input_folder = "data/clean/tables"
output_folder = "data/clean/metadata"

os.makedirs(output_folder, exist_ok=True)


def get_year(filename):
    """
    Lấy năm từ tên file.
    Ví dụ:
    đề án tuyển sinh đại học năm 2025.pdf
    -> 2025
    """

    match = re.search(r"(20\d{2})", filename)

    if match:
        return match.group(1)

    return "unknown"


def get_category(filename):
    """
    Xác định nhóm dữ liệu dựa trên tên file.
    """

    name = filename.lower()

    if "điểm" in name or "kết quả xét tuyển" in name:
        return "diem_chuan"

    if "học phí" in name:
        return "hoc_phi"

    if "quy chế" in name:
        return "quy_che"

    if "đề án tuyển sinh" in name:
        return "de_an_tuyen_sinh"

    return "khac"


for filename in os.listdir(input_folder):

    if not filename.endswith(".json"):
        continue

    input_path = os.path.join(
        input_folder,
        filename
    )

    with open(
        input_path,
        "r",
        encoding="utf-8"
    ) as f:

        tables = json.load(f)

    output_data = []

    for table in tables:

        source = table["source"]
        page = table["page"]

        item = {
            "source": source,
            "page": page,
            "year": get_year(source),
            "category": get_category(source),
            "table_number": table["table_number"],
            "data": table["data"]
        }

        output_data.append(item)

    output_path = os.path.join(
        output_folder,
        filename
    )

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            output_data,
            f,
            ensure_ascii=False,
            indent=2
        )

    print(f"Đã thêm metadata: {output_path}")


print("\n========================================")
print("ĐÃ HOÀN THÀNH METADATA")
print("========================================")