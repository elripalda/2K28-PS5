"""dis.py ADDR[:LEN] ... : disassemble from modded.xbe, for reading while debugging."""
import capstone,struct,sys
d=open("analysis/original.xbe","rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
for a in sys.argv[1:]:
    p=a.split(":"); va=int(p[0],16); n=int(p[1],0) if len(p)>1 else 0x80
    for i in range(k):
        f,s,vs,raw,rs=struct.unpack_from("<5I",d,h-base+i*56)
        if s<=va<s+rs:
            print("----",a)
            for x in md.disasm(d[raw+va-s:raw+va-s+n],va): print("%x"%x.address,x.mnemonic,x.op_str)
