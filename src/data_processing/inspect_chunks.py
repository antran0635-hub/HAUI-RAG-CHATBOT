
"""
Nhiệm vụ 4: Kiểm tra chất lượng dữ liệu chunk trước khi tạo vector.

Chức năng:
- Thống kê số lượng và độ dài chunk.
- Thống kê theo tài liệu, loại chunk và năm.
- Phát hiện ID trùng, thiếu metadata và nội dung rỗng.
- Kiểm tra chunk vượt giới hạn.
- Lọc chunk theo tên tài liệu và từ khóa.
- Hiển thị ngẫu nhiên các chunk để kiểm tra thủ công.
"""

import argparse
import json
import random
from collections import Counter
from pathlib import Path


# =========================
# 1. CẤU HÌNH
# =========================

CHUNKS = Path("data/processed/chunks/haui_chunks.json")

CHUNK_SIZE = 400
MIN_CHARS = 20
SAMPLE_SIZE = 4

REQUIRED_FIELDS = [
    "chunk_id",
    "doc_id",
    "source",
    "title",
    "doc_type",
    "year",
    "page",
    "kind",
    "chunk_index",
    "n_chars",
    "text"
]


# =========================
# 2. ĐỌC DỮ LIỆU
# =========================

def load_chunks():
    """Đọc dữ liệu chunk từ file JSON."""

    if not CHUNKS.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy file: {CHUNKS}"
        )

    try:
        chunks = json.loads(
            CHUNKS.read_text(encoding="utf-8")
        )
    except json.JSONDecodeError as error:
        raise ValueError(
            f"File JSON không hợp lệ: {error}"
        ) from error

    if not isinstance(chunks, list):
        raise ValueError(
            "Dữ liệu JSON phải là một danh sách chunk."
        )

    return chunks


# =========================
# 3. KIỂM TRA CẤU TRÚC
# =========================

def validate_chunks(chunks):
    """Kiểm tra các trường dữ liệu bắt buộc."""

    missing_fields = []
    empty_text = []
    duplicate_ids = []

    seen_ids = set()

    for index, chunk in enumerate(chunks):

        if not isinstance(chunk, dict):
            missing_fields.append(
                (index, "Không phải object")
            )
            continue

        missing = [
            field
            for field in REQUIRED_FIELDS
            if field not in chunk
        ]

        if missing:
            missing_fields.append(
                (index, missing)
            )

        chunk_id = chunk.get("chunk_id")

        if chunk_id:

            if chunk_id in seen_ids:
                duplicate_ids.append(chunk_id)

            seen_ids.add(chunk_id)

        text = chunk.get("text")

        if not isinstance(text, str) or not text.strip():
            empty_text.append(index)

    print("\nKIỂM TRA CẤU TRÚC")
    print("=" * 60)

    print(f"Chunk thiếu trường: {len(missing_fields)}")
    print(f"Chunk có nội dung rỗng: {len(empty_text)}")
    print(f"ID bị trùng: {len(duplicate_ids)}")

    if missing_fields:
        print("\nChi tiết chunk thiếu trường:")

        for item in missing_fields[:10]:
            print(" ", item)

    if empty_text:
        print("\nCác vị trí có nội dung rỗng:")
        print(" ", empty_text[:20])

    if duplicate_ids:
        print("\nCác ID trùng:")
        print(" ", duplicate_ids[:20])

    return {
        "missing": missing_fields,
        "empty": empty_text,
        "duplicate": duplicate_ids
    }


# =========================
# 4. THỐNG KÊ ĐỘ DÀI
# =========================

def show_length_stats(chunks):
    """Thống kê độ dài nội dung các chunk."""

    valid = [
        c for c in chunks
        if isinstance(c, dict)
        and isinstance(c.get("n_chars"), int)
    ]

    sizes = [
        c["n_chars"]
        for c in valid
    ]

    print("\nTHỐNG KÊ ĐỘ DÀI")
    print("=" * 60)

    if not sizes:
        print("Không có dữ liệu độ dài hợp lệ.")
        return

    print(f"Tổng số chunk: {len(sizes)}")
    print(f"Ngắn nhất: {min(sizes)} ký tự")
    print(f"Dài nhất: {max(sizes)} ký tự")
    print(f"Trung bình: {sum(sizes) / len(sizes):.1f} ký tự")

    print(
        f"Chunk dưới {MIN_CHARS} ký tự: "
        f"{sum(1 for s in sizes if s < MIN_CHARS)}"
    )

    print(
        f"Chunk trên {CHUNK_SIZE} ký tự: "
        f"{sum(1 for s in sizes if s > CHUNK_SIZE)}"
    )


# =========================
# 5. THỐNG KÊ THEO NHÓM
# =========================

def show_group_stats(chunks, field, title):
    """Thống kê chunk theo một trường metadata."""

    counter = Counter(
        str(c.get(field) or "Chưa xác định")
        for c in chunks
        if isinstance(c, dict)
    )

    print(f"\n{title}")
    print("=" * 60)

    if not counter:
        print("Không có dữ liệu.")
        return

    for name, count in counter.most_common():
        print(f"{name}: {count} chunk")


# =========================
# 6. PHÁT HIỆN CHUNK QUÁ DÀI
# =========================

def inspect_oversized(chunks):
    """Kiểm tra chunk vượt giới hạn."""

    long_text = []
    long_table = []

    for chunk in chunks:

        if not isinstance(chunk, dict):
            continue

        size = chunk.get("n_chars", 0)

        if not isinstance(size, int):
            continue

        if chunk.get("kind") == "text" and size > CHUNK_SIZE:
            long_text.append(chunk)

        elif chunk.get("kind") == "table" and size > CHUNK_SIZE:
            long_table.append(chunk)

    print("\nKIỂM TRA CHUNK QUÁ DÀI")
    print("=" * 60)

    print(
        f"Chunk văn bản vượt {CHUNK_SIZE} ký tự: "
        f"{len(long_text)}"
    )

    print(
        f"Chunk bảng vượt {CHUNK_SIZE} ký tự: "
        f"{len(long_table)}"
    )

    if long_text:
        print("\nMột số chunk văn bản quá dài:")

        for chunk in long_text[:5]:
            print(
                chunk.get("chunk_id"),
                "|",
                chunk.get("n_chars"),
                "ký tự"
            )

    if long_table:
        print("\nMột số chunk bảng quá dài:")

        for chunk in long_table[:5]:
            print(
                chunk.get("chunk_id"),
                "|",
                chunk.get("n_chars"),
                "ký tự"
            )

    print(
        "\nLưu ý: Chunk bảng có thể vượt giới hạn "
        "nếu một hàng bảng quá dài. Không nên cắt "
        "đôi hàng chỉ để đạt giới hạn ký tự."
    )


# =========================
# 7. LỌC CHUNK
# =========================

def filter_chunks(
    chunks,
    source_kw="",
    text_kw="",
    kind="",
    year=""
):
    """Lọc chunk theo các điều kiện."""

    result = []

    for chunk in chunks:

        if not isinstance(chunk, dict):
            continue

        source = str(chunk.get("source", "")).lower()
        text = str(chunk.get("text", "")).lower()
        chunk_kind = str(chunk.get("kind", "")).lower()
        chunk_year = str(chunk.get("year", ""))

        if source_kw and source_kw.lower() not in source:
            continue

        if text_kw and text_kw.lower() not in text:
            continue

        if kind and kind.lower() != chunk_kind:
            continue

        if year and year != chunk_year:
            continue

        result.append(chunk)

    return result


# =========================
# 8. HIỂN THỊ CHUNK
# =========================

def show_samples(chunks, sample_size=SAMPLE_SIZE):
    """Hiển thị các chunk ngẫu nhiên."""

    print("\nKIỂM TRA NỘI DUNG CHUNK")
    print("=" * 70)

    if not chunks:
        print("Không có chunk phù hợp để hiển thị.")
        return

    samples = random.sample(
        chunks,
        min(sample_size, len(chunks))
    )

    for chunk in samples:

        print("=" * 70)

        print(
            "ID:",
            chunk.get("chunk_id")
        )

        print(
            "Tài liệu:",
            chunk.get("source")
        )

        print(
            "Loại:",
            chunk.get("kind")
        )

        print(
            "Năm:",
            chunk.get("year")
        )

        print(
            "Trang:",
            chunk.get("page")
        )

        print(
            "Độ dài:",
            chunk.get("n_chars"),
            "ký tự"
        )

        print("-" * 70)

        print(chunk.get("text", ""))

    print("=" * 70)


# =========================
# 9. CHƯƠNG TRÌNH CHÍNH
# =========================

def main():

    parser = argparse.ArgumentParser(
        description="Kiểm tra chất lượng dữ liệu chunk HaUI RAG."
    )

    # Giữ tương thích với cách chạy cũ:
    # python inspect_chunks.py "diem_chuan" "cong nghe"
    parser.add_argument(
        "source_kw",
        nargs="?",
        default="",
        help="Lọc theo tên tài liệu."
    )

    parser.add_argument(
        "text_kw",
        nargs="?",
        default="",
        help="Lọc theo từ khóa nội dung."
    )

    parser.add_argument(
        "--kind",
        choices=["text", "table"],
        default="",
        help="Lọc theo loại chunk."
    )

    parser.add_argument(
        "--year",
        default="",
        help="Lọc theo năm tuyển sinh."
    )

    parser.add_argument(
        "--sample",
        type=int,
        default=SAMPLE_SIZE,
        help="Số chunk muốn hiển thị."
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Giá trị random seed."
    )

    args = parser.parse_args()

    if args.sample < 0:
        parser.error("--sample không được âm.")

    chunks = load_chunks()

    print("=" * 60)
    print("KIỂM TRA DỮ LIỆU CHUNK - HAUI RAG")
    print("=" * 60)

    print(f"Tổng số chunk đọc được: {len(chunks)}")

    if not chunks:
        print("File chưa có dữ liệu chunk.")
        return

    # Thống kê tổng thể
    validate_chunks(chunks)

    show_length_stats(chunks)

    show_group_stats(
        chunks,
        "kind",
        "THỐNG KÊ THEO LOẠI CHUNK"
    )

    show_group_stats(
        chunks,
        "source",
        "THỐNG KÊ THEO TÀI LIỆU"
    )

    show_group_stats(
        chunks,
        "year",
        "THỐNG KÊ THEO NĂM"
    )

    inspect_oversized(chunks)

    # Lọc theo yêu cầu
    pool = filter_chunks(
        chunks,
        source_kw=args.source_kw,
        text_kw=args.text_kw,
        kind=args.kind,
        year=args.year
    )

    print("\nKẾT QUẢ LỌC")
    print("=" * 60)

    print(f"Số chunk phù hợp: {len(pool)}")

    random.seed(args.seed)

    show_samples(
        pool,
        sample_size=args.sample
    )


if __name__ == "__main__":
    main()
