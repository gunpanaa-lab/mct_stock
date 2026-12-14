# MCT สแกนสต็อก (Python / Flask)

ระบบนับสต็อกอะไหล่ด้วยการสแกนบาร์โค้ดจากมือถือ ข้อมูลเก็บใน Supabase

## การตรวจนับสต็อก
1. เมนู ตรวจนับสต็อก → สร้างรายการใหม่
2. กด สแกนบาร์โค้ด เพื่อเพิ่มสินค้า (สแกนซ้ำ = +1)
3. ปรับจำนวนด้วยปุ่ม − / + (บันทึกอัตโนมัติ)
4. บันทึกเป็นรูปภาพ หรือ ดาวน์โหลด Excel
   (ถ้าต้องการ ให้ ตัวเลือกเพิ่มเติม → อัปเดตสต็อกตามที่นับ)

## นำเข้าสินค้าจาก Excel
```
.venv/bin/python import_products.py "Stock_categorized.xlsx" --dry-run   # ตรวจไฟล์ก่อน
.venv/bin/python import_products.py "Stock_categorized.xlsx"             # อัปโหลดจริง
```
ใช้เฉพาะคอลัมน์ Barcode หลัก และ ชื่อสินค้า จากชีต มีชัยแทรกเตอร์ สินค้าที่มีอยู่แล้วจะไม่ถูกแก้ไข

## โครงสร้าง
- `app.py` – เว็บเซิร์ฟเวอร์ Flask (หน้าจอ, เข้าสู่ระบบ, รับเข้า/เบิกออก, ดาวน์โหลด CSV)
- `store.py` – เชื่อมต่อฐานข้อมูล Supabase (ทำงานในนามพนักงานที่เข้าสู่ระบบ)
- `templates/` – หน้าเว็บ (ภาษาไทย)
- `static/scan.js` – ส่วนเปิดกล้องสแกนบาร์โค้ด (ต้องเป็น JavaScript เพราะมือถือรันได้แค่ JavaScript)
- `render.yaml` – ตั้งค่าสำหรับขึ้นเว็บที่ Render

## ตั้งค่า (Environment variables)
- `SECRET_KEY` – ข้อความสุ่มยาว ๆ (Render สร้างให้อัตโนมัติ)
- `SUPABASE_URL`, `SUPABASE_KEY` – มีค่าเริ่มต้นของโปรเจกต์ร้านอยู่แล้ว (publishable key เปิดเผยได้)

## รันบนเครื่องตัวเอง
```
pip install -r requirements.txt
python app.py
```
แล้วเปิด http://localhost:5050 (กล้องบนมือถือใช้ได้เฉพาะเว็บที่เป็น https)

## เพิ่มพนักงาน
1. Supabase → Authentication → Users → Add user → Create new user (ติ๊ก Auto Confirm User)
2. Supabase → SQL Editor:
   `insert into public.staff (email, name) values ('อีเมล@ตัวอย่าง.com', 'ชื่อ');`
# mct_stock
