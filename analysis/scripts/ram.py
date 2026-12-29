"""Read a memory snapshot (PORT_DUMP_RAM). Usage: ram.py <file> <addr>[:words] ...   |   ram.py <file> find <hex word> [lo hi]"""
import sys,struct
d=open(sys.argv[1],"rb").read()
if sys.argv[2]=="find":
    p=struct.pack("<I",int(sys.argv[3],16)); lo=int(sys.argv[4],16) if len(sys.argv)>4 else 0; hi=int(sys.argv[5],16) if len(sys.argv)>5 else len(d)
    o=d.find(p,lo,hi); n=0
    while o>=0 and n<200: print(hex(o),end=" "); n+=1; o=d.find(p,o+1,hi)
    print()
else:
    for a in sys.argv[2:]:
        a,_,n=a.partition(":"); a=int(a,16); n=int(n or 16)
        for i in range(0,n,8): print("%08X: "%(a+4*i)+" ".join("%08X"%x for x in struct.unpack_from("<%dI"%min(8,n-i),d,a+4*i)))
        print()
