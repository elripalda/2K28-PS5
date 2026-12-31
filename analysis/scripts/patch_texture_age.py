"""How much the texture cache holds, and a switch to let unused textures go (nv2a_pgraph_d3d11.c).

The cache of uploaded textures has 4,096 places and gives one up only when all are taken. An hour of play (two
games, the menus between them, both career modes) never filled it, so everything shown in that hour stayed loaded.
Measured before deciding anything: in play it holds 250 to 500 textures of about 25 to 45 MiB in all, and about 75
new ones a minute come and go (the same pictures with other palettes). Full, the table would be a few hundred MiB:
not what makes a long session fail. So nothing changes by default.

Every 30 seconds a `[TEX]` line now says how many textures are held, about how many MiB, and how many were let go,
so a player's log shows it. RECOMP_TEX_IDLE_SECS=<seconds> (unset or 0: off) releases a texture that has not been
bound for that long, at most 64 a second (the Vulkan device can retire 1,024 images a frame; past that it leaks
them), and never one that is bound to a stage right now; the game uploads it again if it comes back to it. Tried in
the Ubuntu copy at 45 and 180 seconds through a game.
"""
import pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "recomp/defjam-ps5/tools/xboxrecomp/src/nv2a/nv2a_pgraph_d3d11.c"

EDITS = [
    ("    uint32_t levels;                    /* mip levels it was made with */\n"
     "} s_ready_tex[READY_TEX_CACHE];\n",
     "    uint32_t levels;                    /* mip levels it was made with */\n"
     "    uint32_t est_bytes;                 /* [texture age] about what it holds on the graphics chip */\n"
     "} s_ready_tex[READY_TEX_CACHE];\n"),
    ("/* Bytes a compressed level occupies, or 0 if the format is not one. */\n",
     "/* [texture age] Let go of textures the title has not bound for a while. */\n"
     "static uint64_t s_ready_bytes;\n"
     "static unsigned s_ready_live, s_ready_aged;\n"
     "static unsigned ready_idle_ms(void)\n"
     "{\n"
     "    static long ms = -1;\n"
     "    if (ms < 0) {\n"
     "        const char *e = getenv(\"RECOMP_TEX_IDLE_SECS\");\n"
     "        long s = (e && *e) ? strtol(e, NULL, 10) : 0;\n"
     "        ms = s <= 0 ? 0 : (s > 86400 ? 86400 : s) * 1000;\n"
     "    }\n"
     "    return (unsigned)ms;\n"
     "}\n"
     "static void ready_tex_age(IDirect3DDevice8 *dev)\n"
     "{\n"
     "    static ULONGLONG last, said;\n"
     "    static unsigned calls;\n"
     "    unsigned idle = ready_idle_ms();\n"
     "    ULONGLONG now;\n"
     "    int j, let_go = 0;\n"
     "\n"
     "    if ((++calls & 255) != 0)\n"
     "        return;\n"
     "    now = GetTickCount64();\n"
     "    if (now - last < 1000)\n"
     "        return;\n"
     "    last = now;\n"
     "    if (idle) {\n"
     "        IDirect3DBaseTexture8 *bound[4] = { NULL, NULL, NULL, NULL };\n"
     "        DWORD st;\n"
     "        for (st = 0; st < 4; st++) {\n"
     "            IDirect3DBaseTexture8 *cur = NULL;\n"
     "            if (SUCCEEDED(dev->lpVtbl->GetTexture(dev, st, &cur)) && cur) {\n"
     "                cur->lpVtbl->Release(cur);          /* GetTexture's reference */\n"
     "                bound[st] = cur;\n"
     "            }\n"
     "        }\n"
     "        for (j = 0; j < s_ready_tex_count && let_go < 64; j++) {\n"
     "            IDirect3DBaseTexture8 *t = (IDirect3DBaseTexture8 *)s_ready_tex[j].tex;\n"
     "            if (!t || now - s_ready_tex[j].used_ms < idle)\n"
     "                continue;\n"
     "            if (t == bound[0] || t == bound[1] || t == bound[2] || t == bound[3])\n"
     "                continue;\n"
     "            s_ready_tex[j].tex->lpVtbl->Release(s_ready_tex[j].tex);\n"
     "            s_ready_tex[j].tex = NULL;\n"
     "            ready_unlink(j);\n"
     "            s_ready_bytes -= s_ready_tex[j].est_bytes;\n"
     "            s_ready_tex[j].est_bytes = 0;\n"
     "            s_ready_tex[j].addr = 0;\n"
     "            s_ready_tex[j].used_ms = 0;          /* the first place taken again once the table is full */\n"
     "            s_ready_live--;\n"
     "            s_ready_aged++;\n"
     "            let_go++;\n"
     "        }\n"
     "    }\n"
     "    if (now - said >= 30000) {\n"
     "        said = now;\n"
     "        fprintf(stderr, \"[TEX] %u textures held, about %llu MiB; %u let go so far (unused for %u s)\\n\",\n"
     "                s_ready_live, (unsigned long long)(s_ready_bytes >> 20), s_ready_aged, idle / 1000);\n"
     "    }\n"
     "}\n"
     "\n"
     "/* Bytes a compressed level occupies, or 0 if the format is not one. */\n"),
    ("    if (!width || !height) {\n"
     "        dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);\n"
     "        return 0;\n"
     "    }\n"
     "    {\n"
     "        /* A surface the title drew into: its pixels are in the render target\n",
     "    if (!width || !height) {\n"
     "        dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);\n"
     "        return 0;\n"
     "    }\n"
     "    ready_tex_age(dev);\n"
     "    {\n"
     "        /* A surface the title drew into: its pixels are in the render target\n"),
    ("            if (s_ready_tex[slot].tex)\n"
     "                s_ready_tex[slot].tex->lpVtbl->Release(s_ready_tex[slot].tex);\n"
     "            s_ready_tex[slot].tex = NULL;\n"
     "            ready_unlink(slot);\n",
     "            if (s_ready_tex[slot].tex) {\n"
     "                s_ready_tex[slot].tex->lpVtbl->Release(s_ready_tex[slot].tex);\n"
     "                s_ready_bytes -= s_ready_tex[slot].est_bytes;\n"
     "                s_ready_live--;\n"
     "            }\n"
     "            s_ready_tex[slot].tex = NULL;\n"
     "            s_ready_tex[slot].est_bytes = 0;\n"
     "            ready_unlink(slot);\n"),
    ("        s_ready_tex[slot].tex    = tex;\n",
     "        s_ready_tex[slot].tex    = tex;\n"
     "        {\n"
     "            uint64_t est = compressed ? bytes : (uint64_t)width * height * 4;\n"
     "            if (s_ready_tex[slot].levels > 1)\n"
     "                est += est / 3;\n"
     "            s_ready_tex[slot].est_bytes = est > 0xFFFFFFFFu ? 0xFFFFFFFFu : (uint32_t)est;\n"
     "            s_ready_bytes += s_ready_tex[slot].est_bytes;\n"
     "            s_ready_live++;\n"
     "        }\n"),
]


def main():
    s = SRC.read_text(encoding="utf-8")
    if "[texture age]" in s:
        print("already applied")
        return 0
    for a, b in EDITS:
        assert s.count(a) == 1, a[:80]
        s = s.replace(a, b)
    SRC.write_text(s, encoding="utf-8", newline="\n")
    print("patched", SRC.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
