"""Print a screen state of the game's state machine: state.py 0xADDR ...  (static data)"""
import sys,struct
d=open("analysis/modded.xbe","rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def w(v):
    for a,vs,raw,rs in S:
        if a<=v<a+rs-3: return struct.unpack_from("<I",d,raw+v-a)[0]
    return 0
EV={1:"enter",2:"leave",3:"resume?",6:"update",7:"button?",9:"draw"}
def text(v):
    s=""
    while v and len(s)<40:
        c=w(v)&0xffff
        if not 32<=c<127: break
        s+=chr(c); v+=2
    return s
for a in sys.argv[1:]:
    a=int(a,16); print("state %08X:"%a," ".join("%08X"%w(a+4*i) for i in range(8))," name '%s'"%text(w(a)))
    t=w(a+4)
    for n in range(24):
        ev=w(t+8*n); l=w(t+8*n+4)
        if not ev: break
        print("  event %d (%s) -> %08X"%(ev,EV.get(ev,"?"),l))
        while w(l):
            f=[w(l+4*i) for i in range(9)]; print("     op %d  %s"%(f[0]," ".join("%08X"%x for x in f[1:]))); l+=0x24
