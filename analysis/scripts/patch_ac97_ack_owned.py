"""The drawing thread stops polling AC'97 registers that the port answers by fault (xbox_memory_layout.c).

The thread that runs the game's graphics commands also clears the "reset" bit of nine AC'97 bus-master control
registers on every pass of its loop, for titles whose reset handshake waits on plain memory. This port traps those
two pages instead (port/src/hooks/ac97_bm.c: a reset written there never reads back set), so each of the nine reads
was a fault: a signal, a decoded instruction and a return, nine times a pass. Counted in the Ubuntu copy during
play: about 30,000 a second, and 200,000 to 440,000 a second in the menus where the loop has less else to do. The
profile had 5.5% of that thread inside the fault handler itself, before the kernel's share of delivering each signal.

A port that owns the pages sets g_ac97_cr_owned and the loop leaves them alone.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "recomp/defjam-ps5/tools/xboxrecomp/src/kernel/xbox_memory_layout.c"

EDITS = [
    ("static void *g_ac97_page = NULL;      /* host address of the trapped page */\n",
     "static void *g_ac97_page = NULL;      /* host address of the trapped page */\n"
     "/* [ac97 owned] Set by a port whose own handler answers the AC'97 bus-master pages (they are unmapped, and a reset\n"
     " * never reads back set there): the ack loop's reads of them would each be a fault. */\n"
     "volatile LONG g_ac97_cr_owned;\n"),
    ("        if (g_mcpx_regs) {\n"
     "            static const uint32_t AC97_CR[] = {\n",
     "        if (g_mcpx_regs && !g_ac97_cr_owned) {\n"
     "            static const uint32_t AC97_CR[] = {\n"),
]


def main():
    s = SRC.read_text(encoding="utf-8")
    if "[ac97 owned]" in s:
        print("already applied")
        return 0
    for a, b in EDITS:
        assert s.count(a) == 1, a[:60]
        s = s.replace(a, b)
    SRC.write_text(s, encoding="utf-8", newline="\n")
    print("patched", SRC.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
