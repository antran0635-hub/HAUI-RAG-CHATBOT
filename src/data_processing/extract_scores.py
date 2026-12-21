
import csv
import json
import re
import unicodedata
from collections import OrderedDict, defaultdict
from pathlib import Path

# =========================================================
# 1. CẤU HÌNH ĐƯỜNG DẪN
# =========================================================

MD_DIR = Path("data/clean/markdown")

OUT_JSON = Path("data/processed/diem_chuan.json")
OUT_CSV = Path("data/processed/diem_chuan.csv")
OUT_CHUNKS = Path("data/processed/chunks/haui_score_chunks.json")


# =========================================================
# 2. PHÂN NHÓM NGÀNH
# Đây là quy ước của nhóm đồ án, không phải phân loại chính thức.
# Một ngành có thể thuộc nhiều nhóm.
# =========================================================

NHOM_NGANH = OrderedDict([
    (
        "Điện tử - Cơ điện tử - Tự động hóa",
        r"điện tử|tự động hóa|robot|vi mạch"
    ),
    (
        "Cơ khí - Ô tô - Nhiệt",
        r"cơ khí|ô tô|khuôn mẫu|kỹ thuật nhiệt"
    ),
    (
        "Công nghệ thông tin",
        r"khoa học máy tính|mạng máy tính|phần mềm|"
        r"hệ thống thông tin|kỹ thuật máy tính|"
        r"công nghệ thông tin|an toàn thông tin|"
        r"trí tuệ nhân tạo|đa phương tiện|vi mạch"
    ),
    (
        "Kinh tế - Quản trị - Kế toán",
        r"kinh tế|quản trị kinh doanh|quản trị nhân lực|"
        r"quản trị văn phòng|marketing|tài chính|"
        r"kế toán|kiểm toán|logistics|phân tích dữ liệu kinh doanh"
    ),
    (
        "Du lịch - Khách sạn - Nhà hàng",
        r"du lịch|khách sạn|nhà hàng"
    ),
    (
        "Ngôn ngữ - Trung Quốc học",
        r"ngôn ngữ|trung quốc học"
    ),
    (
        "Hóa - Thực phẩm - Môi trường - Vật liệu - Dệt may - Thời trang",
        r"hóa học|hóa dược|thực phẩm|sinh học|"
        r"môi trường|vật liệu|dệt|thời trang"
    ),
])

OTHER = "Khác"


# =========================================================
# 3. ÁNH XẠ CỘT BẢNG
# =========================================================

HEADER_FIELDS = [
    (r"^tt$", "tt"),
    (r"^mã", "ma"),
    (r"^tên ngành", "ten"),
    (r"^phương thức", "phuong_thuc"),
    (r"^điểm chuẩn", "diem"),
    (r"thứ nhất", "tcp1"),
    (r"thứ hai", "tcp2"),
    (r"^tiêu chí phụ", "tcp1"),
]

MARKER = re.compile(
    r"<!--\s*trang\s+(\d+)\s*(?:\(OCR\))?\s*-->"
)


# =========================================================
# 4. CHUẨN HÓA DỮ LIỆU
# =========================================================

def slugify(text):
    text = text.replace("đ", "d").replace("Đ", "D")

    text = "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )

    return re.sub(
        r"[^a-z0-9]+",
        "-",
        text.lower()
    ).strip("-")


def norm(text):
    return (
        unicodedata.normalize("NFC", text)
        .lower()
        .replace("hoá", "hóa")
        .replace("–", "-")
    )


def nhom_cua(ten):
    n = norm(ten)

    groups = [
        group
        for group, pattern in NHOM_NGANH.items()
        if re.search(pattern, n)
    ]

    return groups or [OTHER]


def canon(ten):
    """Chuẩn hóa tên ngành để đối chiếu giữa các năm."""

    n = norm(ten)

    tag = (
        " [liên kết 2+2]"
        if "liên kết" in n or "lk2+2" in n
        else " [tiếng anh]"
        if "tiếng anh" in n
        else ""
    )

    n = re.sub(r"\(.*?\)", "", n)
    n = re.sub(r"\s*-\s*", " - ", n)
    n = re.sub(r"\s+", " ", n)

    return n.strip(" ,") + tag


def fmt(value):
    """Định dạng điểm chuẩn với dấu phẩy thập phân."""

    return f"{value:.2f}".replace(".", ",")


# =========================================================
# 5. ĐỌC BẢNG MARKDOWN
# =========================================================

def parse_row(line):
    return [
        cell.strip()
        for cell in line.strip().strip("|").split("|")
    ]


def is_separator(line):
    return (
        bool(re.fullmatch(r"\|[\s:\-|]+\|", line.strip()))
        and "-" in line
    )


def parse_file(md_path):

    stem = md_path.stem

    year_match = re.search(r"20\d{2}", stem)

    if not year_match:
        raise ValueError(
            f"Không tìm thấy năm trong tên file: {md_path.name}"
        )

    year = int(year_match.group())

    text = md_path.read_text(encoding="utf-8")

    markers = list(MARKER.finditer(text))

    mapping = {}
    rows = []

    for i, marker in enumerate(markers):

        page = int(marker.group(1))

        end = (
            markers[i + 1].start()
            if i + 1 < len(markers)
            else len(text)
        )

        body = text[marker.end():end]

        for line in body.splitlines():

            if not line.lstrip().startswith("|"):
                continue

            if is_separator(line):
                continue

            cells = parse_row(line)

            # Nhận diện dòng tiêu đề
            if cells and cells[0].strip().lower() == "tt":

                mapping = {}

                for idx, cell in enumerate(cells):

                    for pattern, field in HEADER_FIELDS:

                        if re.search(
                            pattern,
                            cell.strip().lower()
                        ):
                            mapping[field] = idx
                            break

                required = {"tt", "ma", "ten", "diem"}

                missing = required - mapping.keys()

                if missing:
                    raise ValueError(
                        f"{stem} trang {page}: "
                        f"Thiếu cột {sorted(missing)}"
                    )

                continue

            if not mapping or not cells[0].isdigit():
                continue

            def get(field):
                if field in mapping and mapping[field] < len(cells):
                    return cells[mapping[field]]

                return ""

            diem_raw = get("diem")

            try:
                diem = float(diem_raw.replace(",", "."))
            except ValueError:
                raise ValueError(
                    f"{stem} trang {page}: "
                    f"Không đọc được điểm: {line}"
                )

            ten = get("ten")

            rows.append({
                "year": year,
                "source": f"{stem}.pdf",
                "title": stem,
                "page": page,
                "tt": int(get("tt")),
                "ma": get("ma"),
                "ten": ten,
                "diem_chuan": diem,
                "phuong_thuc": get("phuong_thuc"),
                "tieu_chi_phu_1": get("tcp1"),
                "tieu_chi_phu_2": get("tcp2"),
                "nhom_nganh": nhom_cua(ten),
            })

    return year, rows


# =========================================================
# 6. CHUYỂN MỖI BẢN GHI THÀNH CÂU KHẲNG ĐỊNH
# =========================================================

def sentence(r):

    d = fmt(r["diem_chuan"])

    y = r["year"]
    ten = r["ten"]
    ma = r["ma"]

    if y == 2024:

        s = (
            f"Năm {y}, ngành {ten} "
            f"(mã ngành/CTĐT {ma}) "
            f"có điểm chuẩn trúng tuyển là {d} "
            f"theo phương thức xét tuyển kết quả thi "
            f"tốt nghiệp THPT (phương thức 3)."
        )

        if r["tieu_chi_phu_1"]:
            s += (
                f" Tiêu chí phụ thứ nhất: "
                f"{r['tieu_chi_phu_1']}."
            )

        if r["tieu_chi_phu_2"]:
            s += (
                f" Tiêu chí phụ thứ hai: "
                f"{r['tieu_chi_phu_2']}."
            )

        return s

    pt_raw = r["phuong_thuc"]

    pt = ""

    if pt_raw:

        if pt_raw.startswith("PT"):
            pt = f", xét theo các phương thức {pt_raw}"
        else:
            pt = f", xét theo {pt_raw}"

    s = (
        f"Năm {y}, ngành {ten} "
        f"(mã xét tuyển {ma}) "
        f"có điểm chuẩn trúng tuyển là {d}{pt}."
    )

    if r["tieu_chi_phu_1"]:
        s += f" Tiêu chí phụ: {r['tieu_chi_phu_1']}."

    return s


# =========================================================
# 7. TẠO CHUNK CHUẨN
# =========================================================

def make_chunk(chunk_id, kind, body, rows, extra=None):

    if not rows:
        raise ValueError(
            f"Chunk {chunk_id} không có dữ liệu"
        )

    extra = extra or {}

    refs = sorted({
        (r["source"], r["page"], r["year"])
        for r in rows
    })

    first = rows[0]

    years = sorted({
        r["year"]
        for r in rows
    })

    if len(refs) == 1:

        context = (
            f"[{first['title']} - trang {first['page']}]"
        )

    else:

        context = (
            "[Kết quả xét tuyển đại học chính quy "
            + "/".join(str(y) for y in years)
            + "]"
        )

    return {
        "chunk_id": chunk_id,
        "doc_id": f"{slugify(first['title'])}_p{first['page']}",
        "source": first["source"],
        "title": first["title"],
        "doc_type": "ket_qua_xet_tuyen",

        # Metadata năm
        "year": years[0] if len(years) == 1 else None,
        "year_min": min(years),
        "year_max": max(years),
        "years": years,

        # Metadata trang
        "page": first["page"] if len(refs) == 1 else None,

        "kind": kind,
        "chunk_index": 0,
        "n_chars": len(body),

        # Danh sách nguồn và trang tham chiếu
        "refs": [
            {
                "source": source,
                "page": page,
                "year": year
            }
            for source, page, year in refs
        ],

        "text": f"{context}\n{body}",

        **extra,
    }


# =========================================================
# 8. CHƯƠNG TRÌNH CHÍNH
# =========================================================

def main():

    all_rows = []

    # -----------------------------------------------------
    # 8.1. Đọc dữ liệu 2024, 2025, 2026
    # -----------------------------------------------------

    for md in sorted(
        MD_DIR.glob("Kết quả xét tuyển*.md")
    ):

        year, rows = parse_file(md)

        mas = [r["ma"] for r in rows]

        if len(mas) != len(set(mas)):
            raise ValueError(
                f"{md.name}: Trùng mã xét tuyển"
            )

        if not rows:
            raise ValueError(
                f"{md.name}: Không đọc được bản ghi nào"
            )

        print(
            f"Năm {year}: {len(rows)} ngành/chương trình "
            f"(trang {sorted({r['page'] for r in rows})})"
        )

        all_rows.extend(rows)

    if not all_rows:

        raise SystemExit(
            "Không tìm thấy file "
            "'Kết quả xét tuyển*.md' trong "
            + str(MD_DIR)
        )

    # -----------------------------------------------------
    # 8.2. Xuất JSON
    # -----------------------------------------------------

    OUT_JSON.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUT_JSON.write_text(
        json.dumps(
            all_rows,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # -----------------------------------------------------
    # 8.3. Xuất CSV
    # -----------------------------------------------------

    with OUT_CSV.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        cols = [
            "year",
            "tt",
            "ma",
            "ten",
            "diem_chuan",
            "phuong_thuc",
            "tieu_chi_phu_1",
            "tieu_chi_phu_2",
            "nhom_nganh",
            "page",
            "source"
        ]

        writer = csv.writer(f)

        writer.writerow(cols)

        for r in all_rows:

            writer.writerow([
                " | ".join(r[c])
                if c == "nhom_nganh"
                else r[c]
                for c in cols
            ])

    # -----------------------------------------------------
    # 8.4. TẠO CÁC LOẠI CHUNK
    # -----------------------------------------------------

    chunks = []

    # -----------------------------------------------------
    # Loại 1: SCORE_ROW
    # Mỗi ngành/năm tạo một câu khẳng định
    # -----------------------------------------------------

    for r in all_rows:

        chunks.append(
            make_chunk(
                f"score_{r['year']}_{slugify(r['ma'])}",
                "score_row",
                sentence(r),
                [r],
                {
                    "ma_nganh": r["ma"],
                    "ten_nganh": r["ten"],
                    "diem_chuan": r["diem_chuan"],
                    "nhom_nganh": r["nhom_nganh"],
                }
            )
        )

    # -----------------------------------------------------
    # Loại 2: SCORE_GROUP
    # Danh sách đầy đủ ngành theo nhóm và năm
    # -----------------------------------------------------

    for year in sorted({
        r["year"] for r in all_rows
    }):

        for group in list(NHOM_NGANH) + [OTHER]:

            members = [
                r for r in all_rows
                if r["year"] == year
                and group in r["nhom_nganh"]
            ]

            if not members:
                continue

            lines = [
                f"- {r['ten']} "
                f"(mã {r['ma']}): "
                f"{fmt(r['diem_chuan'])}"
                for r in members
            ]

            body = (
                f"Năm {year}, nhóm ngành {group} "
                f"có {len(members)} ngành/chương trình "
                f"trong kết quả xét tuyển. "
                f"Danh sách đầy đủ và điểm chuẩn trúng tuyển:\n"
                + "\n".join(lines)
            )

            chunks.append(
                make_chunk(
                    f"scoregroup_{year}_{slugify(group)}",
                    "score_group",
                    body,
                    members,
                    {
                        "nhom_nganh": [group],
                        "n_nganh": len(members),
                    }
                )
            )

    # -----------------------------------------------------
    # Loại 3: SCORE_HISTORY
    # Điểm chuẩn một ngành qua nhiều năm
    # -----------------------------------------------------

    by_key = defaultdict(list)

    for r in all_rows:
        by_key[canon(r["ten"])].append(r)

    # Kiểm tra cùng tên chuẩn hóa nhưng khác mã
    name_codes = defaultdict(set)

    for r in all_rows:
        name_codes[canon(r["ten"])].add(r["ma"])

    for name, codes in name_codes.items():

        if len(codes) > 1:

            print(
                f"CẦN KIỂM TRA MÃ NGÀNH: "
                f"{name} - {sorted(codes)}"
            )

    for key, rs in by_key.items():

        if len({
            r["year"] for r in rs
        }) < 2:
            continue

        rs = sorted(
            rs,
            key=lambda r: r["year"]
        )

        name = rs[-1]["ten"]

        trend = "; ".join(
            f"{r['year']}: {fmt(r['diem_chuan'])}"
            for r in rs
        )

        body = (
            f"Điểm chuẩn trúng tuyển ngành "
            f"{name} qua các năm - {trend}."
        )

        chunks.append(
            make_chunk(
                f"scorehist_{slugify(key)}",
                "score_history",
                body,
                rs,
                {
                    "ten_nganh": name,
                    "nhom_nganh": rs[-1]["nhom_nganh"],
                }
            )
        )

    # -----------------------------------------------------
    # 8.5. Xuất file CHUNKS
    # -----------------------------------------------------

    OUT_CHUNKS.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUT_CHUNKS.write_text(
        json.dumps(
            chunks,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # -----------------------------------------------------
    # 8.6. Thống kê kết quả
    # -----------------------------------------------------

    print(
        f"\nĐã ghi {len(all_rows)} hàng có cấu trúc "
        f"-> {OUT_JSON} và {OUT_CSV}"
    )

    kinds = {
        kind: sum(
            1 for c in chunks
            if c["kind"] == kind
        )
        for kind in (
            "score_row",
            "score_group",
            "score_history"
        )
    }

    print(
        f"Đã ghi {len(chunks)} chunk "
        f"-> {OUT_CHUNKS}: {kinds}"
    )

    # -----------------------------------------------------
    # 8.7. RÀ SOÁT NHÓM NGÀNH NĂM 2026
    # -----------------------------------------------------

    print(
        "\nRÀ SOÁT NHÓM NGÀNH (năm 2026)"
    )

    for group in list(NHOM_NGANH) + [OTHER]:

        names = [
            r["ten"]
            for r in all_rows
            if r["year"] == 2026
            and group in r["nhom_nganh"]
        ]

        if names:

            print(
                f"[{group}] {len(names)} ngành: "
                + "; ".join(names)
            )

    unmatched = sorted({
        r["ten"]
        for r in all_rows
        if r["nhom_nganh"] == [OTHER]
    })

    if unmatched:

        print(
            "\nNgành CHƯA thuộc nhóm nào "
            "(cân nhắc thêm vào NHOM_NGANH):"
        )

        for name in unmatched:
            print(" -", name)


if __name__ == "__main__":
    main()
