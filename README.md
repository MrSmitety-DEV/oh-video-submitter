<p align="center"><img src="docs/logo.png" width="120"></p>

<h1 align="center">OH Video Submitter</h1>

<p align="center">รวมคลิป YouTube / Shorts / TikTok ที่ลงในรอบนั้น แล้วกรอกฟอร์มส่งคลิปประจำเดือนของ Once Human Creator Program ให้</p>

<p align="center"><img src="docs/screenshot.png" width="900"></p>

## ดาวน์โหลด

โหลด **OH-Video-Submitter.exe** จากหน้า [Releases](https://github.com/MrSmitety-DEV/oh-video-submitter/releases/latest) แล้วดับเบิลคลิกได้เลย ไม่ต้องติดตั้ง Python

## ทำอะไรได้บ้าง

| | |
|---|---|
| **ดึงคลิป YouTube** | อ่านคลิปทุกคลิปที่ลงในช่วงของรอบ (11 → 10 เวลา PT) แยก **Shorts** กับ **Long-Form** ให้เอง ไลฟ์ไม่นับ (ไลฟ์ไปส่งในฟอร์ม CCV) ส่วน Premiere นับเป็นคลิปปกติ |
| **ดึงคลิป TikTok** | เปิดหน้าโปรไฟล์ TikTok ในเบราว์เซอร์ เลื่อนหน้าเอง เก็บลิงก์คลิปและโพสต์รูป แล้วกรองวันที่จากรหัสคลิป ไม่ต้องสมัคร API |
| **เลือกคลิปที่จะส่ง** | คลิก ✓ เพื่อเอาคลิปออก คลิกขวาเพื่อทำเครื่องหมาย **UGC** (ฟอร์มห้ามใส่คลิป UGC) ดับเบิลคลิกเพื่อสลับ Shorts ↔ Long-Form และเพิ่มลิงก์เองได้ |
| **ลิงก์ฟอร์ม** | ดึงจากประกาศใน Discord ด้วยบอทของคุณเอง (บอทตัวเดียวกับ CCV Calculator) หรือคัดลอกข้อความประกาศมาวาง |
| **กรอกฟอร์ม** | เปิดฟอร์มในเบราว์เซอร์แล้วกรอกให้ทุกช่อง ถ้าส่งไปแล้วจะเข้าหน้า *Edit your response* แล้วกรอกให้เอง **คุณกด Submit เอง** |
| **Autopilot** | พอรอบจบ (เวลา PT) จะดึงคลิปทั้งหมด หาลิงก์ฟอร์ม แล้วเปิดฟอร์มกรอกรอไว้ |

## ใช้ร่วมกับ OH CCV Calculator

ถ้าเครื่องนี้มี OH CCV Calculator อยู่แล้ว เปิดโปรแกรมครั้งแรกจะดึงการตั้งค่ามาให้เอง:
การล็อกอิน Google (client_secret.json), บอท Discord, Discord username, Region และโปรไฟล์เบราว์เซอร์ที่ล็อกอินไว้ ที่เหลือคือใส่ **ชื่อช่อง TikTok** ในหน้าตั้งค่า

## เริ่มใช้ครั้งแรก (ถ้ายังไม่มี CCV Calculator)

1. **YouTube**: สร้าง OAuth client แบบ *Desktop app* ใน Google Cloud เปิด **YouTube Data API v3** แล้วเลือกไฟล์ `client_secret.json` ในหน้าตั้งค่า กด ล็อกอิน
2. **TikTok**: ใส่ชื่อช่อง แล้วกด **ล็อกอิน Google / TikTok** เพื่อล็อกอิน Google (บัญชีที่ใช้ส่งฟอร์ม) และ TikTok ในเบราว์เซอร์ของโปรแกรม ทำครั้งเดียว
3. **Discord** (ถ้าต้องการ): Follow ห้องประกาศเข้าเซิร์ฟเวอร์ของคุณ แล้วใส่ Bot token กับ Channel ID

## ประจำเดือน

1. เลือกรอบ (◀ ▶) แล้วกด **ดึงคลิปทั้งหมด**
2. เอาคลิป UGC ออก ตรวจว่า Shorts / Long-Form ถูกต้อง
3. กด **ดึงจาก Discord** แล้วกด **เปิดฟอร์มและกรอกให้**
4. ตรวจในเบราว์เซอร์แล้วกด **Submit**

## ข้อมูลเก็บที่ไหน

การตั้งค่าและรายการคลิปของแต่ละรอบอยู่ที่ `%APPDATA%\OHVideoSubmitter` อัปเดตโปรแกรมแล้วค่าไม่หาย

## รันจากซอร์สโค้ด

ต้องมี Python 3.10+ แล้วดับเบิลคลิก `Run Video Submitter.bat`

## License

MIT
