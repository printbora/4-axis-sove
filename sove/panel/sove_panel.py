#!/usr/bin/env python3
"""SÖVE makinesi kontrol paneli — GRBL (grbl-Mega-5X) ile USB üzerinden.

Çalıştırma:   python3 sove_panel.py            (tarayıcıda http://127.0.0.1:8765 açılır)
Seçenekler:   --port auto (varsayılan; ya da /dev/ttyUSB0)  --baud 115200  --http 8765  --lan (aynı ağdaki tablet/telefon için)

Makinede 4 bağımsız eksen var (GRBL harfi → panel adı): X → X1, Z → Z1, U → X2, W → Z2.

Komut kutusu (cm cinsinden, büyük/küçük harf ve Türkçe ek fark etmez):
  x1 0           → yalnız X1'i 0 cm'ye götür (mutlak)
  z2 yi 10 yap   → yalnız Z2'yi 10 cm'ye götür
  x 10           → numarasız = İKİ X birlikte (X1 ve X2 → 10 cm); "z 5" iki Z birlikte
  x 5 z 12.5     → eksenleri birlikte götür
  x1 +2 / z -1   → işaretli sayı = GÖRELİ hareket (2 cm ileri / 1 cm geri)
  x 30 mm        → birim mm olarak da verilebilir
  sıfırla / sıfırla x1 / sıfırla z   → bulunulan yeri 0 kabul et (iş sıfırı)
  başa dön       → dört eksen 0'a
  home           → $H (homing açıksa)
  dur / devam / acil   → bekle / sürdür / anında durdur + teli kapat
  tel aç 60 / tel kapat → sıcak tel %60 / kapalı
  hız 1500       → hareket hızı (mm/dk)
  kilit aç       → $X (alarm kilidini kaldır)
  G1 X10 U10 F300, $$, M5 ...  → doğrudan GRBL'e gider (G-code'da X yalnız X1'dir; X2 = U, Z2 = W)
"""
import argparse, json, os, queue, re, threading, time, webbrowser
from collections import deque
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import serial
from serial.tools import list_ports

KLASOR = os.path.dirname(os.path.abspath(__file__))
# GRBL eksen sırası (firmware: AXS:4:XZUW) ve paneldeki adları
EKSENLER = "XZUW"
ETIKET = {"X": "X1", "Z": "Z1", "U": "X2", "W": "Z2"}
N = len(EKSENLER)
# Türkçe komutta eksen adı → GRBL harfleri ("x" = iki X birlikte)
KOMUT_EKSEN = {"x1": "X", "x2": "U", "z1": "Z", "z2": "W", "x": "XU", "z": "ZW"}


# ───────────────────────────── GRBL bağlantısı ─────────────────────────────
class Grbl:
    def __init__(self, port, baud):
        self.port, self.baud = port, baud
        self.ser = None
        self.hazir = False         # GRBL açılış mesajı görüldü mü
        self.reset_zamani = 0.0
        self.yaz_kilit = threading.Lock()      # seri porta yazma
        self.komut_kilit = threading.Lock()    # bir seferde tek komut-cevap
        self.ack = queue.Queue()
        self.log = deque(maxlen=400)
        self.log_no = 0
        self.durum = {"bagli": False, "hal": "Bağlı değil", "mpos": [0.0] * N, "wco": [0.0] * N,
                      "fs": [0, 0], "pn": "", "ov": [100, 100, 100], "a": "", "son_hata": ""}
        self.hiz = 1500.0          # mm/dk, panelden değişir
        self.tel_guc = 50          # % (S değeri)
        self.is_ = {"aktif": False, "ad": "", "toplam": 0, "gonderilen": 0, "iptal": False, "sonuc": ""}
        self.is_satirlar = []

    # --- günlük
    def yaz_log(self, yon, metin):
        self.log_no += 1
        self.log.append({"no": self.log_no, "t": time.strftime("%H:%M:%S"), "yon": yon, "m": metin})

    # --- bağlantı (kopunca kendiliğinden yeniden bağlanır)
    def baglan(self):
        threading.Thread(target=self._baglanti_dongusu, daemon=True).start()
        threading.Thread(target=self._sorgulayici, daemon=True).start()

    def _port_bul(self):
        """--port auto ise CH340'ı (1a86:7523) USB kimliğinden bulur; ttyUSB0/1 fark etmez."""
        if self.port != "auto":
            return self.port if os.path.exists(self.port) else None
        for p in list_ports.comports():
            if p.vid == 0x1A86 and p.pid == 0x7523:
                return p.device
        return None

    def _koptu(self, neden):
        with self.yaz_kilit:
            s, self.ser = self.ser, None
        if s:
            try:
                s.close()          # eski portu hemen bırak → kart geri takılınca aynı adı alabilsin
            except Exception:
                pass
        if self.durum["bagli"]:
            self.yaz_log("!", f"Kart bağlantısı koptu ({neden}) — yeniden bağlanmayı bekliyorum")
        self.durum.update(bagli=False, hal="Bağlı değil", son_hata="Kart bağlı değil — USB'yi takın")
        if self.is_["aktif"]:
            self.is_["iptal"] = True
        self.ack.put("error: bağlantı koptu")   # cevap bekleyen komutu uyandır

    def _baglanti_dongusu(self):
        ilk = True
        while True:
            yol = self._port_bul()
            if not yol:
                if ilk:
                    self.yaz_log("!", "Kart bulunamadı — USB takılınca kendiliğinden bağlanacak")
                    self.durum.update(bagli=False, hal="Bağlı değil", son_hata="Kart bağlı değil — USB'yi takın")
                    ilk = False
                time.sleep(1.0)
                continue
            try:
                s = serial.Serial(yol, self.baud, timeout=0.1)
            except Exception as e:
                if ilk:
                    self.yaz_log("!", f"{yol} açılamadı: {e}")
                    ilk = False
                time.sleep(1.0)
                continue
            self.hazir = False
            with self.yaz_kilit:
                self.ser = s
            self.durum.update(bagli=True, hal="Bağlanıyor", son_hata="", mpos=[0.0] * N, wco=[0.0] * N, pn="", a="")
            self.yaz_log("i", f"{yol} @ {self.baud} açıldı" + ("" if ilk else " — kart resetlendi, konum 0 kabul edildi"))
            ilk = False
            self._reset_darbesi(s)
            self._oku(s)            # bağlantı kopana kadar döner

    def _reset_darbesi(self, s):
        """DTR ile kartı resetle. Açılış mesajı gelene kadar karta HİÇBİR ŞEY gönderilmez:
        Mega'nın bootloader'ı o sırada bayt alırsa GRBL'i başlatmadan bekler (22.11'de yaşandı)."""
        self.hazir = False
        self.reset_zamani = time.time()
        try:
            s.dtr = False
            time.sleep(0.2)
            s.dtr = True
        except Exception:
            pass

    def _oku(self, s):
        tampon = b""
        while True:
            try:
                parca = s.read(256)
            except Exception as e:
                self._koptu(type(e).__name__)
                return
            if self.ser is not s:      # başka yerden koparıldı
                return
            if not self.hazir and time.time() - self.reset_zamani > 5.0:
                self.yaz_log("!", "Kart 5 sn içinde açılmadı — yeniden resetliyorum")
                self._reset_darbesi(s)
                tampon = b""
                continue
            if not parca:
                continue
            tampon += parca
            while b"\n" in tampon:
                satir, tampon = tampon.split(b"\n", 1)
                metin = satir.decode(errors="replace").strip()
                if metin:
                    self._satir_isle(metin)

    def ham_yaz(self, b):
        with self.yaz_kilit:
            s = self.ser
            if not s:
                return False
            try:
                s.write(b)
                return True
            except Exception:
                pass
        self._koptu("yazılamadı")
        return False

    def _satir_isle(self, s):
        if s.startswith("<") and s.endswith(">"):
            self._durum_coz(s[1:-1])
            return
        if s == "ok" or s.startswith("error"):
            self.ack.put(s)
            if s.startswith("error"):
                self.durum["son_hata"] = hata_aciklama(s)
                self.yaz_log("!", f"{s} — {hata_aciklama(s)}")
            return
        if s.startswith("ALARM"):
            self.durum["son_hata"] = alarm_aciklama(s)
            self.yaz_log("!", f"{s} — {alarm_aciklama(s)}")
            return
        if s.startswith("Grbl"):
            # kart (yeniden) açıldı: bekleyen cevaplar geçersiz, artık komut gönderilebilir
            while not self.ack.empty():
                self.ack.get_nowait()
            self.ack.put("reset")
            self.hazir = True
        self.yaz_log("<", s)

    def _durum_coz(self, govde):
        alanlar = govde.split("|")
        self.durum["hal"] = alanlar[0]
        pn = ""
        for a in alanlar[1:]:
            if ":" not in a:
                continue
            k, v = a.split(":", 1)
            if k in ("MPos", "WPos", "WCO"):
                sayilar = ([float(x) for x in v.split(",")] + [0.0] * N)[:N]
                if k == "MPos":
                    self.durum["mpos"] = sayilar
                elif k == "WCO":
                    self.durum["wco"] = sayilar
                else:  # $10=0 kullanılırsa
                    self.durum["mpos"] = [w + o for w, o in zip(sayilar, self.durum["wco"])]
            elif k == "FS":
                self.durum["fs"] = [float(x) for x in v.split(",")]
            elif k == "F":
                self.durum["fs"] = [float(v), 0]
            elif k == "Pn":
                pn = v
            elif k == "Ov":
                self.durum["ov"] = [int(x) for x in v.split(",")]
            elif k == "A":
                self.durum["a"] = v
        self.durum["pn"] = pn
        if "A" not in [a.split(":")[0] for a in alanlar[1:]] and "Ov" in [a.split(":")[0] for a in alanlar[1:]]:
            self.durum["a"] = ""

    def _sorgulayici(self):
        while True:
            if self.ser and self.hazir:
                self.ham_yaz(b"?")
            time.sleep(0.2)

    # --- komut gönder ve "ok" bekle
    def gonder(self, satir, zaman=30.0):
        if not self.ser:
            return "error: kart bağlı değil"
        if not self.hazir:
            return "error: kart açılıyor, birkaç saniye sonra tekrar deneyin"
        with self.komut_kilit:
            while not self.ack.empty():
                self.ack.get_nowait()
            self.yaz_log(">", satir)
            if not self.ham_yaz((satir + "\n").encode()):
                return "error: kart bağlı değil"
            try:
                return self.ack.get(timeout=zaman)
            except queue.Empty:
                self.yaz_log("!", f"cevap gelmedi: {satir}")
                return "error: zaman aşımı"

    # --- anında komutlar (kuyruğu beklemez)
    def dur(self):        self.ham_yaz(b"!"); self.yaz_log(">", "! (bekle)")
    def devam(self):      self.ham_yaz(b"~"); self.yaz_log(">", "~ (devam)")
    def jog_iptal(self):  self.ham_yaz(b"\x85")

    def acil(self):
        """Hareketi anında keser, teli kapatır. GRBL reset sonrası konumu kaybetmiş sayar."""
        self.is_["iptal"] = True
        self.ham_yaz(b"\x85")       # jog iptal
        self.ham_yaz(b"!")          # bekle
        time.sleep(0.05)
        self.ham_yaz(b"\x18")       # yumuşak reset: tampon silinir, tel (spindle) kapanır
        self.yaz_log("!", "ACİL DURDURMA — hareket kesildi, tel kapatıldı")

    # --- G-code dosyası çalıştır
    def is_baslat(self, ad, metin):
        if self.is_["aktif"]:
            return "Zaten çalışan bir iş var"
        satirlar = []
        for l in metin.splitlines():
            l = re.sub(r"\(.*?\)|;.*$", "", l).strip()
            if l and not l.startswith("%"):
                satirlar.append(l)
        if not satirlar:
            return "Dosyada komut yok"
        self.is_satirlar = satirlar
        self.is_.update(aktif=True, ad=ad, toplam=len(satirlar), gonderilen=0, iptal=False, sonuc="çalışıyor")
        threading.Thread(target=self._is_dongusu, daemon=True).start()
        return ""

    def _is_dongusu(self):
        for i, l in enumerate(self.is_satirlar):
            if self.is_["iptal"]:
                self.is_.update(aktif=False, sonuc=f"iptal edildi ({i}/{self.is_['toplam']})")
                return
            r = self.gonder(l, zaman=120)
            self.is_["gonderilen"] = i + 1
            if r != "ok":
                self.is_.update(aktif=False, sonuc=f"satır {i+1} hata: {r}")
                self.gonder("M5")
                return
        self.is_.update(aktif=False, sonuc="tamamlandı (son hareketler bitince makine durur)")


# ───────────────────────────── hata açıklamaları ─────────────────────────────
HATALAR = {1: "G-code harf bekleniyordu", 2: "Sayı biçimi hatalı", 3: "$ komutu tanınmadı",
           5: "Homing kapalı ($22=0)", 8: "Makine hareket ederken verilemez — hareket bitince tekrar deneyin",
           9: "Alarm/kilit durumunda G-code yasak — önce 'kilit aç'", 10: "Yazılımsal sınır için homing gerekli",
           15: "Jog hedefi sınırların dışında", 20: "Desteklenmeyen G-code", 22: "Hız (F) verilmemiş",
           33: "Yay (G2/G3) hedefi geçersiz"}
ALARMLAR = {1: "Donanım limit anahtarı tetiklendi", 2: "Hedef yazılımsal sınırın dışında",
            3: "Hareket sırasında reset — konum kaybolmuş olabilir", 6: "Homing reset ile kesildi",
            8: "Homing: anahtardan çıkılamadı", 9: "Homing: anahtar bulunamadı"}


def hata_aciklama(s):
    m = re.search(r"(\d+)", s)
    return HATALAR.get(int(m.group(1)), "") if m else ""


def alarm_aciklama(s):
    m = re.search(r"(\d+)", s)
    return ALARMLAR.get(int(m.group(1)), "") if m else ""


# ───────────────────────────── Türkçe komut çözümleyici ─────────────────────────────
def sade(m):
    m = m.lower().translate(str.maketrans("ıİğüşöçâ", "iigusoca"))
    m = m.replace("'", " ").replace("’", " ").replace(",", ".")
    return re.sub(r"\s+", " ", m).strip()


SAYI = r"[+-]?\d+(?:\.\d+)?"


def coz(metin, g):
    """Komut metnini GRBL satırlarına çevirir. Dönüş: (satırlar, anlık_eylem, hata)."""
    ham = metin.strip()
    if not ham:
        return [], None, "Boş komut"
    # doğrudan GRBL ($...) ya da G-code (G../M.. ile başlayan) komutu
    if ham.startswith("$"):
        return [ham], None, ""
    if re.match(r"^[gGmM]\s*\d", ham):
        return [ham.upper()], None, ""
    m = sade(ham)

    if re.fullmatch(r"(acil|acil dur|acil stop|stop|iptal)", m):
        return [], "acil", ""
    if re.fullmatch(r"(dur|bekle|duraklat)", m):
        return [], "dur", ""
    if re.fullmatch(r"(devam|devam et|surdur|baslat)", m):
        return [], "devam", ""
    if re.fullmatch(r"(kilit ac|kilidi ac|unlock|alarm sil)", m):
        return ["$X"], None, ""
    if re.fullmatch(r"(home|homing|eve don|ev)", m):
        return ["$H"], None, ""
    if re.fullmatch(r"(basa don|sifira git|sifira don|merkeze don)", m):
        return ["G90 G1 " + " ".join(f"{e}0" for e in EKSENLER) + f" F{g.hiz:g}"], None, ""

    t = re.fullmatch(r"tel (ac|yak|on)(?: (\d+))?(?: ?%)?", m)
    if t:
        guc = int(t.group(2)) if t.group(2) else g.tel_guc
        if not 0 <= guc <= 100:
            return [], None, "Tel gücü 0-100 arası olmalı"
        g.tel_guc = guc
        return [f"M3 S{guc}"], None, ""
    if re.fullmatch(r"tel (kapat|kapa|sondur|off)", m):
        return ["M5"], None, ""

    h = re.fullmatch(r"hiz (\d+(?:\.\d+)?)(?: mm/dk)?", m)
    if h:
        g.hiz = float(h.group(1))
        return [], "hiz", ""

    # eksen adı: x1 x2 z1 z2 ya da numarasız x / z (= iki eksen birlikte).
    # "x10" gibi bitişik yazımda rakam eksen numarası sayılmaz (X'ler 10'a); numara = 1/2'den sonra sayı/nokta yoksa.
    EKSEN = r"\b([xz](?:[12](?![\d.]))?)"

    # iş sıfırı: "sıfırla", "sıfırla x1 z", "x sıfırla", "burası sıfır"
    s = re.fullmatch(r"((?:[xz][12]? )*)(?:sifirla|sifir yap|burasi sifir|burasi 0)((?: [xz][12]?)*)", m)
    if s:
        adlar = (s.group(1) + s.group(2)).split()
        harfler = "".join(KOMUT_EKSEN[a] for a in adlar) if adlar else EKSENLER
        return ["G10 L20 P1 " + " ".join(f"{e}0" for e in EKSENLER if e in harfler)], None, ""

    if re.search(r"\by\b", m):
        return [], None, "Bu makinede Y ekseni yok — eksenler: x1 z1 x2 z2 (numarasız x / z = ikisi birlikte)"

    # eksen hareketleri: "x1 0", "z2 yi 10 yap", "x 5 z 12.5", "x1 +2", "z -1 cm", "x 30 mm"
    birim_varsayilan = 10.0  # cm → mm
    if re.search(r"\bmm\b", m) and not re.search(r"\bcm\b", m):
        birim_varsayilan = 1.0
    ekler = r"(?:\s*(?:yi|yu|i|u|ekseni|eksenini|ekseninin))?"
    hareketler = re.findall(rf"{EKSEN}{ekler}\s*(?:ye|ya|e|a|i|u|yi)?\s*({SAYI})\s*(cm|mm)?", m)
    if hareketler:
        mutlak, goreli = {}, {}
        for ad, sayi, birim in hareketler:
            olcek = 1.0 if birim == "mm" else (10.0 if birim == "cm" else birim_varsayilan)
            deger = float(sayi) * olcek
            hedef = goreli if (sayi[0] in "+-" and not re.search(r"\b(git|gotur|yap|konum)\b", m)) else mutlak
            for e in KOMUT_EKSEN[ad]:
                hedef[e] = deger
        if re.search(r"\b(ilerle|kaydir|daha|oynat)\b", m):
            goreli.update(mutlak)
            mutlak = {}
        satirlar = []
        if mutlak:
            satirlar.append("G90 G1 " + " ".join(f"{k}{v:.3f}" for k, v in mutlak.items()) + f" F{g.hiz:g}")
        if goreli:
            satirlar.append("G91 G1 " + " ".join(f"{k}{v:.3f}" for k, v in goreli.items()) + f" F{g.hiz:g}")
            satirlar.append("G90")
        return satirlar, None, ""

    return [], None, f"Anlayamadım: “{metin}”. Örnek: x1 0 · z2 yi 10 yap · x +2 · tel aç 50 · dur"


# ───────────────────────────── HTTP sunucusu ─────────────────────────────
class Isleyici(BaseHTTPRequestHandler):
    g: Grbl = None

    def log_message(self, *a):
        pass

    def _json(self, veri, kod=200):
        b = json.dumps(veri, ensure_ascii=False).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _govde(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        g = self.g
        if self.path in ("/", "/index.html"):
            b = open(os.path.join(KLASOR, "index.html"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path.startswith("/api/durum"):
            m = re.search(r"son=(\d+)", self.path)
            son = int(m.group(1)) if m else 0
            d = dict(g.durum)
            d["wpos"] = [round(a - b, 3) for a, b in zip(d["mpos"], d["wco"])]
            d["eksenler"] = [{"harf": e, "ad": ETIKET[e]} for e in EKSENLER]
            d["hiz"] = g.hiz
            d["tel_guc"] = g.tel_guc
            d["is"] = dict(g.is_)
            d["log"] = [l for l in g.log if l["no"] > son]
            self._json(d)
        else:
            self._json({"hata": "yok"}, 404)

    def do_POST(self):
        g = self.g
        try:
            v = self._govde()
        except Exception:
            return self._json({"hata": "geçersiz istek"}, 400)
        if self.path == "/api/komut":
            satirlar, eylem, hata = coz(v.get("metin", ""), g)
            if hata:
                return self._json({"hata": hata})
            if eylem in ("acil", "dur", "devam") and not (g.ser and g.hazir):
                return self._json({"hata": "Kart bağlı değil — USB'yi takın"})
            if eylem == "acil":
                g.acil()
            elif eylem == "dur":
                g.dur()
            elif eylem == "devam":
                g.devam()
            elif eylem == "hiz":
                g.yaz_log("i", f"hareket hızı {g.hiz:g} mm/dk")
            cevaplar = [(s, g.gonder(s)) for s in satirlar]
            hatali = [f"{s} → {r} {hata_aciklama(r)}" for s, r in cevaplar if r != "ok"]
            return self._json({"gonderilen": satirlar, "hata": "; ".join(hatali)})
        if self.path == "/api/jog":
            # "eksen": bir ya da birkaç GRBL harfi ("X" = X1, "XU" = iki X birlikte)
            eksenler = v.get("eksen", "").upper()
            mm = float(v.get("mm", 0))
            if not eksenler or any(e not in EKSENLER for e in eksenler) or mm == 0:
                return self._json({"hata": "geçersiz jog"})
            s = "$J=G91 G21 " + " ".join(f"{e}{mm:.3f}" for e in EKSENLER if e in eksenler) + f" F{g.hiz:g}"
            r = g.gonder(s)
            return self._json({"gonderilen": [s], "hata": "" if r == "ok" else f"{r} {hata_aciklama(r)}"})
        if self.path == "/api/git":
            hedef = {k.upper(): float(x) * 10 for k, x in v.items() if k.upper() in EKSENLER and x not in ("", None)}
            if not hedef:
                return self._json({"hata": "hedef yok"})
            s = "G90 G1 " + " ".join(f"{k}{x:.3f}" for k, x in hedef.items()) + f" F{g.hiz:g}"
            r = g.gonder(s)
            return self._json({"gonderilen": [s], "hata": "" if r == "ok" else f"{r} {hata_aciklama(r)}"})
        if self.path == "/api/anlik":
            if not g.ser or not g.hazir:
                return self._json({"hata": "Kart bağlı değil ya da açılıyor"})
            t = v.get("tip")
            {"dur": g.dur, "devam": g.devam, "acil": g.acil, "jogiptal": g.jog_iptal}.get(t, lambda: None)()
            return self._json({"hata": ""})
        if self.path == "/api/ayar":
            if "hiz" in v:
                g.hiz = max(1.0, float(v["hiz"]))
            if "tel_guc" in v:
                g.tel_guc = int(max(0, min(100, int(v["tel_guc"]))))
            return self._json({"hata": ""})
        if self.path == "/api/is":
            if v.get("iptal"):
                g.acil()
                return self._json({"hata": ""})
            return self._json({"hata": g.is_baslat(v.get("ad", "dosya"), v.get("metin", ""))})
        self._json({"hata": "yok"}, 404)


def main():
    ap = argparse.ArgumentParser(description="SÖVE makinesi kontrol paneli")
    ap.add_argument("--port", default="auto", help="auto = CH340 kartı USB kimliğinden bul")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--http", type=int, default=8765)
    ap.add_argument("--lan", action="store_true", help="aynı ağdaki cihazlardan erişime aç (0.0.0.0)")
    ap.add_argument("--tarayici-acma", action="store_true")
    a = ap.parse_args()

    g = Grbl(a.port, a.baud)
    g.baglan()
    Isleyici.g = g
    adres = "0.0.0.0" if a.lan else "127.0.0.1"
    sunucu = ThreadingHTTPServer((adres, a.http), Isleyici)
    url = f"http://127.0.0.1:{a.http}"
    print(f"SÖVE paneli: {url}   (durdurmak için Ctrl+C)")
    if a.lan:
        print("⚠ --lan: aynı ağdaki herkes makineyi hareket ettirebilir.")
    if not a.tarayici_acma:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            g.ham_yaz(b"M5\n")
        except Exception:
            pass


if __name__ == "__main__":
    main()
