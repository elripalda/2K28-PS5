"""Toolkit patch: `push K; ret` where other branches of the function return through the same `ret`.
SOFTDRINK's hook at 0x01577F0B (in front of the retail function at 0x0006C080) is

    test ecx, ecx / je L / cmp dword [0x14FF750], 0 / jne L / mov eax, [ecx+0x100] / push 0x0006C08A / L: ret

so the `ret` begins a block of its own and the pair was not seen as the jump it is: the address was pushed, the `ret`
took it as a return address, nothing ran 0x0006C08A, and the hooked function's caller got the stack back 4 bytes low.
MyNFL's owner page and every contract negotiation go through it; the game left through its own exit a moment later.
The hook at 0x0160426D has the same shape. Now a `push K` that ends its block in front of a bare `ret` is the jump.
Apply after patch_flags.py. Usage: patch_push_ret_split.py <toolkit>"""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:70], s.count(a))
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("tools/recomp/lifter.py",
 ("""        self.code_reader = None  # addr -> Instructions there; set by translator
""", """        self.code_reader = None  # addr -> Instructions there; set by translator
        # `push K` that ends a block in front of a bare `ret` -> K, for the function being lifted. [push/ret split]
        self.push_ret_split = {}
"""),
 ("""        target = push_ret_target(insns, i)
        if target is not None:
            jump = _dc_replace(insns[i + 1], mnemonic="jmp", jump_target=target)
            stmts.extend(lifter.publish_flags_for(target))
            if lifter._is_external_target(target):
                stmts.extend(lifter._lift_jmp(jump, []))
            else:  # no label is planned for a target inside this function
                stmts.append(f"g_seh_ebp = ebp; RECOMP_ITAIL(0x{target:08X}u); return; /* push/ret */")
            i += 2
            continue
""", """        target = push_ret_target(insns, i)
        alone = False
        if target is None and i + 1 == len(insns):
            # [push/ret split] the `ret` of the pair begins the next block: other branches return through it
            target = lifter.push_ret_split.get(curr.address)
            alone = target is not None
        if target is not None:
            jump = _dc_replace(curr if alone else insns[i + 1], mnemonic="jmp", jump_target=target)
            stmts.extend(lifter.publish_flags_for(target))
            if lifter._is_external_target(target):
                stmts.extend(lifter._lift_jmp(jump, []))
            else:  # no label is planned for a target inside this function
                stmts.append(f"g_seh_ebp = ebp; RECOMP_ITAIL(0x{target:08X}u); return; /* push/ret */")
            i += 1 if alone else 2
            continue
"""))
sub("tools/recomp/translator.py",
 ("""        # Generate code for each basic block
        # Create a set of addresses that need labels
        label_addrs = set()
""", """        # [push/ret split] a `push K; ret` pair is found in the function's own list of instructions, since a `ret`
        # that other branches jump to begins a block of its own. Only where the two are next to each other in memory.
        from .lifter import push_ret_target as _push_ret_target
        self.lifter.push_ret_split = {
            instructions[i].address: t for i in range(len(instructions) - 1)
            if instructions[i].address + instructions[i].size == instructions[i + 1].address
            for t in [_push_ret_target(instructions, i)] if t is not None}

        # Generate code for each basic block
        # Create a set of addresses that need labels
        label_addrs = set()
"""))
