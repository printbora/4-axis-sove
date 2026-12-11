#!/usr/bin/env python3
"""SÖVE — stopper tanıtma döngüsü (kartta stopper_test.hex yüklü olmalı).

Sırayla her stopper için "bas" der, basılan pini kendisi bulur (klavye gerekmez),
NC/NO tipini ham seviyeden çıkarır, "bırak" der ve sıradakine geçer. Sonuç stoppers.json'a yazılır,
ardından canlı kontrol döngüsü başlar (Ctrl+C ile çık).

Kullanım:  python3 stopper_tani.py                 # sıra: Z1 Z2 X1 X2
           python3 stopper_tani.py X1 X2 Z1 Z2     # başka sıra / ad
           python3 stopper_tani.py --port /dev/ttyUSB1
"""
import argparse, json, sys, time
from datetime import datetime
from pathlib import Path
import serial, serial.tools.list_ports

PINLER = ["D3", "D2", "D14", "D15", "D18", "D19"]
KONNEKTOR = {"D3": "X-min", "D2": "X-max", "D14": "Y-min", "D15": "Y-max", "D18": "Z-min", "D19": "Z-max"}
KARARLI = 0.30   # sn: bir durumun geçerli sayılması için kesintisiz sürmesi gereken süre
CIKTI = Path(__file__).with_name("stoppers.json")


def port_bul(istenen):
    if istenen != "auto":
        return istenen
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x1A86 and p.pid == 0x7523:
            return p.device
    sys.exit("CH340 (1a86:7523) bulunamadı — kart takılı mı?")


class Kart:
    def __init__(self, yol):
        self.s = serial.Serial(yol, 115200, timeout=0.2)
        self.s.dtr = False; time.sleep(0.2); self.s.dtr = True    # reset; karta HİÇ bayt gönderilmez
        self.tampon = b""
        t0 = time.time()
        while self.oku() is None:
            if time.time() - t0 > 6:
                sys.exit("Kart 'S ...' satırı göndermiyor — stopper_test.hex yüklü mü? (GRBL yüklüyse panel açık olabilir)")

    def oku(self):
        """En son tam 'S' satırını döndürür: (d3, d2, d14, d15, d18, d19) ya da None."""
        self.tampon += self.s.read(self.s.in_waiting or 1)
        *satirlar, self.tampon = self.tampon.split(b"\n")
        son = None
        for sat in satirlar:
            p = sat.decode(errors="replace").split()
            if len(p) == 7 and p[0] == "S" and all(x in "01" for x in p[1:]):
                son = tuple(int(x) for x in p[1:])
        return son

    def kararli_bekle(self, kosul, zaman_asimi=None):
        """kosul(durum) KARARLI sn boyunca doğru kalana dek bekler; o durumu döndürür."""
        ilk, aday, t0 = None, None, time.time()
        while True:
            d = self.oku()
            if d is not None:
                if kosul(d):
                    if d != aday:
                        aday, ilk = d, time.time()
                    elif time.time() - ilk >= KARARLI:
                        return d
                else:
                    aday = None
            if zaman_asimi and time.time() - t0 > zaman_asimi:
                return None


def fark(d, taban):
    return [i for i in range(6) if d[i] != taban[i]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("adlar", nargs="*", default=["Z1", "Z2", "X1", "X2"])
    ap.add_argument("--port", default="auto")
    a = ap.parse_args()

    yol = port_bul(a.port)
    print(f"Kart: {yol} — stopper_test firmware'i yanıt veriyor.\n")
    k = Kart(yol)

    print("Hiçbir stopper'a DOKUNMAYIN — boştaki durum ölçülüyor…")
    taban = k.kararli_bekle(lambda d: True)
    time.sleep(1.0)
    taban2 = k.kararli_bekle(lambda d: True)
    if taban2 != taban:
        print("⚠ Boştaki durum değişti, kablo temassız olabilir. Yeniden ölçülüyor…")
        taban = k.kararli_bekle(lambda d: True)
    print("  boşta: " + "  ".join(f"{p}({KONNEKTOR[p]})={v}" for p, v in zip(PINLER, taban)))
    print("  (1 = boş pin ya da NO anahtar · 0 = takılı NC anahtar)\n")

    sonuc = {}
    for ad in a.adlar:
        while True:
            print(f"▶ {ad} stopper'ına BASIN ve basılı tutun…", flush=True)
            d = k.kararli_bekle(lambda d: len(fark(d, taban)) >= 1)
            degisen = fark(d, taban)
            if len(degisen) > 1:
                print(f"  ⚠ Aynı anda {len(degisen)} pin değişti ({', '.join(PINLER[i] for i in degisen)}) — tek stopper'a basın.")
            else:
                i = degisen[0]
                pin = PINLER[i]
                eski = next((n for n, v in sonuc.items() if v["pin"] == pin), None)
                if eski:
                    print(f"  ⚠ Bu {pin}, zaten {eski} olarak kaydedildi — {ad} için başka stopper'a basın.")
                else:
                    tip = "NO" if taban[i] == 1 else "NC"
                    sonuc[ad] = {"pin": pin, "konnektor": KONNEKTOR[pin], "tip": tip,
                                 "bosta": taban[i], "basili": d[i]}
                    print(f"  ✓ {ad} = {pin} ({KONNEKTOR[pin]} soketi), {tip} anahtar")
            print("  bırakın…", flush=True)
            k.kararli_bekle(lambda d: d == taban)
            if ad in sonuc:
                print()
                break

    kayit = {"tarih": datetime.now().isoformat(timespec="seconds"), "bosta": dict(zip(PINLER, taban)),
             "stopperlar": sonuc}
    CIKTI.write_text(json.dumps(kayit, ensure_ascii=False, indent=2) + "\n")
    print("Özet:")
    for ad, v in sonuc.items():
        print(f"  {ad:<4} → {v['pin']:<4} {v['konnektor']:<6} {v['tip']}")
    print(f"Kaydedildi: {CIKTI}\n")

    print("Canlı kontrol — sırayla basıp doğrulayın (Ctrl+C ile çıkış):")
    try:
        onceki = None
        while True:
            d = k.oku()
            if d is None or d == onceki:
                continue
            onceki = d
            durum = "   ".join(f"{ad}:{'BASILI' if d[PINLER.index(v['pin'])] == v['basili'] else 'serbest'}"
                               for ad, v in sonuc.items())
            yabanci = [PINLER[i] for i in fark(d, taban) if PINLER[i] not in {v['pin'] for v in sonuc.values()}]
            print("\r" + durum + (f"   ⚠ tanımsız pin: {','.join(yabanci)}" if yabanci else "") + " " * 10,
                  end="", flush=True)
    except KeyboardInterrupt:
        print("\nÇıkıldı.")


if __name__ == "__main__":
    main()
