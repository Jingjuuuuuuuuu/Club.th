# Club.th

เว็บรวมงานอีเวนต์ งานวิ่ง wellness และคลับในกรุงเทพฯ อัปเดตเองวันละ 2 รอบ

เว็บจริง: https://jingjuuuuuuuuu.github.io/Club.th/

## ไฟล์ใน repo

| ไฟล์ | หน้าที่ |
|---|---|
| `site/index.html` | หน้าเว็บทั้งหมด (HTML, CSS, JavaScript ในไฟล์เดียว) อ่านข้อมูลจาก `data.json` |
| `site/1.ttf`, `site/3.ttf` | ฟอนต์ IBM Plex Sans Thai (สัญญาอนุญาตอยู่ใน `site/FONT-LICENSE.txt`) |
| `site/club-identity/registry.js` | ทะเบียน Community: โลโก้ของแต่ละคลับ และรายการว่าคลับไหนจัดงานไหน (แก้ด้วยมือ) |
| `site/club-identity/widget.js`, `widget.css` | โค้ดที่แสดงโลโก้ ชื่อผู้จัด และหน้าโปรไฟล์ของคลับ |
| `scripts/build.py` | ดึงข้อมูลงานจาก iwelty และ Eventpass รวมกับไฟล์ด้านล่าง แล้วเขียน `data.json` |
| `.github/workflows/update.yml` | รัน `build.py` วันละ 2 รอบและทุกครั้งที่มี push แล้วเผยแพร่ขึ้น GitHub Pages |
| `data/events.json` | คลังข้อมูลที่บอตเขียนเอง อย่าแก้หรือลบ |
| `clubs.txt` | รายชื่อคลับ บรรทัดละคลับ |
| `extra-events.txt` | งานที่เพิ่มเอง บรรทัดละงาน: `วันที่ \| ชื่องาน \| สถานที่ \| ลิงก์` |
| `going.txt` | ใครไปงานไหน (ข้อมูลยังถูกเก็บ แต่หน้าเว็บรุ่นนี้ยังไม่แสดง) |

## โลโก้และโปรไฟล์ของ Community

แก้ที่ `site/club-identity/registry.js` ไฟล์เดียว และอย่าเปลี่ยน `id` ของคลับ

- **ใส่โลโก้:** วางภาพสี่เหลี่ยมจัตุรัส 256 × 256 (PNG, WebP หรือ JPG) ใน `site/club-identity/` ตั้งชื่อไฟล์ตามช่อง `file` ของคลับนั้น ใส่ `source` เป็นลิงก์ https ของแหล่งทางการ แล้วตั้ง `approved` เป็น `true` เมื่อคลับอนุญาตให้ใช้โลโก้แล้วเท่านั้น คลับที่ยังไม่มีโลโก้จะแสดงอักษรย่อ
- **ผูกงานกับคลับ:** เพิ่มแถวใน `links` โดยใช้ `eventId` จากช่อง `id` ของงานใน `data.json`, `role` เป็น `organizer`, `co_organizer` หรือ `host`, `evidence` เป็นลิงก์ https ที่ยืนยันว่าคลับนี้เป็นผู้จัด และ `verified` เป็น `true` งานที่ผูกแล้วจะขึ้นในโปรไฟล์ของคลับ แยกเป็นงานที่กำลังจะมาและงานที่จบแล้ว
- เว็บขายบัตรและสถานที่จัดงานไม่ใช่ผู้จัด อย่าผูกงานจากสองอย่างนี้
- งานใหม่ที่ระบบดึงมาจะยังไม่ถูกผูกกับคลับเอง ต้องเพิ่มแถวใน `links`
- งานที่จบแล้วอยู่ในข้อมูล 45 วัน (ค่า `KEEP_PAST_DAYS` ใน `scripts/build.py`) พ้นจากนั้นจะหายจากโปรไฟล์

## ดูหน้าเว็บในเครื่อง

```
cd site
curl -o data.json https://jingjuuuuuuuuu.github.io/Club.th/data.json
python3 -m http.server 8000
```

แล้วเปิด http://localhost:8000 แก้ `site/index.html` แล้ว push เข้า `main` เว็บจริงจะอัปเดตเองภายใน 1–2 นาที
