# Eski 3D yazıcı (Marlin dönemi) — MKS GEN L V1.0 · cihaz bilgisi ve kullanılan komutlar

Tarih: 2026-11-20 · Bağlantı: USB (`/dev/ttyUSB0`)

---

## 1. Cihaz bilgisi

| Özellik | Değer | Nasıl öğrenildi |
|---|---|---|
| Kart | MKS GEN L V1.0 (ATmega2560) | kullanıcı |
| USB-seri çipi | CH340 — `1a86:7523` (QinHeng) | `lsusb` |
| Seri port | `/dev/ttyUSB0`, **250000 baud** (115200'de çöp gelir) | açılış mesajı |
| Firmware | **Marlin 1.1.9** (Github), derleme **27 Oca 2020**, "Last Updated 2018-08-01" | `M115` / açılış |
| Ekstrüder sayısı | 1 | `M115` |
| UUID | `cede2a2f-41a2-4748-9b12-c55c62f367ff` | `M115` |
| EEPROM | açık, ayar sürümü **V55** (763 bayt, crc 65255) | açılış |
| Kinematik | **CoreXY** (X ve Y'yi A ve B motorları birlikte sürer) | `M114` `Count A/B` |
| Eksen sınırları (yazılımsal) | X 0–310 · Y 0–310 · Z 0–360 mm | `M211` |
| Uç durdurucular | `x_min` · `y_max` · `z_min` — üçü de elle basılarak doğrulandı | `M119` |
| Home konumu | **X0 · Y310 · Z0** (G28 önce Z'yi 5 mm kaldırır) | `G28` + `M114` |
| Adım/mm | X **160** · Y **160** · Z **400** · E bilinmiyor | `M114` sayacıyla ölçüldü |
| X ölçeği | 50 mm komut = **50 mm** fiziksel (cetvelle doğrulandı) | ölçüm |
| Tabla ortası | ≈ **X105**, Y **255'in biraz önü** (tam ölçülmedi) | gözlem |
| Nozul / tabla sıcaklığı | 23,5 °C / 23,3 °C (ısıtma yapılmadı) | `M105` |
| Soğuk ekstrüzyon koruması | açık, min **170 °C** | `M302` |
| Kapsamlar | `AUTOREPORT_TEMP`, `PRINT_JOB`, `LEVELING_DATA`, `THERMAL_PROTECTION` açık · `Z_PROBE`, `AUTOLEVEL`, `EMERGENCY_PARSER` kapalı | `M115` |

### Firmware'de OLMAYAN komutlar
`M280` (servo) · `M43` (pin hata ayıklama) · `M503` (ayarları yazdır) → hepsi `Unknown command`.
`M92` (parametresiz) değer yazdırmıyor.

### ⚠ Dikkat edilecekler
- **Tabla, koordinat aralığına ortalı değil.** X ortası 155 değil ≈105; X310 sınırı tablanın ~10 cm dışında
  kalıyor. Firmware başka bir makinenin ayarlarıyla gelmiş olabilir → yazılımsal sınırlar tablayı korumaz.
- **Acil durdurma yok.** `EMERGENCY_PARSER` kapalı olduğu için `M112` hareket bitmeden işlenmez.
  Tehlikede **kartın gücünü kes**.
- **Motorlar USB'den beslenmez.** Karta 12–24 V güç bağlı olmalı; yoksa firmware sayacı ilerler ama motor dönmez.
- **10 adım gözle görülmez.** 160 adım/mm'de 10 adım = 0,0625 mm (~0,56° mil). Test için ≥ 2 mm kullan.
- **Port açılınca kart reset atar** (DTR) ve home bilgisi kaybolur → önce `stty -F /dev/ttyUSB0 -hupcl`
  (kalıcı değil; USB yeniden takılınca tekrar ver).

---

## 2. Bağlantıyı hazırlama

### brltty sorunu (bir kez yapıldı)
brltty, CH340'ı Braille cihazı sanıp portu kapıyordu (`ttyUSB0` bir saniyede kayboluyordu):
```
usb 3-8: usbfs: interface 0 claimed by ch341 while 'brltty' sets config #1
ch341-uart ttyUSB0: ch341-uart converter now disconnected from ttyUSB0
```
Çözüm (ayrı terminalde, sudo şifre ister):
```bash
sudo apt remove -y brltty
# sonra USB kablosunu çıkarıp tak
```

### Her bağlantıda
```bash
ls -l /dev/ttyUSB0                 # port var mı (grup: dialout)
stty -F /dev/ttyUSB0 -hupcl        # port açılınca kart reset atmasın
```

---

## 3. Yedekleme (avrdude)

avrdude sistemde kurulu değildi; root olmadan indirip açıldı:
```bash
D=~/avr && mkdir -p $D && cd $D
apt download avrdude libftdi1 libhidapi-libusb0 libusb-0.1-4
for d in *.deb; do dpkg -x $d root; done
export LD_LIBRARY_PATH=$D/root/lib/x86_64-linux-gnu:$D/root/usr/lib/x86_64-linux-gnu
AVR="$D/root/usr/bin/avrdude -C $D/root/etc/avrdude.conf -p m2560 -c wiring -P /dev/ttyUSB0 -b 115200 -D"
```

Okuma (karta bir şey yazmaz):
```bash
$AVR -U flash:r:marlin119_flash.hex:i      # ~31 sn
$AVR -U eeprom:r:marlin119_eeprom.hex:i
```

| Dosya | Boyut | md5 | Durum |
|---|---|---|---|
| `marlin119_flash.hex` | 620.900 B | `bd92b05b3d0db734fa4894317d6b2e74` | ✅ sağlam ("Marlin 1.1.9", "Jan 27 2020" içinde) |
| `marlin119_eeprom.hex` | 9.740 B | `ae8bd23d5b536c449c2c3419a14faa64` | ⚠ güvenilmez — `V55` başlığı 100. bayt yerine 52.'de; bootloader okuması kaymış görünüyor |

Geri yükleme (Marlin'i geri koymak için):
```bash
$AVR -U flash:w:marlin119_flash.hex:i
```

---

## 4. Sorgu komutları (hiçbir şey hareket etmez)

| Komut | Ne yapar | Bu cihazdaki cevap |
|---|---|---|
| `M115` | firmware bilgisi | Marlin 1.1.9 |
| `M211` | yazılımsal sınırlar | `Min: X0 Y0 Z0  Max: X310 Y310 Z360` |
| `M114` | konum + motor sayaçları | `X:.. Y:.. Z:.. E:.. Count A:.. B:.. Z:..` |
| `M119` | uç durdurucu durumu | `x_min / y_max / z_min: open | TRIGGERED` |
| `M105` | sıcaklıklar | `T:23.48 /0.00 B:23.32 /0.00` |
| `M302` | soğuk ekstrüzyon durumu | `Cold extrudes are disabled (min temp 170C)` |
| `M280 P0` | servo açısı | `Unknown command` |

**CoreXY sayaç hesabı:** `A = (X + Y) · 160`, `B = (X − Y) · 160`, `Z = Z · 400`.
Örnek: X155 Y155 → A 49600, B 0.

---

## 5. Hareket komutları (sırasıyla yapılanlar)

### 5.1 Adım testi — 10 adım (her eksen tek tek)
```gcode
G91                 ; göreli mod
G1 X0.0625 F300     ; X +10 adım   (Y için Y0.0625, Z için Z0.025)
M400                ; hareket bitsin
G1 X-0.0625 F300    ; geri
G90                 ; mutlak mod
```
Sonuç: sayaçlar doğru (X: A+10 B+10 · Y: A+10 B−10 · Z: +10) ama hareket gözle görülmedi.

### 5.2 Adım testi — 2 mm (her eksen tek tek) ✅ gözle doğrulandı
```gcode
G91
G1 X2 F600     ; X: A +320, B +320
G1 X-2 F600
G1 Y2 F600     ; Y: A +320, B −320
G1 Y-2 F600
G1 Z2 F600     ; Z: +800
G1 Z-2 F600
G90
```

### 5.3 Uç durdurucu kontrolü
Bir döngüde `M119` gönderilir, bu sırada her durdurucuya elle basılır →
üçünün de `open → TRIGGERED → open` geçişi görüldü.

### 5.4 Home ✅
```gcode
G28 X     ; 3,6 sn  → X0
G28 Y     ; 4,8 sn  → Y310 (durdurucu arkada)
G28 Z     ; 39,4 sn → Z0   (önce Z +5 mm kalkar)
```

### 5.5 Ortaya gitme
```gcode
G90
G1 Z10 F300            ; önce nozulu kaldır (tablayı çizmesin)
G1 X155 Y155 F3000     ; koordinat ortası → tablanın ortası DEĞİL çıktı
```

### 5.6 Ölçek ölçümü ve gerçek orta
```gcode
G1 X105 F1200          ; X 50 mm geri → cetvelde 50 mm ✅ (ölçek doğru)
G1 Y105 F1200          ; Y 50 mm      → kafa "orta önde", ortaya ~15 cm
G1 X105 Y255 F1800     ; tahmini orta → kullanıcı: "biraz geride"
```

### 5.7 Ekstrüder (filamansız, soğuk) ✅ gözle doğrulandı
```gcode
M302 P1         ; soğuk ekstrüzyon korumasını kapat (sadece RAM)
M83             ; ekstrüder göreli mod
G1 E10 F300     ; 10 mm ileri
G1 E-10 F300    ; 10 mm geri
M302 P0         ; korumayı geri aç
```
⚠ **Filaman takılıysa soğukken ileri itme** — ekstrüder sıkışır. Önce `M104 S200` + `M109 S200` ile ısıt.

### Son durum
Kart **X105 Y255 Z10 E0**'da bekliyor, home bilgisi duruyor, soğuk ekstrüzyon koruması açık.

---

## 6. Betikler — `betikler/`

| Dosya | Kullanım |
|---|---|
| `tek_eksen.py` | `python3 tek_eksen.py X 2` → ekseni 2 mm ileri, 2 sn bekle, geri (mm verilmezse 10 adım) |
| `home.py` | `python3 home.py X Y Z` → eksenleri sırayla home eder, her birinden sonra konum + durdurucu |
| `ihex.py` | Intel HEX okuyucu (yedeklerin içini incelemek için) |

Hepsi `pyserial` kullanır, `/dev/ttyUSB0` @ 250000. Python'dan tek komut göndermek için asgari kalıp:
```python
import serial, time, re
s = serial.Serial('/dev/ttyUSB0', 250000, timeout=0.3); time.sleep(1.5); s.read(8192)
def g(c):
    s.write((c + "\n").encode()); out = ""; t0 = time.time()
    while time.time() - t0 < 120:
        out += s.read(4096).decode(errors='replace')
        if re.search(r'(^|\n)ok', out): break
    return out.strip()
print(g("M114"))
```

---

## 7. Açık işler
- Tablanın gerçek kenar koordinatlarını ölç → yazılımsal sınırları/ortayı düzelt.
- Ekstrüder adım/mm (filamanla 100 mm ölçümü).
- Servo istenirse: bu Marlin'de `M280` yok → yeni firmware gerekir (yedek hazır).

### 5.8 Motorları serbest bırakma
```gcode
M84      ; tüm step motorların akımını kes (elle oynatılabilir)
```
⚠ Sonrasında kafa/tabla elle oynatılırsa home bilgisi geçersiz olur → tekrar `G28`.

---

## 8. 2026-11-22 — G28 kilitlenmesi

| Deneme | Başta z_min | Sonuç |
|---|---|---|
| 1 (`G28 X`) | open | ~4 sn sonra `Error:Printer halted. kill() called!` |
| 2 (`G28 X`) | TRIGGERED | ~4,2 sn sonra aynı kilit |
| 3 (`G28`)   | open | ✅ 11,4 sn → X0 Y310 Z0, üç durdurucu TRIGGERED |

- Kilitten önce **neden satırı yok** (sıcaklık hatası olsa `MINTEMP`/`Thermal Runaway` yazardı). LCD panel yok.
- Nozul 22,2–22,7 °C sabit; **tabla `B:-15.00` sabit = termistör kopuk/gevşek** (20.11'de 23,3 °C idi).
- Kilitli kart hiçbir komuta cevap vermez; çıkış = reset. USB'den reset:
  ```python
  s = serial.Serial('/dev/ttyUSB0', 250000); s.dtr = False; time.sleep(0.2); s.dtr = True; time.sleep(3)
  ```
- Homing'i canlı izleme: `M155 S1` (her saniye sıcaklık) + çıktıyı satır satır, `python3 -u` ile yazdır.

---

## 9. 2026-11-22 — SÖVE makinesine dönüşüm (GRBL)
Kart artık **Marlin değil, grbl-Mega-5X 1.2i** (115200 baud), kartezyen X/Y + çift motorlu Z, sıcak tel D8.
Bu belgedeki Marlin komutları (M114, G28, M302…) **artık geçerli değil**. Ayrıntı: `sove/README.md`.
