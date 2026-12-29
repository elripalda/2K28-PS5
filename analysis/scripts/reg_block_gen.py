"""Give generated files the signatures patch_reg_block.py's build needs, and make the stubs for untranslated addresses
report when one is reached. In place; a second run changes nothing.
Usage: reg_block_gen.py <gen folder>"""
import sys, re, glob, os
n = c = f = 0
for p in glob.glob(os.path.join(sys.argv[1], "recomp_*.[ch]")):
    if os.path.basename(p) in ("recomp_types.h",): continue
    s = o = open(p, encoding="utf8", newline="").read()
    s, a = re.subn(r"(?m)^void (sub_[0-9A-F]{8})\(void\)(\r?\n)\{\r?\n", r"void \1(RECOMP_PARAM)\2{\2    RECOMP_ENTER;\2", s); n += a
    s, a = re.subn(r"(?m)^void (sub_[0-9A-F]{8})\(void\)(;| \{)", r"void \1(RECOMP_PARAM)\2", s)
    s = re.sub(r"(?m)^void xbe_entry_point\(void\)(\r?\n)\{\r?\n(?!    RECOMP_ENTER_HOST)", r"void xbe_entry_point(void)\1{\1    RECOMP_ENTER_HOST;\1", s)
    s, a = re.subn(r"\b(sub_[0-9A-F]{8})\(\)", r"\1(RECOMP_ARG)", s); c += a
    if os.path.basename(p) == "recomp_stubs_unresolved.c":
        # a stub that is reached says so in the log, once for each address (recomp_stub_hit, port/src/recomp_manual.c):
        # what the game wanted to run there was not translated, and that is worth knowing from a player's log
        s = re.sub(r"(?m)^(void sub_([0-9A-F]{8})\(RECOMP_PARAM\) \{) (RECOMP_RET_CLEAR\(\);)", r"\1 recomp_stub_hit(0x\2u); \3", s)
        if "void recomp_stub_hit" not in s:
            s = s.replace('#include "recomp_funcs.h"', '#include "recomp_funcs.h"\nvoid recomp_stub_hit(uint32_t va);', 1)
    if s != o: open(p, "w", encoding="utf8", newline="").write(s); f += 1
print("%d functions, %d calls, %d files" % (n, c, f))
