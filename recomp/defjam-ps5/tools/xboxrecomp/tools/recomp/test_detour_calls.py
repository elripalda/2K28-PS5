"""Detours that do not return where a call would: `push K; jmp F`, calls into detour code, and the note every `ret` leaves.
Run: python -m tools.recomp.test_detour_calls"""
import os, shutil, subprocess, tempfile
from pathlib import Path
from types import SimpleNamespace

from tools.recomp import lifter as L
from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block

S = 0x14E3008
ROOT = Path(__file__).resolve().parents[2]


def lift(code, start=S, known=(), cave=0):
    insns = Disassembler().disassemble_function(bytes.fromhex(code), start, start + len(code) // 2)
    lf = Lifter()
    lf.func_start, lf.func_end = start, start + len(code) // 2
    lf.func_db = {a: {"name": "sub_%08X" % a} for a in known}
    old, L.CAVE_BASE = L.CAVE_BASE, cave
    try:
        return "\n".join(lift_basic_block(lf, SimpleNamespace(instructions=insns))[0])
    finally:
        L.CAVE_BASE = old


def rel(frm, to):
    return ((to - frm) & 0xFFFFFFFF).to_bytes(4, "little").hex()


def test_push_jmp_is_a_call_that_returns_to_k():
    k, f = 0x14E304E, 0x14E29BC
    code = "68" + k.to_bytes(4, "little").hex() + "e9" + rel(S + 10, f)
    out = lift(code, known=(k, f), cave=0x14BA000)
    assert "PUSH32(esp, 0x014E304Eu); g_seh_ebp = ebp; RECOMP_ABI_CALL(0x014E29BCu, sub_014E29BC);" in out, out
    assert "if (!RECOMP_RET_ELSEWHERE(0x014E304Eu)) { g_seh_ebp = ebp; sub_014E304E(); }" in out
    assert out.rstrip().endswith("return;") and "tail jmp" not in out
    plain = lift(code, known=(k, f))                       # no detour code declared: the call and its continuation, no macros
    assert "PUSH32(esp, 0x014E304Eu); g_seh_ebp = ebp; RECOMP_ABI_CALL(0x014E29BCu, sub_014E29BC);" in plain and "RECOMP_RET" not in plain
    assert "g_seh_ebp = ebp; sub_014E304E();" in plain


def test_an_argument_pushed_before_a_jump_inside_the_function_stays_a_push():
    # push 0x263EF9; jmp +2; nop; nop; ret   (the address is an argument, the jump stays in the function)
    out = lift("68f93e2600" "eb02" "9090" "c3", start=0x15FEF3, known=(0x263EF9,))
    assert "PUSH32(esp, 0x263EF9)" in out and "RECOMP_RET_ELSEWHERE" not in out


def test_unknown_k_keeps_the_tail_jump():
    k, f = 0x14E304E, 0x14E29BC
    out = lift("68" + k.to_bytes(4, "little").hex() + "e9" + rel(S + 10, f), known=(f,))
    assert "RECOMP_RET_ELSEWHERE" not in out


def test_a_call_whose_callee_returns_elsewhere_ends_the_caller():
    f = 0x14E29BC
    out = lift("e8" + rel(0x1005, f) + "c3", start=0x1000, known=(f,), cave=0x14BA000)
    assert "PUSH32(esp, 0x00001005u); RECOMP_ABI_CALL(0x014E29BCu, sub_014E29BC);" in out
    assert ("if (RECOMP_RET_ELSEWHERE(0x00001005u)) { RECOMP_RET_CHECK(0x014E29BCu, 0x00001005u); "
            "if (g_ret_va - 0x00001000u < 0x6u) { RECOMP_ITAIL(g_ret_va); } return; }") in out, out
    # the same for a callee in the game's own code: the mod keeps such helpers in its gaps (0x3DDD78)
    game = lift("e8" + rel(0x1005, 0x2000) + "c3", start=0x1000, known=(0x2000,), cave=0x14BA000)
    assert "if (RECOMP_RET_ELSEWHERE(0x00001005u)) { RECOMP_RET_CHECK(0x00002000u, 0x00001005u); if (g_ret_va" in game
    assert "RECOMP_RET" not in lift("e8" + rel(0x1005, 0x2000) + "c3", start=0x1000, known=(0x2000,))    # no tracking asked for


def test_ret_leaves_a_note():
    out = lift("c20800", start=0x1000, cave=0x14BA000)
    assert out.index("RECOMP_RET_NOTE();") < out.index("esp += 12; return;")
    assert "RECOMP_RET_NOTE" not in lift("c20800", start=0x1000)


def test_state_round_trip_compiled():
    from tools.recomp.c_fixture import compiler, command
    cc = compiler()
    if not cc:
        print("  (no C compiler: runtime part skipped)")
        return
    src = r'''
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "recomp_types.h"
ptrdiff_t g_xbox_mem_offset;
RECOMP_TLS double g_fp_stack[8]; RECOMP_TLS int g_fp_top; RECOMP_TLS uint16_t g_fp_control_word = 0x027F;
RECOMP_TLS int g_fp_cmp; RECOMP_TLS uint16_t g_fp_cc;
RECOMP_TLS RecompXmm g_xmm0, g_xmm1, g_xmm2, g_xmm3, g_xmm4, g_xmm5, g_xmm6, g_xmm7;
static uint8_t mem[1024];
int main(void) {
    static const double v[] = { 0.0, -0.0, 1.0, -2.5, 3.141592653589793, 1e300, -1e-300, 4.9e-324, 2.2250738585072014e-308 };
    uint8_t t[10]; unsigned i;
    g_xbox_mem_offset = (ptrdiff_t)(uintptr_t)mem;
    for (i = 0; i < sizeof v / sizeof v[0]; i++) { recomp_f64_to_f80(v[i], t); if (recomp_f80_to_f64(t) != v[i]) return 10 + i; }
    recomp_f64_to_f80(1.0, t); if (t[9] != 0x3F || t[8] != 0xFF || t[7] != 0x80) return __LINE__;      /* 1.0 = 3FFF 8000... */
    recomp_f64_to_f80(INFINITY, t); if (recomp_f80_to_f64(t) != INFINITY) return __LINE__;
    /* two values on the stack, a control word, an XMM register */
    g_fp_top = 6; g_fp_stack[6] = 1.5; g_fp_stack[7] = -7.25; g_xmm3.u[2] = 0xCAFEF00Du;
    recomp_fxsave(0);
    if (g_fp_top != 6 || g_fp_control_word != 0x027F) return __LINE__;                              /* FXSAVE keeps the state */
    recomp_fninit();
    if (g_fp_top != 0 || g_fp_control_word != 0x037F) return __LINE__;
    g_fp_stack[6] = 99; g_fp_stack[7] = 98; g_xmm3.u[2] = 1; g_fp_top = 3;
    recomp_fxrstor(0);
    if (g_fp_top != 6 || g_fp_control_word != 0x027F || g_fp_stack[6] != 1.5 || g_fp_stack[7] != -7.25) return __LINE__;
    if (g_xmm3.u[2] != 0xCAFEF00Du) return __LINE__;
    recomp_fnsave(512);
    if (g_fp_top != 0 || g_fp_control_word != 0x037F) return __LINE__;                              /* FNSAVE resets it */
    g_fp_stack[6] = 0; g_fp_stack[7] = 0;
    recomp_frstor(512);
    if (g_fp_top != 6 || g_fp_control_word != 0x027F || g_fp_stack[6] != 1.5 || g_fp_stack[7] != -7.25) return __LINE__;
    return 0;
}
'''
    d = tempfile.mkdtemp(prefix="fpu-state-")
    try:
        c = os.path.join(d, "t.c"); exe = os.path.join(d, "t.exe")
        open(c, "w").write(src)
        r = subprocess.run(command(cc, [c], exe, include_dirs=[str(ROOT / "templates" / "runtime")]), capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        r = subprocess.run([exe])
        assert r.returncode == 0, "runtime check failed at %d" % r.returncode
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_state_instructions_are_lifted():
    out = lift("0fae0424" "dbe3" "0fae0c24" "dd30" "dd20", start=0x1000)      # fxsave [esp]; fninit; fxrstor [esp]; fnsave [eax]; frstor [eax]
    for want in ("recomp_fxsave(esp);", "recomp_fninit();", "recomp_fxrstor(esp);", "recomp_fnsave(eax);", "recomp_frstor(eax);"):
        assert want in out, (want, out)


def test_a_jump_into_detour_code_resumes_inside_the_function():
    """`jmp cave` from game code, where the cave pushes K (in this function) and returns: the function goes on at K."""
    start, cave = 0x234640, 0x150C000
    code = "53" + "e9" + rel(start + 6, cave)               # push ebx ; jmp cave
    out = lift(code, start=start, known=(cave,), cave=0x14BA000)
    assert "RECOMP_RET_CLEAR(); sub_0150C000(); if (g_ret_va - 0x00234640u < 0x6u) { g_seh_ebp = ebp; RECOMP_ITAIL(g_ret_va); } return;" in out, out
    assert "RECOMP_RET" not in lift(code, start=start, known=(cave,))                      # no detour code declared
    game = lift("53" + "e9" + rel(start + 6, 0x2336E0), start=start, known=(0x2336E0,), cave=0x14BA000)
    assert "g_seh_ebp = ebp; sub_002336E0(); return; /* tail jmp" in game                   # game to game: a plain tail call
    inside = lift("53" + "e9" + rel(cave + 6, 0x150C100), start=cave, known=(0x150C100,), cave=0x14BA000)
    assert "g_ret_va" not in inside                                                         # detour to detour: unchanged


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("detour_calls: ALL PASS")
