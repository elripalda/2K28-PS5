"""Toolkit patch (src/kernel/kernel_bridge.c): an indirect call or jump to an address that holds only a jump.
Mod code keeps tables of jumps and reaches them by arithmetic: SOFTDRINK's pages jump through a table at 0x01620A20,
five bytes an entry (jmp 0x014C2174 at 0x01620A25, ...). Nothing in the code names those addresses, so no function
was translated for them, the call failed ("[ICALL] Failed to resolve VA 0x01620A25") and the page's code did not run
(MyCareer, on the way from the simulated season to Create Player). recomp_lookup_kernel is the last place every
indirect call and jump asks; it now also follows `jmp rel32`, `jmp rel8` and `push imm32; ret` found at the address in
guest memory, up to four in a row, to a function that was translated. Each address is reported once.
Usage: patch_jmp_thunk_lookup.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_bridge.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """recomp_func_t recomp_lookup_kernel(uint32_t xbox_va)
{
    if (xbox_va >= KERNEL_VA_BASE && xbox_va < KERNEL_VA_END) {
        int slot = (xbox_va - KERNEL_VA_BASE) / 4;
        if (slot >= 0 && slot < XBOX_KERNEL_THUNK_TABLE_SIZE) {
            g_kernel_dispatch_slot = slot;
            return kernel_thunk_dispatch;
        }
    }
    return NULL;
}
"""
c = """/* [jump thunk] The function behind an address that holds only a jump (see patch_jmp_thunk_lookup.py). */
recomp_func_t recomp_lookup(uint32_t xbox_va);
static recomp_func_t lookup_through_jump(uint32_t va)
{
    static uint32_t told[32];
    static int told_n;
    uint32_t from = va;
    int hop, i;

    for (hop = 0; hop < 4; hop++) {
        const uint8_t *p;
        recomp_func_t fn;
        uint32_t to;
        if (va < g_xbox_code_lo || va >= g_xbox_code_hi || g_xbox_code_hi - va < 8u)
            return NULL;
        p = (const uint8_t *)((uintptr_t)va + (uintptr_t)g_xbox_mem_offset);
        if (p[0] == 0xE9)
            to = va + 5u + ((uint32_t)p[1] | (uint32_t)p[2] << 8 | (uint32_t)p[3] << 16 | (uint32_t)p[4] << 24);
        else if (p[0] == 0xEB)
            to = va + 2u + (uint32_t)(int32_t)(int8_t)p[1];
        else if (p[0] == 0x68 && p[5] == 0xC3)
            to = (uint32_t)p[1] | (uint32_t)p[2] << 8 | (uint32_t)p[3] << 16 | (uint32_t)p[4] << 24;
        else
            return NULL;
        fn = recomp_lookup_manual(to);
        if (!fn)
            fn = recomp_lookup(to);
        if (fn) {
            for (i = 0; i < told_n; i++)
                if (told[i] == from)
                    return fn;
            if (told_n < (int)(sizeof told / sizeof told[0])) {
                told[told_n++] = from;
                fprintf(stderr, "[THUNK] 0x%08X holds a jump to 0x%08X: that function is run for it\\n", from, to);
            }
            return fn;
        }
        va = to;
    }
    return NULL;
}

recomp_func_t recomp_lookup_kernel(uint32_t xbox_va)
{
    if (xbox_va >= KERNEL_VA_BASE && xbox_va < KERNEL_VA_END) {
        int slot = (xbox_va - KERNEL_VA_BASE) / 4;
        if (slot >= 0 && slot < XBOX_KERNEL_THUNK_TABLE_SIZE) {
            g_kernel_dispatch_slot = slot;
            return kernel_thunk_dispatch;
        }
    }
    return lookup_through_jump(xbox_va);
}
"""
assert s.count(a) == 1, s.count(a)
s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
print("patched")
