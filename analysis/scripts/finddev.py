"""Find D3D's device pointer: globals loaded in the D3D section and the fields read through them."""
import struct, capstone
from collections import Counter, defaultdict
from capstone import x86 as X
d=open("analysis/modded.xbe","rb").read()
va,sz,ra=0x420120,0x1F7A0,0x411000
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); md.detail=True; md.skipdata=True
G=Counter(); fld=defaultdict(Counter); reg={}; hits=[]
last=[]
for i in md.disasm(d[ra:ra+sz],va):
    if i.id==0: reg={}; continue
    ops=i.operands
    if i.mnemonic=="mov" and len(ops)==2 and ops[0].type==X.X86_OP_REG and ops[1].type==X.X86_OP_MEM:
        m=ops[1].mem
        if not m.base and not m.index and m.disp>0x400000: G[m.disp]+=1; reg[ops[0].reg]=m.disp; continue
    for o in ops:
        if o.type==X.X86_OP_MEM and o.mem.base in reg and not o.mem.index:
            fld[reg[o.mem.base]][o.mem.disp]+=1
            if o.mem.disp in(0x2c,0x30): hits.append((i.address,i.mnemonic,i.op_str,hex(reg[o.mem.base])))
    if ops and ops[0].type==X.X86_OP_REG and ops[0].reg in reg and i.mnemonic in("mov","lea","pop","xor"): del reg[ops[0].reg]
    if i.mnemonic.startswith("ret"): reg={}
for g,n in G.most_common(5): print(hex(g),n,[(hex(k),v) for k,v in fld[g].most_common(14)])
for h in hits[:24]: print(hex(h[0]),*h[1:])
