# SÖVE makinesi — sıcak tel CNC (MKS GEN L V1.0 + GRBL)

2026-11-22 · eski 3D yazıcının kartı (Marlin) → kartezyen sıcak tel kesici (GRBL).
Cihaz geçmişi ve Marlin dönemi: `../MARLIN_KOMUTLAR.md`.

## Hızlı başlangıç

```bash
sove/panel_baslat.sh        # tarayıcıda http://127.0.0.1:8765 açılır
```
Panel kapatılınca tele `M5` (kapat) gönderilir. **ESC tuşu = acil durdur.**
Kartı panel açıkken söküp takabilirsiniz: panel CH340'ı USB kimliğinden (`1a86:7523`) bulur
(ttyUSB0/ttyUSB1 fark etmez) ve kendiliğinden yeniden bağlanır. Yeniden bağlanınca kart resetlenir,
**konum 0 kabul edilir.**

⚠ Panel portu açınca kartı DTR ile resetler ve `Grbl` açılış satırını görene kadar karta HİÇBİR ŞEY
göndermez — Mega bootloader'ı açılışta bayt alırsa GRBL'i başlatmadan bekliyor (22.11'de panel bu
yüzden kartı bootloader'da kilitli bıraktı).

Eksen adları: **x1 x2 z1 z2** · numarasız **x** / **z** = iki eksen birlikte (X1+X2 / Z1+Z2).

| Yazın | Ne olur |
|---|---|
| `x1 0` · `X1'i 0'a götür` | yalnız X1 → 0 cm (mutlak) |
| `z2 yi 10 yap` · `z2 10` | yalnız Z2 → 10 cm |
| `x 10` · `z 5` | **iki X** (X1+X2) → 10 cm · iki Z → 5 cm |
| `x 5 z 12.5` | dört eksen birlikte |
| `x1 +2` · `z -1` | **işaretli = göreli**: X1 2 cm ileri / iki Z 1 cm geri |
| `x 30 mm` | birim mm |
| `z1 2 cm ilerle` | göreli (ilerle/kaydır/daha) |
| `sıfırla` · `sıfırla x1` · `z sıfırla` · `burası sıfır` | bulunulan yer = iş sıfırı |
| `başa dön` | dört eksen 0'a |
| `dur` / `devam` / `acil` | bekle / sürdür / anında kes + tel kapat |
| `tel aç 60` · `tel kapat` | sıcak tel %60 / kapalı |
| `hız 800` | hareket hızı mm/dk |
| `kilit aç` | `$X` (alarm kilidi) |
| `home` | `$H` (homing açıksa) |
| `G1 X10 U10 F300`, `$$`, `M5`… | doğrudan GRBL'e — G-code'da **X = X1, U = X2, Z = Z1, W = Z2** |

Panelde her eksenin kendi satırı (Git / jog / 0 yap) ve iki eksenli **X1+X2**, **Z1+Z2** satırları var.
Eski 3 eksenli panel: `panel/yedek_3eksen/`.

Konumlar **iş koordinatı**dır (G54); kart açıldığında makine konumu 0 kabul edilir.

## Donanım (şu anki bağlantı — 2026-12-11, 4 bağımsız eksen)

| Eksen | G-code harfi | GRBL no (`$10x`) | Sürücü yuvası | Stopper (soket) | Tip |
|---|---|---|---|---|---|
| X1 | `X` | 0 | **Y** | D2 (X-max) | NC |
| Z1 | `Z` | 1 | **E0** | D15 (Y-max) | NO |
| X2 | `U` | 2 | **X** | D3 (X-min) | NO |
| Z2 | `W` | 3 | **Z** | D14 (Y-min) | NO |

- Stopper eşlemesi `stopper_test/stopper_tani.py` ile ölçüldü → `stopper_test/stoppers.json`.
  Yeniden ölçmek için karta `stopper_test/stopper_test.hex` yüklenir (motor sürmez), sonra GRBL geri yüklenir.
- GRBL'de her stopper eksenin "min" pinidir; "max" pinleri boş yedek: X1→D18 (Z-min soketi), Z1→D19
  (Z-max soketi), X2→D42, Z2→D40. ⚠ Z soketlerine anahtar takılırsa X1/Z1'in ikinci limiti olur.
- `U` X'e, `W` Z'ye paralel ikinci eksendir: `G1 X10 U10` iki X'i birlikte, `G1 X10` yalnız X1'i sürer.
- **Sıcak tel çıkışı: D8 = kartın `HB` (tabla) MOSFET'i**, PWM ~1,9 kHz, `M3 S0..100` = %0–100.
  ⚠ Çıkış voltajı kartın ana besleme voltajıdır (12/24 V). Telin direnci akımı sınırlamalı:
  akım = V / R_tel; tabla çıkışının ve sigortanın akım sınırını aşmayın. Gücü `S` ile düşürün.
- Eksenler kartezyen (CoreXY DEĞİL) — X komutu yalnız X'i oynatır (22.11'de jog ile sınandı).

## Firmware

- ⚠ EEPROM düzeltmesi (`settings.h`, `SOVE_settings.diff`): `EEPROM_ADDR_BUILD_INFO` 942 → **1300**. Taban
  kodda derleme bilgisi başlangıç satırlarıyla (768–1281) çakışıyordu; her `$I` iki satırı bozuyor ve açılışta
  `>:error:7` veriyordu (2026-12-11 bulundu).
- Taban: **grbl-Mega-5X 1.2i** (`indirilen/grbl-Mega-5X`, commit `baaa1be`, 2026-05-21) — dokunulmamış kopya.
- Çalışan kopya: `firmware/` · değişiklikler `firmware/SOVE_config.diff` ve `firmware/SOVE_cpu_map.diff`:
  - `config.h`: `N_AXIS 4`, `N_AXIS_LINEAR 4`, eksen adları `X Z U W`, `HOMING_FORCE_SET_ORIGIN`,
    `INVERT_MIN_LIMIT_PIN_MASK = (1<<AXIS_1)` (yalnız X1 NC; `$5` kullanılmıyor: o, boştaki uçları da
    "basılı" gösterir)
  - `cpu_map.h`: RAMPS bloğunun sonunda "SOVE" bölümü — sürücü ve stopper pinleri yukarıdaki tabloya göre
  - 3 eksenli eski kopya: `firmware/yedek_3eksen/` (config.h, cpu_map.h, grbl_ayarlar.txt)
- Derlenmiş: `firmware/grbl.hex` (33,9 KB, 4 eksen) · md5 `6a4215e42f94334ad352c1d971fc59f1`
- Seri: **115200 baud** (Marlin 250000 idi)

### Derleme ve yükleme (root gerekmez)
Araçlar Ubuntu deposundan `apt download` + `dpkg -x` ile `araclar/avr/` içine açıldı
(gcc-avr 5.4.0, binutils-avr, avr-libc, avrdude 6.3).
```bash
cd sove/firmware                                # depo kökünden
export PATH=$PWD/../araclar/avr/usr/bin:$PATH
make                                            # → grbl.hex
A=$PWD/../araclar/avr
export LD_LIBRARY_PATH=$A/lib/x86_64-linux-gnu:$A/usr/lib/x86_64-linux-gnu
$A/usr/bin/avrdude -C $A/etc/avrdude.conf -p m2560 -c wiring -P /dev/ttyUSB0 -b 115200 -D -U flash:w:grbl.hex:i
```
İlk yüklemeden sonra bir kez: `$RST=*` (EEPROM'daki Marlin verisini temizler), `$N0=` ve `$N1=`
(EEPROM'daki eski/bozuk başlangıç satırlarını temizler), sonra `grbl_ayarlar.txt`.

**Marlin'e geri dönmek:** `-U flash:w:../../marlin119_flash.hex:i` (yerel yedek, depoda yok)

## GRBL ayarları — `grbl_ayarlar.txt`

| Ayar | Değer | Not |
|---|---|---|
| `$100/$101/$102` | 160 / 160 / 400 adım/mm | ⚠ **Marlin dönemi ölçümü — yeni mekanikte cetvelle doğrulanmadı** |
| `$110/$111/$112` | 3000 / 3000 / 600 mm/dk | azami hız |
| `$120/$121/$122` | 200 / 200 / 50 mm/sn² | ivme |
| `$1` | 255 | motorlar boştayken kilitli |
| `$3` | 11 | yön ters: X1 (bit0) + Z1 (bit1) + Z2 (bit3) |
| `$20` / `$21` / `$22` | 0 / 0 / 0 | yazılımsal sınır, donanım limiti, homing **KAPALI** |
| `$23` | 2 | homing yönü: X−, Y+, Z− (açılınca) |
| `$30` / `$31` | 100 / 0 | `S` = yüzde güç |
| `$32` | 0 | lazer modu kapalı → tel G0'da da sıcak kalır |

## Panel — `panel/`

- `sove_panel.py` — Python (stdlib + pyserial). Seri porta bağlanır, saniyede 5 kez `?` ile durum alır,
  komutları "ok" bekleyerek gönderir; `!` `~` `0x85` `0x18` anlık gider. `--lan` ile ağdan erişim.
- `index.html` — tarayıcı arayüzü: 4 eksen (X1 X2 Z1 Z2) cm konum göstergesi, komut kutusu (↑/↓ geçmiş), eksen başına
  Git / jog (±0,1 / 1 / 10 cm) / 0 yap, acil durdur–bekle–devam, tel aç/kapat + güç, hız,
  G-code dosyası çalıştırma (ilerleme çubuğu), günlük.
- Acil durdur = jog iptal + bekle + yumuşak reset (tampon silinir, tel kapanır). Reset sonrası GRBL
  konumu kaybedilmiş sayabilir → gerekirse `kilit aç`.

## Yapılacaklar (sırayla)

1. **Adım/mm doğrulama** — her eksende `x +10` (10 cm) → cetvel; sapma varsa `$100 = 160 × 100 / ölçülen_mm`.
2. **Eksen boyları** → `$130/$131/$132`, sonra yazılımsal sınır `$20=1` (homing gerektirir).
3. **Limit anahtarları** yeni düzende nerede? → maskeler (`config.h`) + `$23`; elle basıp panelde
   "Limit" alanına bak; sonra `$21=1`, `$22=1`, `home`.
4. **Sıcak tel**: D8/HB'ye bağla, düşük güçle (`tel aç 10`) başla, köpükte hız–güç denemesi.
5. Söve profilleri için G-code üretimi (profil çizimi → G-code).
