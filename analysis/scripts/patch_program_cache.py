"""Toolkit patch: room for a football game's vertex programs. Both devices kept 256, searched from the first; ESPN NFL 2K5
uses 372 between the title and the first downs, so programs were evicted and compiled again during play (436 compiles
in one short run; a hitch each). Now 2048, found through a hash. The Vulkan device's table of pipelines goes from 1024 to
8192 (a full one returned nothing and the draw was left out) and of shader modules from 1024 to 8192.
Usage: patch_program_cache.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70]); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
HINT = """    /* where this hash was found last (slot + 1): a hint, checked before it is believed */
    static unsigned short hint[4096];
"""
patch("src/d3d/d3d8_vk.c", [
    ("#define PIPE_SLOTS 1024\n", "#define PIPE_SLOTS 8192\n"), ("#define PROG_SLOTS 256\n", "#define PROG_SLOTS 2048\n"),
    ("#define MAX_SHADERS 1024\n", "#define MAX_SHADERS 8192\n"),
    ("""    int i;
    for (i = 0; i < vk.prog_n; i++)
        if (vk.progs[i].hash == hash && vk.progs[i].points == points)
            return &vk.progs[i];
    return NULL;
""", HINT + """    unsigned short *at = &hint[(hash ^ (hash >> 12) ^ (points ? 1u : 0u)) & 4095];
    int i = *at - 1;
    if (i >= 0 && i < vk.prog_n && vk.progs[i].hash == hash && vk.progs[i].points == points)
        return &vk.progs[i];
    for (i = 0; i < vk.prog_n; i++)
        if (vk.progs[i].hash == hash && vk.progs[i].points == points) {
            *at = (unsigned short)(i + 1);
            return &vk.progs[i];
        }
    return NULL;
"""),
])
patch("src/d3d/d3d8_extvs.c", [
    ("#define EXTVS_CACHE 256\n", "#define EXTVS_CACHE 2048\n"),
    ("""    int i;
    for (i = 0; i < s_count; i++)
        if (s_cache[i].hash == hash)
            return &s_cache[i];
    return NULL;
""", HINT + """    unsigned short *at = &hint[(hash ^ (hash >> 12)) & 4095];
    int i = *at - 1;
    if (i >= 0 && i < s_count && s_cache[i].hash == hash)
        return &s_cache[i];
    for (i = 0; i < s_count; i++)
        if (s_cache[i].hash == hash) {
            *at = (unsigned short)(i + 1);
            return &s_cache[i];
        }
    return NULL;
"""),
])
