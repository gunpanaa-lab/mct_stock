"""Import parts from an Excel stock report into the Supabase database.

Uses only the "Barcode หลัก" and "ชื่อสินค้า" columns. Quantities are not
imported (new parts start at 0). Parts whose barcode is already in the
database are skipped, never overwritten.

Usage (in the mct-stock folder, with the app's .venv):
    .venv/bin/python import_products.py "Stock_categorized.xlsx" --dry-run
    .venv/bin/python import_products.py "Stock_categorized.xlsx"

It asks for your staff email and password (the same as the app login).
"""
import argparse
import csv
import datetime
import getpass
import sys

from openpyxl import load_workbook
from postgrest.types import ReturnMethod

from store import StoreError, SupabaseStore, _client

SHEET = "มีชัยแทรกเตอร์"
BARCODE_COL = "Barcode หลัก"
NAME_COL = "ชื่อสินค้า"
BATCH = 500


def as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_parts(path: str, sheet: str):
    wb = load_workbook(path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        sys.exit(f"ไม่พบชีต '{sheet}' ในไฟล์ (มี: {', '.join(wb.sheetnames)})")
    rows = wb[sheet].iter_rows(values_only=True)
    head = [as_text(h) for h in next(rows)]
    try:
        bi, ni = head.index(BARCODE_COL), head.index(NAME_COL)
    except ValueError:
        sys.exit(f"ไม่พบคอลัมน์ '{BARCODE_COL}' หรือ '{NAME_COL}'")
    parts, skipped = {}, []
    for line, r in enumerate(rows, start=2):
        barcode, name = as_text(r[bi]), as_text(r[ni])
        if isinstance(r[bi], (datetime.date, datetime.datetime)):
            # Excel turned a code like 3220-6-4 into a date: the real barcode is lost
            skipped.append((line, barcode, name, "Excel แปลงบาร์โค้ดเป็นวันที่ ตรวจในไฟล์"))
        elif not barcode or not name:
            skipped.append((line, barcode, name, "ไม่มีบาร์โค้ดหรือชื่อ"))
        elif barcode in parts:
            skipped.append((line, barcode, name, f"บาร์โค้ดซ้ำ (ใช้ชื่อแรก: {parts[barcode]})"))
        else:
            parts[barcode] = name
    return parts, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--sheet", default=SHEET)
    ap.add_argument("--dry-run", action="store_true", help="อ่านไฟล์และสรุปผลเท่านั้น ไม่อัปโหลด")
    args = ap.parse_args()

    parts, skipped = read_parts(args.xlsx, args.sheet)
    print(f"อ่านได้ {len(parts):,} รายการที่ไม่ซ้ำ, ข้าม {len(skipped):,} แถว")
    if skipped:
        with open("import_skipped.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["แถวใน Excel", "บาร์โค้ด", "ชื่อสินค้า", "เหตุผล"])
            w.writerows(skipped)
        print("รายการที่ข้ามบันทึกไว้ใน import_skipped.csv")
    if args.dry_run:
        return

    email = input("อีเมลพนักงาน: ").strip()
    password = getpass.getpass("รหัสผ่าน: ")
    store = SupabaseStore()
    try:
        auth = store.sign_in(email, password)
    except StoreError as err:
        sys.exit(str(err))
    if not store.is_staff(auth["access_token"]):
        sys.exit("บัญชีนี้ยังไม่ได้รับสิทธิ์")

    db = _client()
    db.postgrest.auth(auth["access_token"])
    items = [{"barcode": b, "name": n} for b, n in parts.items()]
    done = 0
    for i in range(0, len(items), BATCH):
        chunk = items[i:i + BATCH]
        # on_conflict + ignore_duplicates: parts already in the database are left as they are
        db.table("products").upsert(chunk, on_conflict="barcode", ignore_duplicates=True,
                                    returning=ReturnMethod.minimal).execute()
        done += len(chunk)
        print(f"\rอัปโหลดแล้ว {done:,}/{len(items):,}", end="", flush=True)
    total = db.rpc("stock_stats").execute().data[0]["items"]
    print(f"\nเสร็จแล้ว ตอนนี้ในระบบมีสินค้า {total:,} รายการ")


if __name__ == "__main__":
    main()
