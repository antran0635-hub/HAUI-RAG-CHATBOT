import os
import json


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

PROCESSED_DIR = os.path.join(
    BASE_DIR,
    "data",
    "processed"
)


MAIN_FILE = os.path.join(
    PROCESSED_DIR,
    "haui_rag_documents.json"
)

EXTRA_FILE = os.path.join(
    PROCESSED_DIR,
    "haui_result_2024_2026_documents.json"
)

OUTPUT_FILE = os.path.join(
    PROCESSED_DIR,
    "haui_rag_documents_full.json"
)


# Đọc dữ liệu chính
with open(
    MAIN_FILE,
    "r",
    encoding="utf-8"
) as f:
    main_documents = json.load(f)


# Đọc dữ liệu 2024 + 2026
with open(
    EXTRA_FILE,
    "r",
    encoding="utf-8"
) as f:
    extra_documents = json.load(f)


# Ghép dữ liệu
all_documents = main_documents + extra_documents


# Lưu
with open(
    OUTPUT_FILE,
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
print("ĐÃ GHÉP DỮ LIỆU RAG")
print("=" * 50)

print(f"Documents ban đầu: {len(main_documents)}")
print(f"Documents bổ sung: {len(extra_documents)}")
print(f"Tổng cộng: {len(all_documents)}")

print(f"File đầu ra:")
print(OUTPUT_FILE)