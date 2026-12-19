"""Deterministic closed test solid with an arched longitudinal surface."""
from pathlib import Path
import struct
import numpy as np


def model(bend=3., slope=0., count=48):
    x = np.linspace(0, 120, 25)
    layers = []
    for u in np.linspace(0, 1, count+1):
        z = 28 + 11*np.cos(x*np.pi/120) + 4*np.cos(3*x*np.pi/120)
        z += bend*np.sin(np.pi*u)*(0.65+0.35*np.cos(x*np.pi/120))+slope*u
        top = np.c_[x, x*0+u*120, z]
        floor = top.copy()
        floor[:,2] = 0
        layers.append(np.vstack((floor,top[::-1])))
    tri = []

    def quad(a,b,c,d):
        tri.extend([(a,b,c),(a,c,d)])

    for p,q in zip(layers,layers[1:]):
        for i in range(len(p)):
            quad(p[i-1],q[i-1],q[i],p[i])
    p,q=layers[0],layers[-1]
    for i in range(len(x)-1):
        quad(p[i],p[i+1],p[-2-i],p[-1-i])
        quad(q[i],q[-1-i],q[-2-i],q[i+1])
    return np.array(tri)


def write_stl(path, tri):
    with Path(path).open("wb") as f:
        f.write(b"SOVE CAM demonstration, mm".ljust(80,b" ")+struct.pack("<I",len(tri)))
        for face in tri:
            f.write(struct.pack("<12fH",0,0,0,*face.flatten(),0))
    return path
