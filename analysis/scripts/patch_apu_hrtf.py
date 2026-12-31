"""The 3D voices' HRTF filter, as the title programs it (apu_vp.c).

DirectSound gives each 3D voice a head-related filter (31 taps for each ear and a delay between the ears) through
NV1BA0_PIO_SET_VOICE_TAR_HRTF; the voice processor runs the voice through it before the mix. The toolkit carries
xemu's filter but had it switched off in its settings stub (xemu itself has it on by default), so 3D voices went into
the mix unfiltered: louder than the title balanced them against its 2D voices (commentary, music), and with no left
and right of their own.

The filter has two outputs, one for each ear, and the mix took the left one for every send of a mono voice (xemu's
own mix into the mixbins does the same; its default, the voice monitor, uses both). The four HRTF mixbins come in the
order left, left, right, right (DirectSound sets 6, 8, 7, 9: front left, rear left, front right, rear right), so
the first two now take the left ear and the other two the right ear. Without that every 3D voice sat in the middle.

RECOMP_APU_HRTF=0 or 1 decides; unset it is off, as before, and this port sets 1 at start-up. The routing report (RECOMP_APU_LEVEL) counts how many 3D
voice frames had a filter and how many did not.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
VP = HERE.parent.parent / "recomp/defjam-ps5/tools/xboxrecomp/src/apu/apu_vp.c"
DEFAULT_ON = 0      # the toolkit's own default stays off; this port asks for it at start-up (main_ps5.c)

EARS = [
    ("    /* Mix into bins */\n"
     "    for (int b = 0; b < 8; b++) {\n"
     "        float g = ea_value;\n"
     "        float hr;\n",
     "    /* Mix into bins */\n"
     "    for (int b = 0; b < 8; b++) {\n"
     "        float g = ea_value;\n"
     "        float hr;\n"
     "        /* [apu hrtf ears] the filter's left ear feeds the first two HRTF mixbins, its right ear the other two */\n"
     "        unsigned int sch = (hrtf_ears && b < 4) ? (unsigned int)(b >> 1) : (unsigned int)b % channels;\n"),
    ("            mixbins[bin[b]][i] += g * samples[i][b % channels];\n",
     "            mixbins[bin[b]][i] += g * samples[i][sch];\n"),
    ("                    e += (double)samples[i][b % channels] * samples[i][b % channels];\n",
     "                    e += (double)samples[i][sch] * samples[i][sch];\n"),
    ("    /* HRTF processing for 3D voices */\n",
     "    /* HRTF processing for 3D voices */\n"
     "    int hrtf_ears = 0;\n"),
    ("            if (apu_hrtf_on())\n"
     "                hrtf_filter_process(&d->vp.filters[v].hrtf, samples, samples);\n",
     "            if (apu_hrtf_on()) {\n"
     "                hrtf_filter_process(&d->vp.filters[v].hrtf, samples, samples);\n"
     "                hrtf_ears = 1;\n"
     "            }\n"),
]

EDITS = [
    ("struct apu_route g_apu_route[MCPX_HW_MAX_VOICES][8];\n",
     "struct apu_route g_apu_route[MCPX_HW_MAX_VOICES][8];\n"
     "/* [apu hrtf] RECOMP_APU_HRTF=0/1: the 3D voices' head-related filter. Counted for the routing report. */\n"
     "unsigned long long g_apu_hrtf_frames, g_apu_plain3d_frames;\n"
     "static int apu_hrtf_on(void)\n"
     "{\n"
     "    static int on = -1;\n"
     "    if (on < 0) {\n"
     "        const char *e = getenv(\"RECOMP_APU_HRTF\");\n"
     "        on = (e && *e) ? (atoi(e) != 0) : %d;\n"
     "        fprintf(stderr, \"[APU] HRTF filter for 3D voices: %%s\\n\", on ? \"on\" : \"off\");\n"
     "    }\n"
     "    return on;\n"
     "}\n" % DEFAULT_ON),
    ("    if (v < MCPX_HW_MAX_3D_VOICES && g_config.audio.hrtf) {\n"
     "        uint16_t hrtf_handle =\n"
     "            (uint16_t)voice_get_mask(d, v, NV_PAVS_VOICE_CFG_HRTF_TARGET,\n"
     "                                     NV_PAVS_VOICE_CFG_HRTF_TARGET_HANDLE);\n"
     "        if (hrtf_handle != HRTF_NULL_HANDLE) {\n"
     "            hrtf_filter_process(&d->vp.filters[v].hrtf, samples, samples);\n"
     "        }\n"
     "    }\n",
     "    if (v < MCPX_HW_MAX_3D_VOICES) {\n"
     "        uint16_t hrtf_handle =\n"
     "            (uint16_t)voice_get_mask(d, v, NV_PAVS_VOICE_CFG_HRTF_TARGET,\n"
     "                                     NV_PAVS_VOICE_CFG_HRTF_TARGET_HANDLE);\n"
     "        if (hrtf_handle != HRTF_NULL_HANDLE) {\n"
     "            g_apu_hrtf_frames++;\n"
     "            if (apu_hrtf_on())\n"
     "                hrtf_filter_process(&d->vp.filters[v].hrtf, samples, samples);\n"
     "        } else {\n"
     "            g_apu_plain3d_frames++;\n"
     "        }\n"
     "    }\n"),
    ("void mcpx_apu_vp_dump_routing(void)\n{\n",
     "void mcpx_apu_vp_dump_routing(void)\n{\n"
     "    fprintf(stderr, \"[APU]   3D voice frames with an HRTF filter set %llu, without %llu (filter %s)\\n\",\n"
     "            g_apu_hrtf_frames, g_apu_plain3d_frames, apu_hrtf_on() ? \"on\" : \"off\");\n"
     "    g_apu_hrtf_frames = g_apu_plain3d_frames = 0;\n"),
]


def main():
    s = VP.read_text(encoding="utf-8")
    done = 0
    for mark, edits in (("[apu hrtf]", EDITS), ("[apu hrtf ears]", EARS)):
        if mark in s:
            continue
        for a, b in edits:
            assert s.count(a) == 1, a
            s = s.replace(a, b)
        done += 1
    if not done:
        print("already applied")
        return 0
    VP.write_text(s, encoding="utf-8", newline="\n")
    print("patched", VP.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
