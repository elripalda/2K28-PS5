"""Toolkit patch: the cache of generated combiner shaders is keyed by what decides the shader's text and no more.
The key was the whole combiner state, constants included, although the constants go in the constant buffer. A title that
gives every object its own factor (ESPN NFL 2K5: one per player) got a "new" shader per colour: compiled at run time
(D3DCompile, a hitch each), and with 128 slots evicted and compiled again. Now the constants are left out of the key,
and a draw with the same key as the one before it skips the lookup.
Apply after patch_final_combiner.py. Usage: patch_combiner_cache.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/d3d/d3d8_combiners.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:70])
    s = s.replace(a, c)


one("""ID3D11PixelShader *d3d8_combiners_get_shader(const NV2ACombinerState *state)
{
    uint32_t hash = combiner_state_hash(state);
""", """static unsigned g_combiner_evictions;       /* a shader was released: a remembered pointer may be it */

static ID3D11PixelShader *combiner_lookup(const NV2ACombinerState *state);

/* The shader for a combiner state. Only what shapes the HLSL is the key: the factors and the final combiner's
 * constants are data, in the constant buffer. */
ID3D11PixelShader *d3d8_combiners_get_shader(const NV2ACombinerState *full)
{
    static NV2ACombinerState last;
    static ID3D11PixelShader *last_shader;
    static unsigned last_evictions;
    NV2ACombinerState key = *full;

    memset(key.c0, 0, sizeof(key.c0));
    memset(key.c1, 0, sizeof(key.c1));
    key.final_c0 = key.final_c1 = 0;
    if (last_shader && last_evictions == g_combiner_evictions && memcmp(&last, &key, sizeof(key)) == 0)
        return last_shader;
    last_shader = combiner_lookup(&key);
    last = key;
    last_evictions = g_combiner_evictions;
    return last_shader;
}

static ID3D11PixelShader *combiner_lookup(const NV2ACombinerState *state)
{
    uint32_t hash = combiner_state_hash(state);
""")
one("""        entry = &g_cache[lru_slot];
        if (entry->shader) {
            ID3D11PixelShader_Release(entry->shader);
        }
""", """        entry = &g_cache[lru_slot];
        if (entry->shader) {
            ID3D11PixelShader_Release(entry->shader);
        }
        g_combiner_evictions++;
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
