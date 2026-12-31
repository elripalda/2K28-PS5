"""RECOMP_APU_LEVEL=<seconds>: how long the audio reports go on, and which headroom each mixbin has.

The per-second output line and the five-second voice and routing report stopped after 120 seconds, which is before
this game reaches its first menu. A number above 1 is now the span in seconds; RECOMP_APU_LEVEL=1 keeps the old 120
(and 600 for the peak line). The routing report also prints the HRTF headroom and each mixbin's headroom: the gains it
lists already include them, so this says how much of a gain is the title's volume. For 2D voices it adds every
send as the title set it (bin and raw volume), silent ones too. Diagnostics only.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
APU = HERE.parent.parent / "recomp/defjam-ps5/tools/xboxrecomp/src/apu"
CORE = APU / "apu_core.c"
VP = APU / "apu_vp.c"

SPAN = ("s_level_span", [
    ("            level = getenv(\"RECOMP_APU_LEVEL\") != NULL;\n",
     "            level = getenv(\"RECOMP_APU_LEVEL\") != NULL;\n"
     "            if (level && atoi(getenv(\"RECOMP_APU_LEVEL\")) > 1)\n"
     "                s_level_span = atoi(getenv(\"RECOMP_APU_LEVEL\"));\n"),
    ("        static int peak, periods;\n",
     "        static int peak, periods;\n"
     "        static int s_level_span;          /* RECOMP_APU_LEVEL=<seconds>: how long the reports go on */\n"),
    ("            if (lines++ < 600)\n", "            if (lines++ < (s_level_span ? s_level_span : 600))\n"),
    ("            if (lines % 5 == 1 && lines < 120) {\n",
     "            if (lines % 5 == 1 && lines < (s_level_span ? s_level_span : 120)) {\n"),
])

HEADROOM = ("headroom: hrtf", [
    ("                mcpx_apu_vp_dump_routing();\n",
     "                mcpx_apu_vp_dump_routing();\n"
     "                {\n"
     "                    char hb[160]; int hn = 0, hi;\n"
     "                    for (hi = 0; hi < 32; hi++)\n"
     "                        hn += snprintf(hb + hn, sizeof hb - (size_t)hn, \"%d\", d->vp.submix_headroom[hi]);\n"
     "                    fprintf(stderr, \"[APU]   headroom: hrtf %d (bins %d %d %d %d), mixbins 0..31 %s\\n\",\n"
     "                            d->vp.hrtf_headroom, d->vp.hrtf_submix[0], d->vp.hrtf_submix[1],\n"
     "                            d->vp.hrtf_submix[2], d->vp.hrtf_submix[3], hb);\n"
     "                }\n"),
])


RAW = ("raw volume", [
    ("struct apu_route { double energy; float gain; uint8_t bin; };\n",
     "struct apu_route { double energy; float gain; uint8_t bin; uint16_t vol; uint8_t seen; };\n"),
    ("            if (g_apu_route[v][b].energy > 0.0) {\n"
     "                fprintf(stderr, \"[APU]   route voice 0x%02X slot %d -> bin %d gain %.3f energy %.1f%c\",\n"
     "                        v, b, g_apu_route[v][b].bin, g_apu_route[v][b].gain,\n"
     "                        g_apu_route[v][b].energy, 10);\n"
     "                g_apu_route[v][b].energy = 0.0;\n"
     "            }\n",
     "            if (g_apu_route[v][b].energy > 0.0) {\n"
     "                fprintf(stderr, \"[APU]   route voice 0x%02X slot %d -> bin %d gain %.3f energy %.1f%c\",\n"
     "                        v, b, g_apu_route[v][b].bin, g_apu_route[v][b].gain,\n"
     "                        g_apu_route[v][b].energy, 10);\n"
     "                g_apu_route[v][b].energy = 0.0;\n"
     "                if (v >= 64) {      /* a 2D voice: all eight sends as the title set them (raw volume: 0 loudest, 0xFFF silent) */\n"
     "                    char rb[128]; int rn = 0, k;\n"
     "                    for (k = 0; k < 8; k++)\n"
     "                        rn += snprintf(rb + rn, sizeof rb - (size_t)rn, \" %d:%03X\", g_apu_route[v][k].bin, g_apu_route[v][k].vol);\n"
     "                    if (!g_apu_route[v][0].seen++ || b == 0)\n"
     "                        fprintf(stderr, \"[APU]     voice 0x%02X sends, bin:raw volume%s%c\", v, rb, 10);\n"
     "                }\n"
     "            }\n"),
    ("                g_apu_route[v][b].gain = g;\n",
     "                g_apu_route[v][b].gain = g;\n"
     "                g_apu_route[v][b].vol = vol[b];\n"),
])

FILES = [(CORE, SPAN), (CORE, HEADROOM), (VP, RAW)]


def main():
    done = 0
    for src, (mark, edits) in FILES:
        s = src.read_text(encoding="utf-8")
        if mark in s:
            continue
        for a, b in edits:
            assert s.count(a) == 1, a
            s = s.replace(a, b)
        src.write_text(s, encoding="utf-8", newline="\n")
        print("patched", src.name, "(" + mark + ")")
        done += 1
    if not done:
        print("already applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
