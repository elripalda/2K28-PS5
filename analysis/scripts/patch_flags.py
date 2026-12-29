"""Second toolkit patch: pushfd/popfd, push-imm/ret jumps, and EFLAGS carried across function boundaries."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("templates/runtime/recomp_types.h", ("#define RECOMP_DF_STEP(n) (g_df ? -(int32_t)(n) : (int32_t)(n))\n",
"""#define RECOMP_DF_STEP(n) (g_df ? -(int32_t)(n) : (int32_t)(n))

/* EFLAGS as one word, for pushfd/popfd and for flags that are live across a
 * jump between two lifted functions. Flags are otherwise function-local, which
 * is right for compiled code but not for a code patch: a hook is entered by
 * `jmp` with the caller's flags live, saves them with pushfd, and jumps back to
 * a jcc that reads them. AF is not modelled. IF reads as set. */
extern RECOMP_TLS uint32_t g_eflags;
#define RECOMP_EFLAGS_PACK(cf, pf, zf, sf, of) \\
    (0x202u | ((cf) ? 0x001u : 0u) | ((pf) ? 0x004u : 0u) | ((zf) ? 0x040u : 0u) \\
     | ((sf) ? 0x080u : 0u) | (g_df ? 0x400u : 0u) | ((of) ? 0x800u : 0u))
"""))
sub("src/kernel/xbox_memory_layout.c", ("RECOMP_TLS int g_df = 0;\n",
 "RECOMP_TLS int g_df = 0;\n\n/* EFLAGS handed from one lifted function to the next (recomp_types.h). */\nRECOMP_TLS uint32_t g_eflags = 0x202u;\n"))
sub("tools/recomp/lifter.py",
("import struct\n", "import struct\nfrom dataclasses import replace as _dc_replace\n"),
("""        # ── Explicit carry-flag manipulation ──
""", """        # ── Flags word save and restore ──
        # The translator declares _cf and the published flags for every function
        # holding one of these. Without them (a bare Lifter) the stack still
        # has to balance.
        if m in ("pushfd", "pushf"):
            word = self.eflags_expr() or "0x202u"
            return [f"PUSH32(esp, {word}); /* {m} */"]
        if m in ("popfd", "popf"):
            return ["{ uint32_t _ef; POP32(esp, _ef); " + self.eflags_unpack("_ef")
                    + f" }} /* {m} */"]

        # ── Explicit carry-flag manipulation ──
"""),
("""    def _forced_tail(self, tail):
""", """    def eflags_expr(self):
        \"\"\"The current flags as an EFLAGS word, or None if not tracked here.\"\"\"
        if not (self.needs_dynamic_flags and self.needs_cf):
            return None
        return "RECOMP_EFLAGS_PACK(_cf, _pf, _flags, _sf, _of)"

    def eflags_unpack(self, word):
        out = f"g_df = ({word} >> 10) & 1u;"
        if self.needs_cf:
            out += f" _cf = {word} & 1u;"
        if self.needs_dynamic_flags:
            out += (f" _pf = ({word} >> 2) & 1u; _flags = ({word} >> 6) & 1u;"
                    f" _sf = ({word} >> 7) & 1u; _of = ({word} >> 11) & 1u; _fv = 15;")
        return out

    def reads_incoming_flags(self, addr):
        \"\"\"True when code at addr reads EFLAGS before writing them.\"\"\"
        if self.code_reader is None:
            return False
        known = self._flag_reads.get(addr)
        if known is not None:
            return known
        result = False
        for insn in self.code_reader(addr):
            m = insn.mnemonic
            if m in ("jecxz", "jcxz"):
                break
            if (insn.is_cond_jump and m not in ("loop",)) or m in (
                    "adc", "sbb", "rcl", "rcr", "cmc", "lahf", "pushfd", "pushf") or (
                    m.startswith("set") or m.startswith("cmov")):
                result = True
                break
            if insn.is_branch or insn.is_call or insn.is_ret or m in ("int3", "loop"):
                break
            if m in _EFLAGS_PRESERVE or m.startswith("prefetch"):
                continue
            if m.startswith("f") and "comi" not in m:
                continue
            break
        self._flag_reads[addr] = result
        return result

    def publish_flags_for(self, target):
        \"\"\"Statements handing the live flags to a jump target that reads them.\"\"\"
        word = self.eflags_expr()
        if (word is None or target is None or not self._is_external_target(target)
                or not self.reads_incoming_flags(target)):
            return []
        return [f"g_eflags = {word}; /* live into 0x{target:08X} */"]

    def _forced_tail(self, tail):
"""),
("""        self.needs_dynamic_flags = False  # Set per-function by translator (has adc/sbb)
""", """        self.needs_dynamic_flags = False  # Set per-function by translator (has adc/sbb)
        self.code_reader = None  # addr -> Instructions there; set by translator
        self._flag_reads = {}
"""),
("""                stmts.extend(lifter._snapshot_flags(
                    flag_insn, last_flag_ops, last_flag_setter))
            stmts.append(stmt)
""", """                stmts.extend(lifter._snapshot_flags(
                    flag_insn, last_flag_ops, last_flag_setter))
            stmts.extend(lifter.publish_flags_for(insns[i + consumed - 1].jump_target))
            stmts.append(stmt)
"""),
("""        # Handle jecxz/jcxz specially (not flag-based)
        if curr.mnemonic in ("jecxz", "jcxz"):
            results""", """        # `push imm32; ret` is a jump: how a code patch reaches an absolute
        # address. Lifted as written it pushes the address and returns to the
        # C caller, so the target never runs.
        target = push_ret_target(insns, i)
        if target is not None:
            jump = _dc_replace(insns[i + 1], mnemonic="jmp", jump_target=target)
            stmts.extend(lifter.publish_flags_for(target))
            if lifter._is_external_target(target):
                stmts.extend(lifter._lift_jmp(jump, []))
            else:  # no label is planned for a target inside this function
                stmts.append(f"g_seh_ebp = ebp; RECOMP_ITAIL(0x{target:08X}u); return; /* push/ret */")
            i += 2
            continue
        if curr.is_jump or curr.is_cond_jump:
            stmts.extend(lifter.publish_flags_for(curr.jump_target))

        # Handle jecxz/jcxz specially (not flag-based)
        if curr.mnemonic in ("jecxz", "jcxz"):
            results"""),
("""def lift_basic_block(lifter, bb, flag_state=None""", """def push_ret_target(insns, i):
    \"\"\"Target of a `push imm32; ret` pair at insns[i], else None.\"\"\"
    if i + 1 >= len(insns):
        return None
    push, ret = insns[i], insns[i + 1]
    if (push.mnemonic != "push" or not push.operands or push.operands[0].type != "imm"
            or not ret.is_ret or ret.operands):
        return None
    target = push.operands[0].imm & 0xFFFFFFFF
    return target if is_code_address(target) else None


def lift_basic_block(lifter, bb, flag_state=None"""),
("""published = m in {"xadd",""", """published = m in {"popfd", "popf", "xadd","""),
)
sub("tools/recomp/translator.py",
("""                             seh_epilog=seh_epilog)
        self.owned_function_starts = set()
""", """                             seh_epilog=seh_epilog)
        self.lifter.code_reader = self._code_at
        self.owned_function_starts = set()
"""),
("""        if has_conditionals:
            lines.append("    int _flags = 0, _sf = 0, _of = 0, _pf = 0;")
""", """        # A saved flags word, or flags live across a jump into or out of this
        # function, needs all of them tracked (see RECOMP_EFLAGS_PACK).
        flags_live_in = self.lifter.reads_incoming_flags(start)
        whole_eflags = (flags_live_in
                        or any(i.mnemonic in ("pushfd", "popfd", "pushf", "popf")
                               for i in instructions)
                        or self._jumps_with_live_flags(instructions, start, end))
        has_conditionals = has_conditionals or whole_eflags
        if has_conditionals:
            lines.append("    int _flags = 0, _sf = 0, _of = 0, _pf = 0;")
"""),
("        has_carry = self._function_needs_cf(instructions)\n", "        has_carry = whole_eflags or self._function_needs_cf(instructions)\n"),
("""        lines.append(f"")

        # Generate code for each basic block
""", """        if flags_live_in:
            lines.append("    " + self.lifter.eflags_unpack("g_eflags")
                         + " /* flags live on entry */")
        lines.append(f"")

        # Generate code for each basic block
"""),
("""            ft_name = self.lifter._call_target_name(fallthrough_target)
""", """            lines.extend("    " + s for s in
                         self.lifter.publish_flags_for(fallthrough_target))
            ft_name = self.lifter._call_target_name(fallthrough_target)
"""),
("""    def _func_has_prologue(self, instructions):
""", """    def _code_at(self, addr, size=64):
        \"\"\"Instructions at addr, for a short look ahead.\"\"\"
        data = self._read_func_bytes(addr, addr + size)
        return self.disasm.disassemble_function(data, addr, addr + size) if data else []

    def _jumps_with_live_flags(self, instructions, start, end):
        from .lifter import push_ret_target
        targets = {end}
        for i, insn in enumerate(instructions):
            targets.add(insn.jump_target)
            targets.add(push_ret_target(instructions, i))
        return any(t is not None and not start <= t < end
                   and self.lifter.reads_incoming_flags(t) for t in targets)

    def _func_has_prologue(self, instructions):
"""),
)
