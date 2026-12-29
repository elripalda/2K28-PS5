"""Toolkit patch: the guest's registers in one thread-local block, handed to each translated function by pointer.
Every register was a thread-local variable of its own. Where thread-local storage is a function call (the PS5's ABI:
__emutls_get_address) a translated function made one call per register it touched, nine on average, and called functions
made them again. With RECOMP_REG_BLOCK defined the registers are fields of g_regs, a translated function takes the
block's address (_R) and passes it on, and holds the guest memory's base in a local (_M); nothing is looked up.
The generated files need the new signatures: reg_block_gen.py. Without the define nothing changes.
Usage: patch_reg_block.py <toolkit>"""
import sys, re, pathlib
root = pathlib.Path(sys.argv[1])
def load(rel):
    b = (root / rel).read_bytes(); return b.decode("utf8").replace("\r\n", "\n"), b"\r\n" in b
def save(rel, s, crlf): (root / rel).write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
def one(s, a, c, n=1):
    assert s.count(a) == n, (s.count(a), a[:80]); return s.replace(a, c)
def guard(s, line, n=1): return one(s, line, "#ifndef RECOMP_REG_BLOCK\n" + line + "#endif\n", n)

REGS = """/* recomp_regs.h -- the guest's registers as one thread-local block (RECOMP_REG_BLOCK; patch_reg_block.py).
 * Included by xbox_memory_layout.h and by the generated code's recomp_types.h, after RECOMP_TLS. */
#ifndef RECOMP_REGS_H
#define RECOMP_REGS_H
#include <stdint.h>
#ifndef RECOMP_XMM_DEFINED
#define RECOMP_XMM_DEFINED
typedef union RecompXmm { float f[4]; double d[2]; uint32_t u[4]; int32_t i[4]; uint64_t q[2]; } RecompXmm;
#endif
#ifndef RECOMP_MMX_DEFINED
#define RECOMP_MMX_DEFINED
typedef union RecompMmx { int8_t b[8]; uint8_t ub[8]; int16_t w[4]; uint16_t uw[4]; int32_t d[2]; uint32_t ud[2]; uint64_t q; } RecompMmx;
#endif
typedef struct RecompRegs {
    uint32_t r_eax, r_ecx, r_edx, r_esp, r_ebx, r_esi, r_edi, r_ebp, r_seh_ebp;
    uint32_t r_ret_va, r_ret_at, r_itail_site, r_eflags, r_fs_base;
    int      r_ret_low, r_df, r_fp_top, r_fp_cmp;
    uint16_t r_fp_control_word, r_fp_cc;
    double   r_fp_stack[8];
    RecompXmm r_xmm[8];
    RecompMmx r_mm[8];
} RecompRegs;
extern RECOMP_TLS RecompRegs g_regs;

/* Where a register is: the thread's block here, the function's argument in generated code (end of recomp_types.h). */
#define RECOMP_R (&g_regs)
""" + "".join("#define g_%s (RECOMP_R->r_%s)\n" % (n, n) for n in "eax ecx edx esp ebx esi edi ebp seh_ebp ret_va ret_at itail_site eflags fs_base ret_low df fp_top fp_cmp fp_control_word fp_cc fp_stack".split()) \
  + "".join("#define g_xmm%d (RECOMP_R->r_xmm[%d])\n#define g_mm%d (RECOMP_R->r_mm[%d])\n" % (i, i, i, i) for i in range(8)) + """
#if defined(RECOMP_NO_RESTRICT)                             /* a file whose functions are too large to optimise with it */
#define RECOMP_RESTRICT
#elif defined(_MSC_VER)
#define RECOMP_RESTRICT __restrict
#else
#define RECOMP_RESTRICT __restrict__
#endif
#define RECOMP_PARAM  RecompRegs *RECOMP_RESTRICT _R        /* a translated function's parameter list */
#define RECOMP_ARG    _R                                    /* and what it passes on */
/* From host code: call a translated function on this thread's registers. A host function reached the same way (a kernel
 * call) takes no parameter and ignores this one, in both calling conventions. */
#define RECOMP_CALL_GUEST(fn) (((void (*)(RecompRegs *))(fn))(&g_regs))
#endif
"""
(root / "src/kernel/recomp_regs.h").write_text(REGS, encoding="utf8", newline="\n")

# the generated code's header
rel = "templates/runtime/recomp_types.h"; s, crlf = load(rel)
s = one(s, "extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\nextern RECOMP_TLS uint32_t g_ebx, g_esi, g_edi;\n",
 "#ifdef RECOMP_REG_BLOCK\n#include \"recomp_regs.h\"\n#else\n#define RECOMP_PARAM void\n#define RECOMP_ARG\n"
 "extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\nextern RECOMP_TLS uint32_t g_ebx, g_esi, g_edi;\n#endif\n")
for l in ("extern RECOMP_TLS double g_fp_stack[8];\nextern RECOMP_TLS int g_fp_top;\n", "extern RECOMP_TLS uint32_t g_fs_base;\n",
          "extern RECOMP_TLS uint32_t g_seh_ebp;\n", "extern RECOMP_TLS uint32_t g_ebp;\n", "extern RECOMP_TLS int g_df;\n",
          "extern RECOMP_TLS uint32_t g_eflags;\n",
          "extern RECOMP_TLS uint16_t g_fp_control_word;\nextern RECOMP_TLS int g_fp_cmp;\nextern RECOMP_TLS uint16_t g_fp_cc;\n",
          "extern RECOMP_TLS RecompXmm g_xmm0, g_xmm1, g_xmm2, g_xmm3;\nextern RECOMP_TLS RecompXmm g_xmm4, g_xmm5, g_xmm6, g_xmm7;\n",
          "extern RECOMP_TLS RecompMmx g_mm0, g_mm1, g_mm2, g_mm3;\nextern RECOMP_TLS RecompMmx g_mm4, g_mm5, g_mm6, g_mm7;\n",
          "extern RECOMP_TLS uint32_t g_ret_va;\n", "extern RECOMP_TLS int g_ret_low;\n"):
    s = guard(s, l)
s = guard(s, "extern RECOMP_TLS uint32_t g_ret_at;       /* the stack slot that `ret` took its address from */\n")
s = guard(s, "extern RECOMP_TLS uint32_t g_itail_site;\n", 2)
s = one(s, "typedef void (*recomp_func_t)(void);\n", "typedef void (*recomp_func_t)(RECOMP_PARAM);\n")
# the few inline helpers that touch registers take the block too
i = s.index("static inline void recomp_fninit(void)\n"); j = s.index("/* -- construction -- */", i); h = s[i:j]
h = h.replace("recomp_fninit(void)", "recomp_fninit(RECOMP_PARAM)").replace("recomp_fninit();", "recomp_fninit(RECOMP_ARG);")
for n in ("fnstenv", "fldenv", "fnsave", "frstor", "fxsave", "fxrstor"):
    h = one(h, "recomp_%s(uint32_t va)" % n, "recomp_%s(RECOMP_PARAM1 uint32_t va)" % n)
h = one(h, "    recomp_fldenv(va);", "    recomp_fldenv(RECOMP_ARG1 va);")
s = s[:i] + """#ifdef RECOMP_REG_BLOCK
#define RECOMP_PARAM1 RECOMP_PARAM,
#define RECOMP_ARG1 RECOMP_ARG,
#undef RECOMP_R
#define RECOMP_R _R
#else
#define RECOMP_PARAM1
#define RECOMP_ARG1
#endif
""" + h + """#ifdef RECOMP_REG_BLOCK
#undef RECOMP_R
#define RECOMP_R (&g_regs)
#endif
""" + "".join("#define recomp_%s(va) recomp_%s(RECOMP_ARG1 va)\n" % (n, n) for n in ("fnstenv", "fldenv", "fnsave", "frstor", "fxsave", "fxrstor")) \
  + "#define recomp_fninit() recomp_fninit(RECOMP_ARG)\n\n" + s[j:]
s = s.replace("(fn)();", "(fn)(RECOMP_ARG);").replace("        _jf(); \\\n", "        _jf(RECOMP_ARG); \\\n").replace("#define RECOMP_ABI_CALL(va, fn) (fn)()\n", "#define RECOMP_ABI_CALL(va, fn) (fn)(RECOMP_ARG)\n")
assert "(fn)()" not in s and "_jf()" not in s
end = "#endif /* RECOMP_TYPES_H */"
s = one(s, end, """#ifdef RECOMP_GENERATED_CODE
/* First in every translated function: the guest memory's base, in a register rather than reloaded at every access. */
#ifdef RECOMP_REG_BLOCK
#undef RECOMP_R
#define RECOMP_R _R
#undef XBOX_PTR
#define XBOX_PTR(addr) ((uintptr_t)(uint32_t)(addr) + _M)
#define RECOMP_ENTER const uintptr_t _M = (uintptr_t)g_xbox_mem_offset; (void)_M; (void)_R
#define RECOMP_ENTER_HOST RecompRegs *const _R = &g_regs; RECOMP_ENTER      /* the entry point, called from host code */
#else
#define RECOMP_ENTER ((void)0)
#define RECOMP_ENTER_HOST ((void)0)
#endif
#endif

""" + end)
save(rel, s, crlf)

# the runtime
rel = "src/kernel/xbox_memory_layout.h"; s, crlf = load(rel)
i = s.index("/* SSE register storage, shared with the generated code."); s = s[:i] + "#ifdef RECOMP_REG_BLOCK\n#include \"recomp_regs.h\"\n#else\n#define RECOMP_CALL_GUEST(fn) ((fn)())\n#endif\n\n" + s[i:]
s = guard(s, "extern RECOMP_TLS uint32_t g_fs_base;\n"); save(rel, s, crlf)
rel = "src/kernel/xbox_memory_layout.c"; s, crlf = load(rel)
s = one(s, "RECOMP_TLS uint32_t g_fs_base = XBOX_TIB_MAIN;\n", "#ifdef RECOMP_REG_BLOCK\nRECOMP_TLS RecompRegs g_regs = { .r_fs_base = XBOX_TIB_MAIN, .r_eflags = 0x202u, .r_fp_control_word = 0x037Fu, .r_fp_cc = 0x4000 };\n#else\nRECOMP_TLS uint32_t g_fs_base = XBOX_TIB_MAIN;\n#endif\n")
for l in ("RECOMP_TLS uint32_t g_eax = 0, g_ecx = 0, g_edx = 0, g_esp = 0;\nRECOMP_TLS uint32_t g_ebx = 0, g_esi = 0, g_edi = 0;\nRECOMP_TLS uint32_t g_itail_site = 0;\n",
          "RECOMP_TLS uint32_t g_seh_ebp = 0;\nRECOMP_TLS double g_fp_stack[8];\nRECOMP_TLS int g_fp_top = 0;\n",
          "RECOMP_TLS uint16_t g_fp_control_word = 0x037Fu;\nRECOMP_TLS int g_fp_cmp = 0;\nRECOMP_TLS uint16_t g_fp_cc = 0x4000;\n",
          "extern RECOMP_TLS uint32_t g_ebp;\nextern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_ebx, g_esi, g_edi;\n",
          "RECOMP_TLS RecompMmx g_mm0, g_mm1, g_mm2, g_mm3;\nRECOMP_TLS RecompMmx g_mm4, g_mm5, g_mm6, g_mm7;\nRECOMP_TLS RecompXmm g_xmm0, g_xmm1, g_xmm2, g_xmm3;\nRECOMP_TLS RecompXmm g_xmm4, g_xmm5, g_xmm6, g_xmm7;\n",
          "RECOMP_TLS uint32_t g_ebp = 0;\n", "RECOMP_TLS int g_df = 0;\n", "RECOMP_TLS uint32_t g_eflags = 0x202u;\n"):
    s = guard(s, l)
save(rel, s, crlf)
rel = "src/kernel/kernel_bridge.c"; s, crlf = load(rel)
i = s.index("extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\n"); k = "extern RECOMP_TLS uint32_t g_seh_ebp;\n"; j = s.index(k, i) + len(k); mid = s[i:j]
keep = "".join(l + "\n" for l in mid.split("\n") if l and "RECOMP_TLS" not in l)
s = s[:i] + keep + "#ifndef RECOMP_REG_BLOCK\n" + "".join(l + "\n" for l in mid.split("\n") if "RECOMP_TLS" in l) + "#endif\n" + s[j:]
s, n = re.subn(r"(?<![\w>.])fn\(\);", "RECOMP_CALL_GUEST(fn);", s); print("kernel_bridge guest calls:", n); save(rel, s, crlf)
for rel in ("src/kernel/kernel_hal.c", "src/kernel/kernel_rtl.c"):
    s, crlf = load(rel); s = guard(s, "extern RECOMP_TLS uint32_t g_esp;\n"); s = s.replace("extern RECOMP_TLS uint32_t g_fs_base;\n", "#ifndef RECOMP_REG_BLOCK\nextern RECOMP_TLS uint32_t g_fs_base;\n#endif\n"); save(rel, s, crlf)
rel = "src/kernel/recomp_trace.c"; s, crlf = load(rel); s = guard(s, "extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\nextern RECOMP_TLS uint32_t g_ebx, g_esi, g_edi;\n"); save(rel, s, crlf)
rel = "src/usb/ohci.c"; s, crlf = load(rel)
s = one(s, "extern OHCI_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\nextern OHCI_TLS uint32_t g_ebx, g_esi, g_edi;\nextern OHCI_TLS uint32_t g_fs_base;\n",
 "#ifdef RECOMP_REG_BLOCK\n#ifndef RECOMP_TLS\n#define RECOMP_TLS OHCI_TLS\n#endif\n#include \"../kernel/recomp_regs.h\"\n#else\n#define RECOMP_CALL_GUEST(fn) ((fn)())\nextern OHCI_TLS uint32_t g_eax, g_ecx, g_edx, g_esp;\nextern OHCI_TLS uint32_t g_ebx, g_esi, g_edi;\nextern OHCI_TLS uint32_t g_fs_base;\n#endif\n")
s, n = re.subn(r"(?<![\w>.])fn\(\);", "RECOMP_CALL_GUEST(fn);", s); print("ohci guest calls:", n); save(rel, s, crlf)
