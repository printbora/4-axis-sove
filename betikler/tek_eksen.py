import serial, time, re, sys
ax = sys.argv[1].upper(); mm = float(sys.argv[2]) if len(sys.argv) > 2 else {"X": 10/160, "Y": 10/160, "Z": 10/400}[ax]
s = serial.Serial('/dev/ttyUSB0', 250000, timeout=0.3); time.sleep(3); s.read(8192)
def g(c):
    s.write((c + "\n").encode()); out = ""; t0 = time.time()
    while time.time() - t0 < 15:
        out += s.read(4096).decode(errors='replace')
        if re.search(r'(^|\n)ok', out): break
    return out.strip()
def sayac(): return g("M114").split("Count")[1].split("\n")[0].strip()
g("G91"); print("başta   :", sayac())
g(f"G1 {ax}{mm:.5f} F600"); g("M400"); print(f"ileri   : {sayac()}  ({ax} +{mm:.4f} mm)")
time.sleep(2)
g(f"G1 {ax}-{mm:.5f} F600"); g("M400"); print(f"geri    : {sayac()}")
g("G90")
