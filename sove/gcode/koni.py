#!/usr/bin/env python3
"""SÖVE — kesik koni (burun konisi) G-code üreteci · 4 eksen: X=X1 Z=Z1 (1. kule), U=X2 W=Z2 (2. kule).

Geometri (üstten bakış; y = tel boyunca, 1. kule y=0, 2. kule y=tel):
    1. kule ──[ a ]──[ köpük: taban Ø_taban ........ tavan Ø_tavan ]────── 2. kule
Koni ekseni tele paraleldir ve iki kulede de aynı X/Z noktasından geçer (düz koni, eğik değil).
Her kule kendi düzleminde bir daire çizer; yarıçaplar köpük yüzlerindeki çaplardan doğrusal
izdüşümle bulunur:  r(y) = R_taban + (R_tavan - R_taban) · (y - a) / L
Varsayılan: L verilmezse koninin tepe noktası tam 2. kuleye konur → 2. kule KESİM SIRASINDA HİÇ
OYNAMAZ (X2/Z2 sabit), yalnız 1. kule (X1/Z1) daire çizer. L kısa verilirse 2. kule de (gerekirse
ters fazda) daire çizer.

İş sıfırı (programdan ÖNCE panelde "sıfırla"):
  • tel DÜZ (X1=X2, Z1=Z2), koni ekseni yüksekliğinde (= köpük bloğunun orta yüksekliği),
  • köpük bloğunun sol yüzünün `pay` mm dışında; blok +X tarafında durur.
Program sırası: tel aç + ısınma bekleme → giriş (yatay yarık) → tam tur → çıkış (aynı yarıktan)
→ başlangıca dönüş → tel kapat.

Kullanım:  python3 koni.py                       # Ø200 → Ø50, tel 600, a=50  → koni_D200_D50.nc
           python3 koni.py --uzunluk 300 --a 150 # kısa koni (2. kule de daire çizer)
"""
import argparse, math
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description="kesik koni G-code üreteci (SÖVE 4 eksen)")
    ap.add_argument("--tel", type=float, default=600, help="kuleler arası tel boyu, mm")
    ap.add_argument("--taban", type=float, default=200, help="taban çapı (1. kule tarafı), mm")
    ap.add_argument("--tavan", type=float, default=50, help="tavan çapı (2. kule tarafı), mm")
    ap.add_argument("--a", type=float, default=50, help="köpüğün taban yüzü 1. kuleden uzaklık, mm")
    ap.add_argument("--uzunluk", type=float, default=None,
                    help="koni boyu, mm (verilmezse tepe noktası 2. kuleye konur → 2. kule sabit)")
    ap.add_argument("--blok", type=float, default=220, help="köpük bloğunun kesit kenarı (genişlik=yükseklik), mm")
    ap.add_argument("--pay", type=float, default=20, help="başlangıçta telin bloğun sol yüzünden uzaklığı, mm")
    ap.add_argument("--hiz", type=float, default=200, help="kesim hızı (daha hızlı kulede), mm/dk")
    ap.add_argument("--guc", type=int, default=25, help="tel gücü S (yüzde)")
    ap.add_argument("--isinma", type=float, default=5, help="tel açıldıktan sonra bekleme, sn")
    ap.add_argument("--parca", type=int, default=360, help="daire başına doğru parça sayısı")
    ap.add_argument("-o", "--cikti", default=None)
    g = ap.parse_args()

    Rb, Rt, T, a = g.taban / 2, g.tavan / 2, g.tel, g.a
    L = g.uzunluk if g.uzunluk else (T - a) * (1 - Rt / Rb)       # tepe noktası y = T
    if a <= 0 or a + L >= T:
        raise SystemExit(f"Köpük kulelerin arasına sığmıyor: a={a}, a+L={a + L:.1f}, tel={T}")
    r = lambda y: Rb + (Rt - Rb) * (y - a) / L
    r1, r2 = r(0), r(T)                       # kulelerdeki yarıçaplar (r2 < 0 → ters faz)
    Xa = g.pay + g.blok / 2                   # koni ekseninin X'i (iş sıfırına göre)
    if g.blok < g.taban + 10:
        raise SystemExit(f"Blok ({g.blok} mm) taban çapından ({g.taban} mm) en az 10 mm büyük olmalı")

    def nokta(th):                            # açıya göre iki kulenin konumu
        return (Xa + r1 * math.cos(th), r1 * math.sin(th), Xa + r2 * math.cos(th), r2 * math.sin(th))

    f = lambda v: f"{0.0 if abs(v) < 5e-4 else v:.3f}"
    satir = lambda p, F=None: (f"G1 X{f(p[0])} Z{f(p[1])} U{f(p[2])} W{f(p[3])}" + (f" F{F:g}" if F else ""))

    # GRBL F'yi 4 eksenin bileşke yoluna (√(dX²+dZ²+dU²+dW²)) uygular. Telin her noktasının hızı iki
    # kulenin hızları arasında kalır → F'yi, DAHA ÇOK yol alan kule --hiz ile gidecek şekilde ölçekle.
    def F_icin(p, q):
        d1 = math.hypot(q[0] - p[0], q[1] - p[1])
        d2 = math.hypot(q[2] - p[2], q[3] - p[3])
        d = math.dist(p, q)
        return g.hiz * d / max(d1, d2) if max(d1, d2) > 1e-9 else g.hiz

    bas = (0.0, 0.0, 0.0, 0.0)
    giris = nokta(math.pi)
    tur = [nokta(math.pi - 2 * math.pi * i / g.parca) for i in range(g.parca + 1)]   # 180° → -180°, saat yönü

    hiz_taban = g.hiz * (T - a) / T if g.uzunluk is None else None
    out = [
        f"; SÖVE kesik koni — taban Ø{g.taban:g} → tavan Ø{g.tavan:g} mm, koni boyu {L:.1f} mm",
        f"; tel {T:g} mm · köpük taban yüzü 1. kuleden {a:g} mm, tavan yüzü {a + L:.1f} mm · blok ≥ {g.blok:g}×{g.blok:g}×{L + 20:.0f} mm",
        f"; 1. kule (X1/Z1) daire Ø{2 * abs(r1):.1f} · 2. kule (X2/Z2) daire Ø{2 * abs(r2):.1f}"
        + (" (ters faz)" if r2 < -1e-6 else " (SABİT — tepe noktası)" if abs(r2) < 1e-6 else ""),
        f"; koni ekseni X={Xa:g} Z=0 (iş sıfırına göre) · kesim hızı {g.hiz:g} mm/dk (hızlı kulede) · tel S{g.guc}",
        "; İŞ SIFIRI: tel düz, koni ekseni yüksekliğinde, bloğun sol yüzünden "
        f"{g.pay:g} mm dışarıda; blok +X tarafında. Önce panelde 'sıfırla'.",
        f"; Eksen aralıkları: X1 {min(p[0] for p in tur + [bas]):.1f}..{max(p[0] for p in tur):.1f}  "
        f"Z1 {(-abs(r1) or 0.0):.1f}..{abs(r1):.1f}  X2 {min(p[2] for p in tur + [bas]):.1f}..{max(p[2] for p in tur):.1f}  "
        f"Z2 {(-abs(r2) or 0.0):.1f}..{abs(r2):.1f} mm",
        "G21 G90 G94",
        satir(bas, g.hiz),
        f"M3 S{g.guc}",
        f"G4 P{g.isinma:g}",
        "; giriş: yatay yarık, koni yüzeyindeki başlangıç noktasına",
        satir(giris, round(F_icin(bas, giris), 1)),
        "; tam tur",
    ]
    onceki = giris
    for p in tur[1:]:
        out.append(satir(p, round(F_icin(onceki, p), 1)))
        onceki = p
    out += [
        "; çıkış: aynı yarıktan başlangıca",
        satir(bas, round(F_icin(onceki, bas), 1)),
        "M5",
        "; bitti",
    ]
    yol = Path(g.cikti) if g.cikti else Path(__file__).with_name(f"koni_D{g.taban:g}_D{g.tavan:g}.nc")
    yol.write_text("\n".join(out) + "\n")
    print("\n".join(out[:6]))
    if hiz_taban:
        print(f"; köpükteki kesim hızı: taban yüzünde ~{hiz_taban:.0f}, tavan yüzünde ~{g.hiz * (T - a - L) / T:.0f} mm/dk")
    print(f"→ {yol}  ({len(out)} satır)")


if __name__ == "__main__":
    main()
