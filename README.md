# 4-axis SÖVE · 4 eksenli sıcak tel CNC

> **STL ile iş planlama** • [Söve CAM kılavuzu](sove/tek_kule/CAM.md) · [Windows başlatıcısı](Sove-CAM.cmd). Her geçiş için ayrı XZUW ve XZ önizlemesi oluşturur.

> **V1C tek kule saha dalı** • Windows’ta [Tek-Kule.cmd](Tek-Kule.cmd) ile başlayın. [Kurulum ve kontrol sırası](sove/tek_kule/README.md). Aşağıdaki dört eksenli panel ana makineye aittir. Tek kulede yalnız yeni paneli kullanın.

Eski bir 3D yazıcının kartı (**MKS GEN L V1.0**, ATmega2560) önce Marlin ile incelendi, sonra
**GRBL (grbl-Mega-5X)** ile 4 bağımsız eksenli bir **sıcak tel köpük kesiciye (SÖVE)** dönüştürüldü.

| Eksen | G-code | Sürücü yuvası | Stopper |
|---|---|---|---|
| X1 (1. kule yatay) | `X` | Y | D2 (NC) |
| Z1 (1. kule dikey) | `Z` | E0 | D15 |
| X2 (2. kule yatay) | `U` | X | D3 |
| Z2 (2. kule dikey) | `W` | Z | D14 |

Sıcak tel: kartın `HB` (D8) MOSFET çıkışı, `M3 S0..100` = %0–100 PWM.

## İçerik

| Klasör / dosya | Ne |
|---|---|
| [`sove/README.md`](sove/README.md) | **Ana belge**: donanım, firmware, ayarlar, panel komutları, yapılacaklar |
| `sove/firmware/` | grbl-Mega-5X 1.2i + SÖVE değişiklikleri (`SOVE_*.diff`), derlenmiş `grbl.hex` |
| `sove/grbl_ayarlar.txt` | GRBL `$` ayarları (4 eksen) |
| `sove/panel/` | Tarayıcıdan kontrol paneli (Python + HTML): Türkçe komutlar, jog, tel gücü, G-code çalıştırma |
| `sove/stopper_test/` | Limit anahtarlarını tek tek tanıtan test firmware'i + sıralı tanıtma betiği |
| `sove/gcode/` | G-code üreteçleri — `koni.py`: kesik koni (burun konisi) kesimi |
| [`MARLIN_KOMUTLAR.md`](MARLIN_KOMUTLAR.md), `NOTLAR.txt`, `betikler/` | Marlin dönemi: cihaz bilgisi, ölçümler, test betikleri |

## Hızlı başlangıç

```bash
pip install pyserial
sove/panel_baslat.sh            # http://127.0.0.1:8765
```

Firmware'i derlemek/yüklemek için `avr-gcc`, `avr-libc` ve `avrdude` gerekir
(`sudo apt install gcc-avr avr-libc avrdude` ya da `sove/README.md`'deki root gerektirmeyen yol).

## Depoda olmayanlar

- `sove/araclar/` — AVR araç zinciri (Ubuntu paketlerinden açılmış, 153 MB)
- `sove/indirilen/` — dokunulmamış grbl-Mega-5X kopyası: <https://github.com/fra589/grbl-Mega-5X> (commit `baaa1be`).
  `SOVE_*.diff` dosyaları bu kopyaya göredir.
- Eski Marlin flash/EEPROM dökümleri (yalnız yerel yedek)

## Lisans

- Panel, betikler, stopper testi, G-code üreteçleri ve belgeler: **MIT** ([`LICENSE`](LICENSE)) —
  serbestçe kullanılabilir, değiştirilebilir, dağıtılabilir.
- `sove/firmware/`: Grbl / grbl-Mega-5X'ten türetilmiştir, **GPLv3** ([`sove/firmware/COPYING`](sove/firmware/COPYING)).
