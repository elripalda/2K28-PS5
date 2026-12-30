"""The release zip: the app's own files and nothing else.

    py make_zip.py [--app port/ps5/out/PPSA92028] [--out port/ps5/out] [--version 0.5.1]

Writes NFL-2K28-PS5-<version>.zip (the version from PORT_VERSION in main_ps5.c): READ ME.txt at the top and the
PPSA92028 folder with the parts named below. The app folder is the one a player's console holds, so it may have a
game in GameData, saves, logs or older builds beside the program: those are never packed, and the script stops if a
game file would get in. Prints the size, the file count and the SHA-256 of the zip and of eboot.bin.
"""
import argparse, hashlib, pathlib, re, sys, zipfile

HERE = pathlib.Path(__file__).resolve().parent.parent          # port/ps5
PARTS = ["2k28.cfg", "code.bin", "eboot.bin", "hub", "licenses", "mods", "sce_module", "sce_sys"]
NEVER = (".iso", ".xiso", ".xbe", ".xbx", ".sav", ".zip", ".dat", ".log", ".err", ".prev", ".img")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=str(HERE / "out" / "PPSA92028"))
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--version")
    a = ap.parse_args()
    version = a.version or re.search(r'#define PORT_VERSION "([^"]+)"', (HERE / "main_ps5.c").read_text(encoding="utf8")).group(1)
    app = pathlib.Path(a.app); files = [(HERE / "READ ME.txt", "READ ME.txt")]
    note = app / "GameData" / "READ ME.txt"                     # the folder a player's game goes in: its note only
    if not note.is_file():
        sys.exit("no GameData/READ ME.txt in " + str(app))
    files.append((note, "PPSA92028/GameData/READ ME.txt"))
    for part in PARTS:
        p = app / part
        if p.is_file():
            files.append((p, "PPSA92028/" + part))
        elif p.is_dir():
            files += [(f, "PPSA92028/" + f.relative_to(app).as_posix()) for f in sorted(p.rglob("*")) if f.is_file()]
        else:
            sys.exit("missing from the app folder: " + part)
    bad = [n for _, n in files if n.lower().endswith(NEVER)]
    if bad:
        sys.exit("not packing, these do not belong in a release: " + ", ".join(bad[:8]))
    out = pathlib.Path(a.out) / ("NFL-2K28-PS5-%s.zip" % version)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f, n in files:
            z.write(f, n)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None and len(z.namelist()) == len(files)
    sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
    print("%s: %d bytes, %d files" % (out.name, out.stat().st_size, len(files)))
    print("zip   SHA-256 %s" % sha(out))
    print("eboot SHA-256 %s (%d bytes)" % (sha(app / "eboot.bin"), (app / "eboot.bin").stat().st_size))


if __name__ == "__main__":
    main()
