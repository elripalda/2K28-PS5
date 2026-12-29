"""Apply the 2K28 runtime/lifter changes to a toolkit checkout. Idempotence: refuses if an anchor is missing."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c, *n in pairs:
        k = n[0] if n else 1
        assert s.count(a) == k, (rel, a[:70], s.count(a))
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/xbox_memory_layout.h",
 ("#define XBOX_KERNEL_DATA_BASE   0x00740000\n", """/* Start of the runtime's own guest-memory block: fake RW data, kernel data
 * page, TLS, PRCB, stack, then the heap. Every address below is an offset from
 * it. The default suits titles whose image ends below 7 MB; a larger image must
 * move it above its last section (define XBOX_RUNTIME_BASE for the whole
 * build). xbox_MemoryLayoutInit refuses to start if they overlap. */
#ifndef XBOX_RUNTIME_BASE
#define XBOX_RUNTIME_BASE       0x00700000
#endif
#define XBOX_KERNEL_DATA_BASE   (XBOX_RUNTIME_BASE + 0x40000u)  /* default 0x00740000 */
"""),
 ("#define XBOX_STACK_BASE     0x00780000\n", "#define XBOX_STACK_BASE     (XBOX_RUNTIME_BASE + 0x80000u)      /* default 0x00780000 */\n"))
sub("src/kernel/xbox_memory_layout.c",
 ("#define FAKE_PRCB_VA 0x00761000 ", "#define FAKE_PRCB_VA (XBOX_RUNTIME_BASE + 0x61000u) "),
 ("#define FAKE_TLS_VA     0x00760000 ", "#define FAKE_TLS_VA     (XBOX_RUNTIME_BASE + 0x60000u) "),
 ("#define FAKE_RWDATA_VA  0x00700000 ", "#define FAKE_RWDATA_VA  XBOX_RUNTIME_BASE "),
 ("#define FAKE_TLS_BLOCK_VA  0x00770000 ", "#define FAKE_TLS_BLOCK_VA  (XBOX_RUNTIME_BASE + 0x70000u) "),
 ("#define FAKE_TLS_THREAD_VA 0x00770200 ", "#define FAKE_TLS_THREAD_VA (XBOX_RUNTIME_BASE + 0x70200u) "),
 ("""        if (sections_short) {
            fprintf(stderr,
                    "  ERROR: %d section""", """        /* The runtime writes its own structures from XBOX_RUNTIME_BASE up to the
         * end of the heap. An image reaching into that range would be
         * overwritten a few lines further down, so stop here instead. */
        if (g_xbox_image_hi > XBOX_RUNTIME_BASE) {
            fprintf(stderr, "  ERROR: the image ends at 0x%08X, inside the runtime's own"
                            " memory at 0x%08X; build with a higher XBOX_RUNTIME_BASE\\n",
                    g_xbox_image_hi, (unsigned)XBOX_RUNTIME_BASE);
            return FALSE;
        }
        if (sections_short) {
            fprintf(stderr,
                    "  ERROR: %d section"""))
sub("src/kernel/kernel_memory.c",
 ("enum { PAGE = 4096, TOTAL = 64 * 1024 * 1024, KERNEL = 2 * 1024 * 1024 };",
  "enum { PAGE = 4096, KERNEL = 2 * 1024 * 1024 };\n        /* 64 MB, or 128 MB after xbox_SetTotalRam(XBOX_DEVKIT_RAM). */\n        const uint64_t TOTAL = g_xbox_total_ram;"),
 ("MemoryStatistics->TotalPhysicalPages = TOTAL / PAGE;               /* 16384 */",
  "MemoryStatistics->TotalPhysicalPages = (ULONG)(TOTAL / PAGE);      /* 16384 or 32768 */"))
sub("src/kernel/kernel_bridge.c",
 ("page_base < XBOX_TOTAL_RAM) {\n        BRIDGE_MEM32(info_va + 0x0C) = XBOX_TOTAL_RAM - page_base;",
  "page_base < g_xbox_total_ram) {\n        BRIDGE_MEM32(info_va + 0x0C) = (uint32_t)(g_xbox_total_ram - page_base);"))
sub("tools/recomp/lifter.py",
 ("""            return [f"/* mov: bad operands */"]
        src = _fmt_operand_read(ops[1])
""", """            return [f"/* mov: bad operands */"]
        # Control and debug registers (cr0/cr3/dr7...) have no counterpart here:
        # the usual use is a cr3 reload to flush the TLB. A write is nothing to
        # do; a read gives zero.
        if ops[0].type == "reg" and _is_system_reg(ops[0].reg):
            return [f"/* {insn.mnemonic} {insn.op_str}: system register, no effect */"]
        if ops[1].type == "reg" and _is_system_reg(ops[1].reg):
            return [_fmt_operand_write(ops[0], "0") + " /* system register read */"]
        src = _fmt_operand_read(ops[1])
"""),
 ("def _fmt_operand_read(op):\n", """def _is_system_reg(name):
    return len(name) >= 3 and name[:2] in ("cr", "dr") and name[2:].isdigit()


def _fmt_operand_read(op):
"""))
print("patched")
