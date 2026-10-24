import fitz
import os

# ==============================
# 1. CẤU HÌNH THƯ MỤC
# ==============================

# Thư mục chứa PDF gốc
input_folder = "data/raw"

# Thư mục chứa file TXT sau khi trích xuất
output_folder = "data/clean"

# Tự động tạo thư mục clean nếu chưa có
os.makedirs(output_folder, exist_ok=True)


# ==============================
# 2. DUYỆT CÁC FILE PDF
# ==============================

for filename in os.listdir(input_folder):

    # Chỉ xử lý file có đuôi .pdf
    if filename.lower().endswith(".pdf"):

        pdf_path = os.path.join(input_folder, filename)

        print(f"\nĐang xử lý: {filename}")

        all_text = ""

        # ==============================
        # 3. ĐỌC TỪNG TRANG PDF
        # ==============================

        # Đảm bảo PDF được đóng kể cả khi xảy ra lỗi
        with fitz.open(pdf_path) as doc:
            for page_number, page in enumerate(doc, start=1):

                # Lấy text của trang
                text = page.get_text()

                # Ghi số trang để sau này làm citation
                all_text += f"\n\n===== TRANG {page_number} =====\n\n"

                all_text += text

        # ==============================
        # 4. TẠO FILE TXT
        # ==============================

        output_name = os.path.splitext(filename)[0] + ".txt"

        output_path = os.path.join(
            output_folder,
            output_name
        )

        # Lưu UTF-8 để giữ tiếng Việt
        with open(
            output_path,
            "w",
            encoding="utf-8"
        ) as f:

            f.write(all_text)

        print(f"Đã tạo: {output_path}")

# ==============================
# 5. THÔNG BÁO HOÀN THÀNH
# ==============================

print("\n====================================")
print("ĐÃ HOÀN THÀNH TRÍCH XUẤT PDF")
print("====================================")