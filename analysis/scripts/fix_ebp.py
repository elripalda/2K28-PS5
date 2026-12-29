"""One-off: declare ebp in lifted functions whose only use of it is a push/ret jump."""
import sys,re,glob
for f in glob.glob(sys.argv[1]+"/recomp_0*.c"):
    s=open(f,encoding="utf8").read(); n=0
    def fix(m):
        global n
        b=m.group(0)
        if "g_seh_ebp = ebp" in b and not re.search(r"uint32_t (?:[^;]*, )?ebp\b",b):
            n+=1; return b.replace("{\n","{\n    uint32_t ebp = g_ebp;\n",1)
        return b
    t=re.sub(r"^void \w+\(void\)\n\{\n.*?^\}",fix,s,flags=re.M|re.S)
    if n: open(f,"w",encoding="utf8",newline="\n").write(t); print(f[-14:],n)
