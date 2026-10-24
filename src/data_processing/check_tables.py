import json
import os


input_folder = "data/clean/metadata"


print("========================================")
print("KIỂM TRA CÁC FILE BẢNG")
print("========================================")


for filename in os.listdir(input_folder):

    if not filename.endswith(".json"):
        continue

    path = os.path.join(input_folder, filename)

    with open(path, "r", encoding="utf-8") as f:
        tables = json.load(f)

    print("\n")
    print("=" * 60)
    print(filename)
    print("Số bảng:", len(tables))
    print("=" * 60)

    total_rows = 0

    for table in tables:

        data = table.get("data", [])

        print(
            f"Trang {table.get('page')} "
            f"- Bảng {table.get('table_number')} "
            f"- {len(data)} dòng"
        )

        if len(data) > 0:

            print("Dòng đầu tiên:")
            print(data[0])

        if len(data) > 1:

            print("Dòng thứ hai:")
            print(data[1])

        total_rows += len(data)

    print("Tổng số dòng:", total_rows)