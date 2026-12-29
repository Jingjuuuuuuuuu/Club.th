# Club.th

เว็บรวมงานอีเวนต์ งานวิ่ง wellness และคลับในกรุงเทพฯ อัปเดตเองวันละ 2 รอบ

เว็บจริง: https://jingjuuuuuuuuu.github.io/Club.th/

## ไฟล์ใน repo

| ไฟล์ | หน้าที่ |
|---|---|
| `site/index.html` | หน้าเว็บทั้งหมด (HTML, CSS, JavaScript ในไฟล์เดียว) อ่านข้อมูลจาก `data.json` |
| `site/1.ttf`, `site/3.ttf` | ฟอนต์ IBM Plex Sans Thai (สัญญาอนุญาตอยู่ใน `site/FONT-LICENSE.txt`) |
| `scripts/build.py` | ดึงข้อมูลงานจาก iwelty และ Eventpass รวมกับไฟล์ด้านล่าง แล้วเขียน `data.json` |
| `.github/workflows/update.yml` | รัน `build.py` วันละ 2 รอบและทุกครั้งที่มี push แล้วเผยแพร่ขึ้น GitHub Pages |
| `data/events.json` | คลังข้อมูลที่บอตเขียนเอง อย่าแก้หรือลบ |
| `clubs.txt` | รายชื่อคลับ บรรทัดละคลับ |
| `extra-events.txt` | งานที่เพิ่มเอง บรรทัดละงาน: `วันที่ \| ชื่องาน \| สถานที่ \| ลิงก์` |
| `going.txt` | ใครไปงานไหน (ข้อมูลยังถูกเก็บ แต่หน้าเว็บรุ่นนี้ยังไม่แสดง) |

## ดูหน้าเว็บในเครื่อง

```
cd site
curl -o data.json https://jingjuuuuuuuuu.github.io/Club.th/data.json
python3 -m http.server 8000
```

แล้วเปิด http://localhost:8000 แก้ `site/index.html` แล้ว push เข้า `main` เว็บจริงจะอัปเดตเองภายใน 1–2 นาที
