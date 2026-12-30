"""Toolkit patch: a file name relative to an open directory, on the POSIX side (PS5, Linux).
Before it writes over a saved game the XDK deletes the old one (XDeleteSaveGame): it lists the save's folder through a
handle and opens every file by its bare name with that handle as OBJECT_ATTRIBUTES.RootDirectory, marks it for deletion
and closes it, then does the same to the folder. The Win32 backend resolved such a name under the folder; the POSIX one
handed "EXTRA" to the path translator as if it were a whole path, the open failed, the delete failed, and the game said
"there are less than 0 blocks available" and kept the old save. A new save worked, a second save to the same name did
not: every later MyNFL save, the automatic one included.
Also: marking a folder for deletion removed nothing (unlink does not take folders); now rmdir is tried.
Usage: patch_posix_root_dir.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_file.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
for a, c, n in [
    ("""NTSTATUS __stdcall xbox_NtCreateFile(
    PHANDLE FileHandle, ACCESS_MASK DesiredAccess,
    PXBOX_OBJECT_ATTRIBUTES ObjectAttributes, PXBOX_IO_STATUS_BLOCK IoStatusBlock,
    PLARGE_INTEGER AllocationSize, ULONG FileAttributes, ULONG ShareAccess,
    ULONG CreateDisposition, ULONG CreateOptions)
{
    char host_path[MAX_PATH];
""", """/* The host path of an OBJECT_ATTRIBUTES name. A name that is relative to an open directory (RootDirectory: the XDK's
 * XDeleteSaveGame opens each file of a save through the handle of the save's folder) is taken under that folder's
 * own host path, as the Win32 backend does with GetFinalPathNameByHandle. */
static BOOL obj_host_path(PXBOX_OBJECT_ATTRIBUTES oa, const char *xbox_path, char *host_path, DWORD size)
{
    if (!xbox_path)
        return FALSE;
    if (oa && oa->RootDirectory && xbox_path[0] != '\\\\' && !(xbox_path[0] && xbox_path[1] == ':')) {
        const char *root = w32_handle_path(oa->RootDirectory);
        if (root && root[0]) {
            size_t r = strlen(root);
            int n = snprintf(host_path, size, "%s%s%s", root, root[r - 1] == '/' ? "" : "/", xbox_path);
            if (n < 0 || (DWORD)n >= size)
                return FALSE;
            for (char *q = host_path + r; *q; q++)
                if (*q == '\\\\') *q = '/';
            return TRUE;
        }
    }
    return xbox_translate_path(xbox_path, host_path, size);
}

NTSTATUS __stdcall xbox_NtCreateFile(
    PHANDLE FileHandle, ACCESS_MASK DesiredAccess,
    PXBOX_OBJECT_ATTRIBUTES ObjectAttributes, PXBOX_IO_STATUS_BLOCK IoStatusBlock,
    PLARGE_INTEGER AllocationSize, ULONG FileAttributes, ULONG ShareAccess,
    ULONG CreateDisposition, ULONG CreateOptions)
{
    char host_path[MAX_PATH];
""", 1),
    ("""    if (!xbox_path || !xbox_translate_path(xbox_path, host_path, MAX_PATH)) {
        xbox_log(XBOX_LOG_ERROR, XBOX_LOG_FILE, "NtCreateFile: path translation failed");
""", """    if (!obj_host_path(ObjectAttributes, xbox_path, host_path, MAX_PATH)) {
        xbox_log(XBOX_LOG_ERROR, XBOX_LOG_FILE, "NtCreateFile: path translation failed");
""", 1),
    ("""    if (!xbox_path || !xbox_translate_path(xbox_path, host_path, MAX_PATH))
        return STATUS_OBJECT_PATH_NOT_FOUND;
""", """    if (!obj_host_path(ObjectAttributes, xbox_path, host_path, MAX_PATH))
        return STATUS_OBJECT_PATH_NOT_FOUND;
""", 2),
    ("""                const char* p = w32_handle_path(FileHandle);
                if (p) unlink(p);
""", """                const char* p = w32_handle_path(FileHandle);
                if (p && unlink(p) != 0) rmdir(p);      /* a folder: empty by now, its files went first */
""", 1),
]:
    assert s.count(a) == n, (a[:70], s.count(a))
    s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
