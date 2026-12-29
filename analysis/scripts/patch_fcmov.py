"""Toolkit patch: FCMOVcc (copy st(i) to st(0) on a condition) and FICOM/FICOMP were lifted to a comment, so every
min/max written with them kept its old value. FCMOVcc now takes its condition the way CMOVcc does, and counts as a flag
reader everywhere CMOVcc does. Usage: patch_fcmov.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1]) / "tools/recomp"


def patch(name, pairs):
    p = root / name; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (name, s.count(a), a)
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("lifter.py", [
    ('''def _make_cmovcc_cond(cmov_mnemonic, flag_setter, flag_ops):
''', '''def flag_read_jcc(m):
    """The jcc with the condition a SETcc, CMOVcc or FCMOVcc reads, else None."""
    if m.startswith("fcmov"):
        return {"u": "jp", "nu": "jnp", "nb": "jae", "nbe": "ja"}.get(m[5:], "j" + m[5:])
    for prefix in ("set", "cmov"):
        if m.startswith(prefix) and "j" + m[len(prefix):] in COND_MAP:
            return "j" + m[len(prefix):]
    return None


def _make_cmovcc_cond(cmov_mnemonic, flag_setter, flag_ops):
'''),
    ('''                    m.startswith("set") or m.startswith("cmov")):
''', '''                    m.startswith(("set", "cmov", "fcmov"))):
'''),
    ('''    def _lift_fpu(self, insn, m, ops):
''', '''    def _lift_fcmov(self, m, ops, cond):
        """FCMOVcc: st(0) = st(i) when the condition holds; nothing is popped."""
        src = self._st_expr(self._st_index(ops[-1].reg))
        return f"if ({cond}) fp_top() = {src}; /* {m} */"

    def _lift_fpu(self, insn, m, ops):
'''),
    ('''        if m in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp"):
''', '''        if m.startswith("fcmov") and ops:
            cond = (_dynamic_condition(flag_read_jcc(m), self.needs_cf)
                    if self.needs_dynamic_flags else "_flags")
            return [self._lift_fcmov(m, ops, cond)]
        if m in ("ficom", "ficomp") and ops and ops[0].type == "mem":
            smem = _smem_accessor(ops[0].mem_size)
            pop = " fp_pop();" if m == "ficomp" else ""
            return [f"g_fp_cmp = RECOMP_FCMP(fp_top(), (double){smem}({_fmt_mem(ops[0])}));"
                    f" g_fp_cc = RECOMP_FCMP_CC(g_fp_cmp);{pop} /* {m} {insn.op_str} */"]
        if m in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp"):
'''),
    ('''        # NEG sets CF when its operand is nonzero. Preserve that value when
''', '''        if (curr.mnemonic.startswith("fcmov") and curr.operands
                and (last_flag_setter or (condition_overrides and curr.address in condition_overrides))):
            result = condition(flag_read_jcc(curr.mnemonic))
            if result and result[0]:
                stmts.append(lifter._lift_fcmov(curr.mnemonic, curr.operands, result[0]))
                i += 1
                continue

        # NEG sets CF when its operand is nonzero. Preserve that value when
'''),
])
patch("translator.py", [
    ('''    from .lifter import _EFLAGS_PRESERVE, flag_condition
''', '''    from .lifter import _EFLAGS_PRESERVE, flag_condition, flag_read_jcc
'''),
    ('''        if m.startswith("set") or m.startswith("cmov"):
            consumer = insn
''', '''        if m.startswith(("set", "cmov", "fcmov")):
            consumer = insn
'''),
    ('''        jcc = m if consumer.is_cond_jump else "j" + m[3 if m.startswith("set") else 4:]
''', '''        jcc = m if consumer.is_cond_jump else flag_read_jcc(m)
'''),
    ('''                cc = m[4:]
''', '''                cc = m[4:]
            elif m.startswith("fcmov"):
                cc = m[5:]
'''),
    ('''                        or m.startswith(("set", "cmov"))
''', '''                        or m.startswith(("set", "cmov", "fcmov"))
'''),
    ('''            or insn.mnemonic.startswith("cmov")
''', '''            or insn.mnemonic.startswith(("cmov", "fcmov"))
'''),
])
