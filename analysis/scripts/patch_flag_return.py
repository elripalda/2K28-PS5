"""Toolkit patch: flags as a return value. Hand-written code often ends in cmp/ret and the caller branches on the result;
some of it also expects the callee to read or keep the caller's flags. Lifted functions keep flags in locals, so both were lost.
One pass finds the calls whose flags are read afterwards; those callees (and what they tail-jump to) publish at ret."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b; s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:90], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("tools/recomp/lifter.py",
("""        self._flag_reads = {}
""", """        self._flag_reads = {}
        self.flag_returners = set()     # functions whose flags a caller reads
        self.flag_return_sites = set()  # the calls it reads them after
"""),
("""    def reads_incoming_flags(self, addr):
        \"\"\"True when code at addr reads EFLAGS before writing them.\"\"\"
        if self.code_reader is None:
            return False
        known = self._flag_reads.get(addr)
        if known is not None:
            return known
        result = False
        self._flag_reads[addr] = False  # a jump loop reads nothing
        code = list(self.code_reader(addr))
""", """    def reads_incoming_flags(self, addr, returned=False):
        \"\"\"True when code at addr reads EFLAGS before writing them.

        Returning counts as reading in a function whose caller looks at the
        flags (returned, or addr in flag_returners).
        \"\"\"
        if self.code_reader is None:
            return False
        returned = returned or addr in self.flag_returners
        key = (addr, True) if returned else addr
        known = self._flag_reads.get(key)
        if known is not None:
            return known
        result = False
        self._flag_reads[key] = False  # a jump loop reads nothing
        code = list(self.code_reader(addr))
"""),
("""                result = self.reads_incoming_flags(onward)
                break
""", """                result = self.reads_incoming_flags(onward, returned)
                break
            if insn.is_ret:
                result = returned
                break
"""),
("""            if m.startswith("f") and "comi" not in m:
                continue
            break
        self._flag_reads[addr] = result
        return result
""", """            if m.startswith("f") and "comi" not in m:
                continue
            break
        else:
            result = returned and bool(code)  # undecided: passing them is safe
        self._flag_reads[key] = result
        return result

    def flags_into_call(self, insn):
        \"\"\"Statements before a call whose callee may read or keep the flags.\"\"\"
        word = self.eflags_expr()
        if word is None or not insn.call_target or not (
                insn.address in self.flag_return_sites
                or self.reads_incoming_flags(insn.call_target)):
            return []
        return [f"g_eflags = {word}; /* flags into 0x{insn.call_target:08X} */"]

    def flags_from_call(self, insn):
        \"\"\"Statements after a call whose flags the caller goes on to read.\"\"\"
        if insn.address not in self.flag_return_sites or self.eflags_expr() is None:
            return []
        return ["_cf = g_eflags & 1u; _pf = (g_eflags >> 2) & 1u; _flags = (g_eflags >> 6) & 1u;"
                " _sf = (g_eflags >> 7) & 1u; _of = (g_eflags >> 11) & 1u; _fv = 15;"
                f" /* flags returned by 0x{insn.call_target:08X} */"]

    def flags_at_ret(self):
        word = self.eflags_expr()
        if word is None or self.func_start not in self.flag_returners:
            return []
        return [f"g_eflags = {word}; /* flags are part of the result */"]
"""),
("""                    stmts.append(f"_flags = ({zf[0]}) ? 1 : 0;"
                                 " /* ZF in: a zero count keeps it */")
        stmts.extend(results)
""", """                    stmts.append(f"_flags = ({zf[0]}) ? 1 : 0;"
                                 " /* ZF in: a zero count keeps it */")
        if curr.is_ret:
            stmts.extend(lifter.flags_at_ret())
        elif curr.is_call:
            stmts.extend(lifter.flags_into_call(curr))
        stmts.extend(results)
        if curr.is_call:
            returned = lifter.flags_from_call(curr)
            if returned:
                stmts.extend(returned)
                last_flag_setter, last_flag_ops = None, []
"""),
)
sub("tools/recomp/translator.py",
("""        self._ownership_ready = False

    def discover_static""", """        self._ownership_ready = False
        self._returned_flags_known = False

    def discover_static"""),
("""    def _jumps_with_live_flags(self, instructions, start, end):
""", """    def find_returned_flags(self):
        \"\"\"Find the calls whose flags are read afterwards, and their callees.

        Fills lifter.flag_return_sites and lifter.flag_returners. A callee's
        flags can come from a function it jumps to, or from its own last call,
        so those are followed too.
        \"\"\"
        import capstone
        from .lifter import _EFLAGS_PRESERVE, push_ret_target
        self._returned_flags_known = True
        lf = self.lifter
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

        def number(text):
            return int(text, 16) if text.startswith("0x") else None

        def read_after(code, i, end, returned):
            \"\"\"Are the flags left by code[i] read before they are written?\"\"\"
            for j in range(i + 1, len(code)):
                _, _, m, ops = code[j]
                if ((m[0] == "j" and m not in ("jmp", "jecxz", "jcxz"))
                        or m.startswith(("set", "cmov"))
                        or m in ("adc", "sbb", "rcl", "rcr", "cmc", "lahf", "pushfd", "pushf")):
                    return True
                if m == "jmp":
                    to = number(ops)
                    return to is not None and lf.reads_incoming_flags(to, returned)
                if m == "push" and j + 1 < len(code) and code[j + 1][2] == "ret" and not code[j + 1][3]:
                    to = number(ops)
                    if to is not None:
                        return lf.reads_incoming_flags(to, returned)
                if m == "ret":
                    return returned
                if m in ("call", "int3", "loop", "jecxz", "jcxz"):
                    return False
                if not (m in _EFLAGS_PRESERVE or (m[0] == "f" and "comi" not in m)):
                    return False
            return lf.reads_incoming_flags(end, returned)

        def listing(start):
            end = self.func_db[start].get("end", start)
            raw = self._read_func_bytes(start, end)
            return (list(md.disasm_lite(raw, start)) if raw else []), end

        def scan(start, returned):
            code, end = listing(start)
            for i, (addr, _, m, ops) in enumerate(code):
                if m == "call":
                    to = number(ops)
                    if to is not None and read_after(code, i, end, returned):
                        lf.flag_return_sites.add(addr)
                        found.add(to)
            return code, end

        found = set()
        for start in self.func_db:
            scan(start, False)
        while found - lf.flag_returners:
            start = (found - lf.flag_returners).pop()
            lf.flag_returners.add(start)
            if start not in self.func_db:
                continue
            code, end = scan(start, True)
            for i, (addr, _, m, ops) in enumerate(code):
                to = number(ops) if m[0] == "j" else None
                if m == "push" and i + 1 < len(code) and code[i + 1][2] == "ret" and not code[i + 1][3]:
                    to = number(ops)
                if to is not None and not start <= to < end and to in self.func_db:
                    found.add(to)
            if code and code[-1][2] not in ("ret", "jmp", "int3") and end in self.func_db:
                found.add(end)
        lf._flag_reads.clear()

    def _calls_with_live_flags(self, instructions):
        lf = self.lifter
        return any(i.address in lf.flag_return_sites
                   or (i.call_target and lf.reads_incoming_flags(i.call_target))
                   for i in instructions if i.is_call)

    def _jumps_with_live_flags(self, instructions, start, end):
"""),
("""        flags_live_in = self.lifter.reads_incoming_flags(start)
""", """        if not self._returned_flags_known:
            self.find_returned_flags()
        flags_live_in = self.lifter.reads_incoming_flags(start)
"""),
("""                        or self._jumps_with_live_flags(instructions, start, end))
""", """                        or start in self.lifter.flag_returners
                        or self._calls_with_live_flags(instructions)
                        or self._jumps_with_live_flags(instructions, start, end))
"""),
)
