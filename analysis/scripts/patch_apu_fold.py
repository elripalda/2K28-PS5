"""RECOMP_APU_MIXDOWN=fold: a stereo fold-down of the title's speaker mixbins (apu_dsp.c).

With the DSP a stub, the default mixdown puts even mixbins left and odd ones right. That is right for the pairs
(front 0/1, rear 4/5, the 3D voices' 6/7 and 8/9) and wrong for the rest: the centre speaker (2) plays in the left
channel only, the subwoofer (3) in the right only, and the reverb and effect sends (10 and up), which are inputs of
effects that do not exist here, are played dry on one side.

This game pans its 2D voices itself over five speakers (front left, centre, front right and the two rears) whatever
the console's speaker setting, and leaves the fold to the sound chip: the commentary is sent to the centre and the
front right. `fold` does what a stereo console does:

    left  = FL + 0.7071 C + 0.7071 BL + 0.5 LFE + 3D-front-left  + 0.7071 3D-rear-left
    right = FR + 0.7071 C + 0.7071 BR + 0.5 LFE + 3D-front-right + 0.7071 3D-rear-right

and leaves the effect sends out. Other titles keep the toolkit's default; this port asks for `fold` at start-up
(main_ps5.c).

RECOMP_APU_GAIN=<factor> scales the finished mix, with a soft knee above three quarters of full scale in place of
the hard clip (unset: no gain, the hard clip as before). With the 3D voices filtered (patch_apu_hrtf.py) the mix
of this game peaks about 3.5 dB under full scale, so this port asks for 1.4.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
DSP = HERE.parent.parent / "recomp/defjam-ps5/tools/xboxrecomp/src/apu/apu_dsp.c"

EDITS = [
    ("void mcpx_apu_dsp_ack_poll(MCPXAPUState *d)\n",
     "/* [apu fold] RECOMP_APU_MIXDOWN=fold: the six speaker bins and the 3D voices' four folded to stereo. */\n"
     "static int mcpx_apu_mixdown_fold(void)\n"
     "{\n"
     "    static int on = -1;\n"
     "    if (on < 0) {\n"
     "        const char *e = getenv(\"RECOMP_APU_MIXDOWN\");\n"
     "        on = e && !strcmp(e, \"fold\");\n"
     "        if (on)\n"
     "            fprintf(stderr, \"[APU] mixdown: speaker bins folded to stereo\\n\");\n"
     "    }\n"
     "    return on;\n"
     "}\n"
     "\n"
     "void mcpx_apu_dsp_ack_poll(MCPXAPUState *d)\n"),
    ("            if (mcpx_apu_mixdown_six()) {\n",
     "            if (mcpx_apu_mixdown_fold()) {\n"
     "                float c = 0.7071f * mixbins[2][i] + 0.5f * mixbins[3][i];\n"
     "                left = mixbins[0][i] + c + 0.7071f * mixbins[4][i] + mixbins[6][i] + 0.7071f * mixbins[8][i];\n"
     "                right = mixbins[1][i] + c + 0.7071f * mixbins[5][i] + mixbins[7][i] + 0.7071f * mixbins[9][i];\n"
     "            } else if (mcpx_apu_mixdown_six()) {\n"),
]

GAIN = [
    ("/* [apu fold] RECOMP_APU_MIXDOWN=fold",
     "/* [apu gain] RECOMP_APU_GAIN=<factor>: the finished mix scaled, and a soft knee in place of the hard clip. */\n"
     "static float mcpx_apu_out_gain(void)\n"
     "{\n"
     "    static float gain = -1.0f;\n"
     "    if (gain < 0.0f) {\n"
     "        const char *e = getenv(\"RECOMP_APU_GAIN\");\n"
     "        gain = (e && *e) ? (float)atof(e) : 0.0f;\n"
     "        if (gain < 0.0f || gain > 8.0f)\n"
     "            gain = 0.0f;\n"
     "        if (gain > 0.0f)\n"
     "            fprintf(stderr, \"[APU] output gain %.2f, soft knee\\n\", gain);\n"
     "    }\n"
     "    return gain;\n"
     "}\n"
     "static float apu_soft_limit(float x)\n"
     "{\n"
     "    float a = x < 0.0f ? -x : x;\n"
     "    if (a <= 0.75f)\n"
     "        return x;\n"
     "    a = (a - 0.75f) * 4.0f;                 /* t/(1+t): the slope is 1 at the knee and the curve never reaches 1 */\n"
     "    a = 0.75f + 0.25f * a / (1.0f + a);     /* (no tanhf: nothing new for the PS5 to import) */\n"
     "    return x < 0.0f ? -a : a;\n"
     "}\n"
     "\n"
     "/* [apu fold] RECOMP_APU_MIXDOWN=fold"),
    ("            /* Clamp to [-1, 1] range */\n",
     "            {\n"
     "                float og = mcpx_apu_out_gain();\n"
     "                if (og > 0.0f) {\n"
     "                    left = apu_soft_limit(left * og);\n"
     "                    right = apu_soft_limit(right * og);\n"
     "                }\n"
     "            }\n"
     "            /* Clamp to [-1, 1] range */\n"),
]


def main():
    s = DSP.read_text(encoding="utf-8")
    done = 0
    for mark, edits in (("[apu fold]", EDITS), ("[apu gain]", GAIN)):
        if mark in s:
            continue
        for a, b in edits:
            assert s.count(a) == 1, a
            s = s.replace(a, b)
        done += 1
    if not done:
        print("already applied")
        return 0
    DSP.write_text(s, encoding="utf-8", newline="\n")
    print("patched", DSP.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
