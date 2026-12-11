import struct, sys
def load(p):
    mem = {}; base = 0
    for l in open(p):
        l = l.strip()
        if not l.startswith(':'): continue
        b = bytes.fromhex(l[1:]); n, a, t = b[0], (b[1]<<8)|b[2], b[3]
        if t == 0:
            for i in range(n): mem[base+a+i] = b[4+i]
        elif t == 2: base = ((b[4]<<8)|b[5]) << 4
        elif t == 4: base = ((b[4]<<8)|b[5]) << 16
    top = max(mem)+1 if mem else 0
    return bytes(mem.get(i, 0xFF) for i in range(top))
