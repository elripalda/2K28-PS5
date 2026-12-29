"""Toolkit patch: flags that are live through a jump to a jump. A hook compares, jumps (jmp or push/ret) to the game's
patched entry, which is itself a jmp to the next hook, and that one reads the flags: the hop in between has to pass them on."""
import sys, pathlib
R = pathlib.Path(sys.argv[1]); p = R / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def sub(a, c):
    global s
    assert s.count(a) == 1, (a[:80], s.count(a)); s = s.replace(a, c)
sub("""        result = False
        for insn in self.code_reader(addr):
            m = insn.mnemonic
            if m in ("jecxz", "jcxz"):
                break
""", """        result = False
        self._flag_reads[addr] = False  # a jump loop reads nothing
        code = list(self.code_reader(addr))
        for i, insn in enumerate(code):
            m = insn.mnemonic
            if m in ("jecxz", "jcxz"):
                break
            onward = (push_ret_target(code, i) if m == "push" else
                      insn.jump_target if m == "jmp" else None)
            if onward is not None:  # a jump to code that reads them
                result = self.reads_incoming_flags(onward)
                break
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
