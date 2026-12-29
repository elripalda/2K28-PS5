"""Toolkit patch: the texture caches of the D3D11 path, sized and indexed for a busy scene.
The translator kept 256 textures and the palette path 512 keys, both searched from the first entry. A football game
binds more than that in one frame, so every frame evicted and re-created textures (737,000 evictions, 684,000 palette
expansions in 9,400 frames) and the executor's thread spent a third of its time there: 23 ms of work a frame, 30 fps.
Now: 4096 entries each, found through a hash; a palettised texture's indices are hashed again at most every 300 ms
(its palette still every 8 ms); and xbox_GetMemoryOffset() is read once per executor call site, not called per vertex.
Apply after patch_dot_texture_modes.py. Usage: patch_texture_cache.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""#define READY_TEX_CACHE 256
""", """#define READY_TEX_CACHE 4096
#define READY_TEX_BUCKETS 4096
"""),
    ("""} s_ready_tex[READY_TEX_CACHE];
static int s_ready_tex_count;
""", """} s_ready_tex[READY_TEX_CACHE];
static int s_ready_tex_count;
/* Found by guest address through a hash: head and next hold slot + 1, 0 ends a chain. */
static int s_ready_head[READY_TEX_BUCKETS], s_ready_next[READY_TEX_CACHE];
static unsigned ready_bucket(uint32_t addr) { return (addr * 2654435761u) >> 20; }
static void ready_link(int slot)
{
    unsigned b = ready_bucket(s_ready_tex[slot].addr);
    s_ready_next[slot] = s_ready_head[b];
    s_ready_head[b] = slot + 1;
}
static void ready_unlink(int slot)
{
    int *at = &s_ready_head[ready_bucket(s_ready_tex[slot].addr)];
    while (*at && *at != slot + 1)
        at = &s_ready_next[*at - 1];
    if (*at)
        *at = s_ready_next[slot];
}
"""),
    ("""    for (i = 0; i < s_ready_tex_count; i++) {
        if (s_ready_tex[i].addr == guest_addr
""", """    for (i = s_ready_head[ready_bucket(guest_addr)] - 1; i >= 0; i = s_ready_next[i] - 1) {
        if (s_ready_tex[i].addr == guest_addr
"""),
    ("""            if (s_ready_tex[slot].tex)
                s_ready_tex[slot].tex->lpVtbl->Release(s_ready_tex[slot].tex);
            s_ready_tex[slot].tex = NULL;
""", """            if (s_ready_tex[slot].tex)
                s_ready_tex[slot].tex->lpVtbl->Release(s_ready_tex[slot].tex);
            s_ready_tex[slot].tex = NULL;
            ready_unlink(slot);
"""),
    ("""        s_ready_tex[slot].addr   = guest_addr;
        s_ready_tex[slot].format = nv2a_format;
""", """        s_ready_tex[slot].addr   = guest_addr;
        ready_link(slot);
        s_ready_tex[slot].format = nv2a_format;
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""    enum { SEEN_MAX = 512 };
    static struct {
        uint32_t key, sig;
        ULONGLONG checked_ms;
""", """    enum { SEEN_MAX = 4096 };
    static struct {
        uint32_t key, sig;
        uint32_t idx_sig;           /* of the indices alone, hashed less often than the palette */
        ULONGLONG idx_ms;
        int next;                   /* the next slot + 1 with this hash, 0 ends the chain */
        ULONGLONG checked_ms;
"""),
    ("""    for (i = 0; i < (uint32_t)seen_count; i++) {
        if (seen[i].key != key)
            continue;
        slot = (int)i;
        static int recheck = -1;
        if (recheck < 0)
            recheck = getenv("RECOMP_PAL_RECHECK") != NULL;
        if (!recheck && now - seen[i].checked_ms < 8) {
            sig = seen[i].sig;
        } else {
            sig = pal_tex_sig(mem + t->offset, n, pal, t->palette_len);
            seen[i].checked_ms = now;
        }
""", """    for (i = (uint32_t)seen_head[(key * 2654435761u) >> 20]; i-- != 0; i = (uint32_t)seen[i].next) {
        if (seen[i].key != key)
            continue;
        slot = (int)i;
        static int recheck = -1;
        if (recheck < 0)
            recheck = getenv("RECOMP_PAL_RECHECK") != NULL;
        if (!recheck && now - seen[i].checked_ms < 8) {
            sig = seen[i].sig;
        } else {
            /* The palette every time (1 KB); the indices at most every 300 ms: a title recolours through the
             * palette, and rewrites the indices of a texture it draws text into. */
            if (recheck || now - seen[i].idx_ms >= 300) {
                seen[i].idx_sig = pal_tex_sig(mem + t->offset, n, pal, 0);
                seen[i].idx_ms = now;
            }
            sig = seen[i].idx_sig ^ pal_tex_sig(mem, 0, pal, t->palette_len);
            seen[i].checked_ms = now;
        }
"""),
    ("""    if (slot < 0)
        sig = pal_tex_sig(mem + t->offset, n, pal, t->palette_len);

    idx = (uint8_t *)malloc(n);
""", """    if (slot < 0) {
        new_idx_sig = pal_tex_sig(mem + t->offset, n, pal, 0);
        sig = new_idx_sig ^ pal_tex_sig(mem, 0, pal, t->palette_len);
    }

    idx = (uint8_t *)malloc(n);
"""),
    ("""    if (slot < 0) {
        if (seen_count < SEEN_MAX) {
            slot = seen_count++;
        } else {
            slot = seen_next;
            seen_next = (seen_next + 1) % SEEN_MAX;
        }
        seen[slot].key = key;
    }
""", """    if (slot < 0) {
        int *at;
        if (seen_count < SEEN_MAX) {
            slot = seen_count++;
        } else {
            slot = seen_next;
            seen_next = (seen_next + 1) % SEEN_MAX;
            /* out of the chain of the key it held */
            for (at = &seen_head[(seen[slot].key * 2654435761u) >> 20]; *at && *at != slot + 1; )
                at = &seen[*at - 1].next;
            if (*at)
                *at = seen[slot].next;
        }
        seen[slot].key = key;
        seen[slot].idx_sig = new_idx_sig;
        seen[slot].idx_ms = now;
        at = &seen_head[(key * 2654435761u) >> 20];
        seen[slot].next = *at;
        *at = slot + 1;
    }
"""),
    ("""    uint32_t scale = 1;
    static int seen_count, seen_next;
""", """    uint32_t scale = 1, new_idx_sig = 0;
    static int seen_count, seen_next;
    static int seen_head[4096];         /* hash of the key -> a slot + 1 */
"""),
    # the executor asks for the memory offset per vertex; one load of a variable, not a call
    ("""#include "../nv2a/nv2a_pgraph_d3d11.h"   /* the D3D11 translator this feeds */
""", """#include "../nv2a/nv2a_pgraph_d3d11.h"   /* the D3D11 translator this feeds */

/* Asked per vertex and per texel in this file: read the variable, do not call for it. */
extern ptrdiff_t g_xbox_mem_offset;
#define xbox_GetMemoryOffset(...) g_xbox_mem_offset
"""),
])
