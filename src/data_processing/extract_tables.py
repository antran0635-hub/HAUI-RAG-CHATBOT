import pdfplumber
import os

input_folder = "data/raw"

for filename in os.listdir(input_folder):

    if filename.lower().endswith(".pdf"):

        pdf_path = os.path.join(input_folder, filename)

        print("\n========================================")
        print(f"FILE: {filename}")
        print("========================================")

        with pdfplumber.open(pdf_path) as pdf:

            print(f"Số trang: {len(pdf.pages)}")

            for page_number, page in enumerate(pdf.pages, start=1):

                tables = page.extract_tables()

                if tables:

                    print(f"\n--- TRANG {page_number} ---")
                    print(f"Tìm thấy {len(tables)} bảng")

                    for table_number, table in enumerate(tables, start=1):

                        print(f"\nBẢNG {table_number}")

                        for row in table[:5]:
                            print(row)