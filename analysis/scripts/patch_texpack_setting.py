"""Toolkit patch (texture_pack.c/.h): the host program can say which texture packs to use.
The pack folder and the list of packs were read from RECOMP_TEXTURE_ROOT and RECOMP_TEXTURE_PACKS the first time a
texture was bound. A launcher that lets the player choose (PlayStation or Xbox button pictures, say) cannot change
the environment once threads run, so it calls texture_pack_configure(root, "a;b") before the title draws; a NULL
argument leaves that one to the variable. Called later, it takes effect at the next reload.
Usage: patch_texpack_setting.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:80]); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
patch("src/nv2a/texture_pack.c", [
("""static void initialize(void)
{
""", """/* [pack setting] What the host chose, in place of the two variables. */
static char g_set_root[PATH_CAP], g_set_packs[256];
static int g_have_root, g_have_packs;
void texture_pack_configure(const char *root, const char *packs)
{
    if(root) { snprintf(g_set_root,sizeof g_set_root,"%s",root); g_have_root=1; }
    if(packs) { snprintf(g_set_packs,sizeof g_set_packs,"%s",packs); g_have_packs=1; }
    texture_pack_reload();
}
static void initialize(void)
{
"""),
("""    e=getenv("RECOMP_TEXTURE_ROOT");
    if(e && *e) snprintf(root,sizeof root,"%s",e);
""", """    e=g_have_root ? g_set_root : getenv("RECOMP_TEXTURE_ROOT");
    if(e && *e) snprintf(root,sizeof root,"%s",e);
"""),
("""    e=getenv("RECOMP_TEXTURE_PACKS"); snprintf(packs,sizeof packs,"%s",e ? e : "");
""", """    e=g_have_packs ? g_set_packs : getenv("RECOMP_TEXTURE_PACKS"); snprintf(packs,sizeof packs,"%s",e ? e : "");
"""),
("""static volatile int g_reload;
void texture_pack_reload(void) { if(g_initialized) g_reload=1; }""", """void texture_pack_reload(void) { if(g_initialized) g_reload=1; }"""),
("""static int g_initialized, g_active, g_dump_limit=2000;""", """static int g_initialized, g_active, g_dump_limit=2000;
static volatile int g_reload;      /* [pack setting] declared up here: texture_pack_configure asks for one */"""),
])
patch("src/nv2a/texture_pack.h", [
("""void texture_pack_reload(void);""", """void texture_pack_reload(void);
/* [pack setting] The pack folder and the packs in it ("a;b"), from the host program in place of
 * RECOMP_TEXTURE_ROOT and RECOMP_TEXTURE_PACKS. NULL leaves that one to its variable. */
void texture_pack_configure(const char *root, const char *packs);"""),
])
print("patched")
