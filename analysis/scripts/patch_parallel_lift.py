"""Toolkit patch: lift in several processes. RECOMP_LIFT_WORKERS=n makes `--split` start n copies of its own command;
each takes every n-th function and hands its results back, and the first process writes the files as before. The copies
start before the first process loads its data (five minutes for 61,000 functions), so they load theirs meanwhile. One
process took 15 minutes. Usage: patch_parallel_lift.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/translator.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """        for i, (addr, func_info) in enumerate(func_list):
            name = _func_ident(addr, func_info.get("name", f"sub_{addr:08X}"))
            if verbose and (i % 500 == 0 or i == len(func_list) - 1):
                print(f"  [{i+1}/{len(func_list)}] Translating {name}...",
                      file=sys.stderr)

            if addr in manual:
                # Hand-written elsewhere: declare it, emit nothing.
                manual_decls[addr] = name
                continue

            code = self.translator.translate_function(addr, func_info)
            if code:
                translations.append((addr, name, code))
                stats["translated"] += 1
                stats["total_lines"] += code.count("\\n")
            else:
                # Stub for failed translations
                stub = f"/* FAILED: {name} at 0x{addr:08X} */\\n"
                stub += f"void {name}(void) {{ /* translation failed */ }}\\n"
                translations.append((addr, name, stub))
                stats["failed"] += 1
"""
c = """        # RECOMP_LIFT_WORKERS=n: n copies of this command each lift every n-th
        # function (RECOMP_LIFT_PIECE="k/n/file" tells a copy which, and where
        # to leave its results); this process then goes on as if it had lifted
        # them all itself.
        piece = os.environ.get("RECOMP_LIFT_PIECE", "")
        workers = int(os.environ.get("RECOMP_LIFT_WORKERS", "0") or 0)
        order = []
        if workers > 1 and not piece:
            self._lift_in_pieces(workers, translations, stats, manual_decls, verbose)
            func_list = []
        pk, pn = (int(piece.split("/")[0]), int(piece.split("/")[1])) if piece else (0, 1)
        for i, (addr, func_info) in enumerate(func_list):
            if i % pn != pk:
                continue
            name = _func_ident(addr, func_info.get("name", f"sub_{addr:08X}"))
            if verbose and not piece and (i % 500 == 0 or i == len(func_list) - 1):
                print(f"  [{i+1}/{len(func_list)}] Translating {name}...",
                      file=sys.stderr)

            if addr in manual:
                # Hand-written elsewhere: declare it, emit nothing.
                manual_decls[addr] = name
                continue

            code = self.translator.translate_function(addr, func_info)
            order.append(i)
            if code:
                translations.append((addr, name, code))
                stats["translated"] += 1
                stats["total_lines"] += code.count("\\n")
            else:
                # Stub for failed translations
                stub = f"/* FAILED: {name} at 0x{addr:08X} */\\n"
                stub += f"void {name}(void) {{ /* translation failed */ }}\\n"
                translations.append((addr, name, stub))
                stats["failed"] += 1
        if piece:
            import pickle
            lifter = self.translator.lifter
            with open(piece.split("/", 2)[2], "wb") as f:
                pickle.dump({"order": order, "translations": translations, "stats": stats,
                             "manual": manual_decls, "calls": dict(lifter.referenced_calls),
                             "unimplemented": {m: list(v) for m, v in lifter.unimplemented.items()}}, f)
            sys.stderr.flush()
            os._exit(0)
"""
assert s.count(a) == 1
s = s.replace(a, c)
a = """# Hooked starts are protected before boundary repair by the CLI.
"""
c = """LIFT_PIECES = None      # (folder, [(process, its log)]) once the lifting processes run


def start_lift_pieces():
    \"\"\"Start RECOMP_LIFT_WORKERS copies of this command; each lifts every n-th function (RECOMP_LIFT_PIECE).

    Called as early as the command line is known, so the copies load their data while this process loads its own.
    \"\"\"
    global LIFT_PIECES
    workers = int(os.environ.get("RECOMP_LIFT_WORKERS", "0") or 0)
    if workers < 2 or os.environ.get("RECOMP_LIFT_PIECE") or LIFT_PIECES:
        return
    import subprocess, sys, tempfile
    d = tempfile.mkdtemp(prefix="lift-pieces-")
    procs = []
    for k in range(workers):
        env = dict(os.environ, RECOMP_LIFT_PIECE=f"{k}/{workers}/{os.path.join(d, 'piece%d.pkl' % k)}")
        log = open(os.path.join(d, "piece%d.log" % k), "w")
        procs.append((subprocess.Popen([sys.executable, "-m", "tools.recomp"] + sys.argv[1:], env=env,
                                       stdout=log, stderr=log), log))
    LIFT_PIECES = (d, procs)


# Hooked starts are protected before boundary repair by the CLI.
"""
assert s.count(a) == 1
s = s.replace(a, c)
a = """    def translate_batch_split(self, func_list, output_dir, chunk_size=1000,
"""
c = """    def _lift_in_pieces(self, workers, translations, stats, manual_decls, verbose):
        \"\"\"Merge what the lifting processes return (see start_lift_pieces).\"\"\"
        import pickle, shutil, sys
        start_lift_pieces()
        d, procs = LIFT_PIECES
        for k, (proc, log) in enumerate(procs):
            code = proc.wait()
            log.close()
            if code:
                with open(os.path.join(d, "piece%d.log" % k)) as f:
                    sys.stderr.write(f.read()[-4000:])
                raise RuntimeError(f"lift piece {k} of {workers} failed with exit code {code}")
        merged = []
        lifter = self.translator.lifter
        for k in range(workers):
            with open(os.path.join(d, "piece%d.pkl" % k), "rb") as f:
                r = pickle.load(f)
            merged += zip(r["order"], r["translations"])
            for key in ("translated", "failed", "total_lines"):
                stats[key] += r["stats"][key]
            manual_decls.update(r["manual"])
            lifter.referenced_calls.update(r["calls"])
            for m, v in r["unimplemented"].items():
                lifter.unimplemented.setdefault(m, []).extend(v)
        merged.sort(key=lambda t: t[0])
        translations.extend(t for _, t in merged)
        shutil.rmtree(d, ignore_errors=True)
        if verbose:
            print(f"  lifted {len(translations)} functions in {workers} processes", file=sys.stderr)

    def translate_batch_split(self, func_list, output_dir, chunk_size=1000,
"""
assert s.count(a) == 1
s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
p = pathlib.Path(sys.argv[1]) / "tools/recomp/__main__.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """    translator_module.ENTRY_HOOKS = (entry_hooks(args.exclude_manual)
                                    if args.exclude_manual else set())
"""
assert s.count(a) == 1
s = s.replace(a, a + """    if args.split and args.all:
        translator_module.start_lift_pieces()
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
