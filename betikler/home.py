import serial, time, re, sys
s = serial.Serial('/dev/ttyUSB0', 250000, timeout=0.3); time.sleep(3)
acilis = s.read(8192).decode(errors='replace'); print("kart reset attı mı:", "start" in acilis)
def g(c, zaman=180):
    s.write((c + "\n").encode()); out = ""; t0 = time.time()
    while time.time() - t0 < zaman:
        out += s.read(4096).decode(errors='replace')
        if re.search(r'(^|\n)ok', out): return out.strip(), time.time() - t0
    return out.strip() + "  [ZAMAN AŞIMI]", time.time() - t0
for ax in sys.argv[1:]:
    out, dt = g(f"G28 {ax}")
    extra = [l for l in out.splitlines() if l.strip() not in ("ok", "") and not l.startswith("echo:busy")]
    print(f"G28 {ax}: {dt:.1f} sn  {extra if extra else ''}")
    print("   konum:", g("M114")[0].splitlines()[0], "| durdurucular:", re.findall(r'(\w_m(?:in|ax)): (\w+)', g("M119")[0]))
