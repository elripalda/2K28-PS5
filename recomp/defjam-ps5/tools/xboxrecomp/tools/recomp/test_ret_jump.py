"""A detour that ends in `push F; ret` has jumped to F: after the call, F is run and returns for it. Compiled and run.
Run: python -m tools.recomp.test_ret_jump"""
import os, shutil, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = r'''
#define RECOMP_GENERATED_CODE 1
#define RECOMP_RET_TRACK 1
#define RECOMP_CAVE_BASE 0x014BA000u
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "recomp_types.h"
ptrdiff_t g_xbox_mem_offset;
RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp, g_ebx, g_esi, g_edi, g_ebp, g_eflags;
RECOMP_TLS uint32_t g_ret_va, g_ret_at, g_seh_ebp; RECOMP_TLS int g_ret_low;
static uint8_t mem[4096];
static int ran_original, ran_detour;
/* the original function at 0x002DAF10: one stack argument, cleaned by it */
static void sub_002DAF10(void) { ran_original++; eax = MEM32(esp + 4) + 1; RECOMP_RET_NOTE(); esp += 8; }
/* the detour at 0x0150C01F: push 0x002DAF10; (its own work); ret */
static void sub_0150C01F(void) { PUSH32(esp, 0x002DAF10u); ran_detour++; RECOMP_RET_NOTE(); esp += 4; }
/* a detour that returns as a call does */
static void sub_0150D000(void) { ran_detour++; eax = 7; RECOMP_RET_NOTE(); esp += 4; }
/* a game function that calls something and then runs off its end: its note is stale, the slot the same */
static void sub_00300010(void) { RECOMP_RET_NOTE(); esp += 4; }
static void sub_00300000(void) { PUSH32(esp, 0x00300005u); sub_00300010(); }
/* a helper that leaves a value on its caller's stack and returns to the call site */
static void sub_014EE9E3(void) { uint32_t k = MEM32(esp); MEM32(esp) = 99; PUSH32(esp, k); RECOMP_RET_NOTE(); esp += 4; }
/* the same, by taking the return address into a register: pop eax; push value; jmp eax */
static void sub_01564C80(void) { uint32_t k; POP32(esp, k); PUSH32(esp, 0x4336E148u); RECOMP_ITAIL(k); }
/* [wide] a retail function whose first instruction jumps to a detour that calls in disguise: push K; push F; ret */
static int ran_after, ran_rest; static uint32_t seen_ebp;
static void sub_002BEC20(void) { ran_original++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0150E643(void) { ran_after++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0150E638(void) { PUSH32(esp, 0x0150E643u); sub_002BEC20(); }
static void sub_002BF8A0(void) { RECOMP_RET_CLEAR(); sub_0150E638(); }
/* [wide] a detour with a frame of its own that calls into the middle of a retail function: push K; push esi; push T; ret */
static void sub_0031A4B8(void) { esp += 4; RECOMP_RET_NOTE(); esp += 4; }
static void sub_015E549A(void) { esp += 16; ran_after++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_015E53FC(void) { esp -= 16; PUSH32(esp, 0x015E549Au); PUSH32(esp, 1); sub_0031A4B8(); }
/* [wide] a wrapper that writes its second half over the return address and jumps to the function it wraps:
 * mov [esp], K; jmp F. K does its work and jumps to the call site, here the rest of the caller down to its own ret */
static void sub_0010B280(void) { ran_original++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0010B95F(void) { ran_rest++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_01563041(void) { ran_after++; seen_ebp = g_seh_ebp; sub_0010B95F(); }
static void sub_01563760(void) { MEM32(esp) = 0x01563041u; g_seh_ebp = 7; sub_0010B280(); }
static int failed;
void recomp_icall_fail_log(uint32_t va) { (void)va; failed++; }
recomp_func_t recomp_lookup_manual(uint32_t va) { (void)va; return 0; }
recomp_func_t recomp_lookup_kernel(uint32_t va) { (void)va; return 0; }
uint32_t g_xbox_code_lo = 0x100, g_xbox_code_hi = 0x1000;
recomp_func_t recomp_lookup(uint32_t va) { return va == 0x0150E643u ? sub_0150E643 : va == 0x015E549Au ? sub_015E549A : va == 0x01563041u ? sub_01563041 : va == 0x002DAF10u ? sub_002DAF10 : va == 0x00200009u ? sub_0150D000 : va == 0x00300005u ? sub_0150D000 : 0; }
int main(void) {
    g_xbox_mem_offset = (ptrdiff_t)(uintptr_t)mem;
    /* call 0x0150C01F with one argument: the original runs and the stack ends where a call leaves it */
    esp = 2048; PUSH32(esp, 41); PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x0150C01Fu, sub_0150C01F);
    if (ran_detour != 1 || ran_original != 1 || eax != 42 || esp != 2048) return 1;
    if (RECOMP_RET_ELSEWHERE(0x00200005u)) return 2;                 /* it did return to the call site */
    /* an ordinary detour call is left alone */
    esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x0150D000u, sub_0150D000);
    if (ran_detour != 2 || ran_original != 1 || eax != 7 || esp != 2048) return 3;
    /* game code that left the same picture behind (a stale note) is not resumed */
    esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x00300000u, sub_00300000);
    if (ran_detour != 2 || esp != 2044) return 4;
    /* ... even when the call site is itself a known entry */
    esp = 2048; PUSH32(esp, 0x00200009u); RECOMP_ABI_CALL(0x014EE9E3u, sub_014EE9E3);
    if (ran_detour != 2 || esp != 2044 || MEM32(esp) != 99) return 5;
    /* jumps back to its caller, with a value left on the stack */
    MEM8(0x200 - 5) = 0xE8; eax = 1234; esp = 2048; PUSH32(esp, 0x200u); RECOMP_ABI_CALL(0x01564C80u, sub_01564C80);
    if (failed || esp != 2044 || MEM32(esp) != 0x4336E148u) return 6;
    if (RECOMP_RET_ELSEWHERE(0x200u)) return 7;
    /* an address with no call before it is still a failed jump */
    esp = 2048; PUSH32(esp, 0x300u); RECOMP_ABI_CALL(0x01564C80u, sub_01564C80);
    if (failed != 1) return 8;
    /* [wide] the call in disguise behind a retail function's first jump: its second half runs, the stack is whole */
    ran_original = 0; esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x002BF8A0u, sub_002BF8A0);
    if (ran_original != 1 || ran_after != 1 || esp != 2048) return 9;
    if (RECOMP_RET_ELSEWHERE(0x00200005u)) return 10;
    /* [wide] ... and from under a frame: the detour's own end runs and takes the frame down */
    esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x015E53FCu, sub_015E53FC);
    if (ran_after != 2 || esp != 2048) return 11;
    if (RECOMP_RET_ELSEWHERE(0x00200005u)) return 12;
    /* [wide] the return address written over: the second half runs with the caller's frame pointer, then the rest of
     * the caller, whose own ret is what the call is left with (the caller sees a return elsewhere and returns) */
    ran_original = 0; esp = 2048; PUSH32(esp, 0x00200005u);                 /* the caller's own return address */
    g_seh_ebp = 0x1234; PUSH32(esp, 0x0010B95Fu); RECOMP_ABI_CALL(0x01563760u, sub_01563760);
    if (ran_original != 1 || ran_after != 3 || ran_rest != 1 || seen_ebp != 0x1234 || esp != 2048) return 13;
    if (!RECOMP_RET_ELSEWHERE(0x0010B95Fu) || g_ret_va != 0x00200005u) return 14;
    return 0;
}
'''


def test_compiled():
    from tools.recomp.c_fixture import compiler, command
    cc = compiler()
    if not cc:
        print("  (no C compiler: skipped)")
        return
    d = tempfile.mkdtemp(prefix="ret-jump-")
    try:
        c = os.path.join(d, "t.c"); exe = os.path.join(d, "t.exe")
        open(c, "w").write(SRC)
        r = subprocess.run(command(cc, [c], exe, include_dirs=[str(ROOT / "templates" / "runtime")]), capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        r = subprocess.run([exe])
        assert r.returncode == 0, "check %d failed" % r.returncode
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_compiled(); print("ret_jump: ALL PASS")
