"""Run every toolkit test file (unittest, pytest-style or self-check script) without pytest, a process per file.
Usage: run_tests.py <toolkit folder> [jobs]     prints totals and each failing test"""
import sys,os,subprocess,concurrent.futures as cf,json
if len(sys.argv)>2 and sys.argv[1]=="--one":
    import types,importlib,inspect,itertools,tempfile,pathlib,unittest,re,contextlib
    sys.path.insert(0,os.getcwd()); mod=sys.argv[2]
    class Skip(Exception): pass
    P=types.ModuleType("pytest")
    class raises:
        def __init__(s,e,match=None): s.e,s.m,s.value=e,match,None
        def __enter__(s): return s
        def __exit__(s,t,v,tb):
            assert t is not None,"did not raise %s"%(s.e,)
            if not issubclass(t,s.e): return False
            s.value=v; assert s.m is None or re.search(s.m,str(v)),"message %r does not match %r"%(str(v),s.m); return True
    P.raises=raises
    def skip(m="",**k): raise Skip(m)
    P.skip=skip; P.fail=lambda m="":(_ for _ in ()).throw(AssertionError(m))
    P.param=lambda *a,**k:a if len(a)>1 else a[0]
    class M:
        def parametrize(s,n,vals,**k):
            names=[x.strip() for x in n.split(",")] if isinstance(n,str) else list(n)
            def d(f): f.__dict__.setdefault("_params",[]).append([dict(zip(names,v if len(names)>1 else (v,))) for v in vals]); return f
            return d
        def skipif(s,c,reason="",**k):
            def d(f):
                if c: f._skip=reason
                return f
            return d
    P.mark=M()
    def fixture(*a,**k):
        def d(f): f._fixture=True; f._auto=bool(k.get("autouse")); return f
        return d(a[0]) if a and callable(a[0]) else d
    P.fixture=fixture; sys.modules["pytest"]=P
    class Patch:
        def __init__(s): s.u=[]
        def setattr(s,o,n,*v,raising=True):
            if not v:
                t,v=o,(n,); a,n=t.rsplit(".",1); o=importlib.import_module(a)
            had=hasattr(o,n); old=getattr(o,n,None); assert had or not raising,n
            s.u.append(lambda:setattr(o,n,old) if had else delattr(o,n)); setattr(o,n,v[0])
        def setitem(s,o,n,v):
            had=n in o; old=o.get(n); s.u.append(lambda:o.__setitem__(n,old) if had else o.pop(n,None)); o[n]=v
        def delitem(s,o,n,raising=True):
            if n in o: old=o.pop(n); s.u.append(lambda:o.__setitem__(n,old))
        def setenv(s,n,v): s.setitem(os.environ,n,str(v))
        def delenv(s,n,raising=True): s.delitem(os.environ,n)
        def syspath_prepend(s,p): sys.path.insert(0,str(p)); s.u.append(lambda:sys.path.remove(str(p)))
        def chdir(s,p): o=os.getcwd(); os.chdir(p); s.u.append(lambda:os.chdir(o))
        def undo(s):
            while s.u: s.u.pop()()
    r={"ran":0,"skipped":0,"bad":[]}
    def note(n,e): r["bad"].append([n,"%s: %s"%(type(e).__name__,str(e).strip().split("\n")[0][:160])])
    out=sys.stdout; sys.stdout=sys.stderr
    try:
        m=importlib.import_module(mod); fx={n:f for n,f in vars(m).items() if getattr(f,"_fixture",False)}
        def value(n,c,done):
            if n=="monkeypatch":
                if "mp" not in c: c["mp"]=Patch()
                return c["mp"]
            if n=="tmp_path": return pathlib.Path(tempfile.mkdtemp())
            if n in fx:
                v=fx[n](**{a:value(a,c,done) for a in inspect.signature(fx[n]).parameters})
                if inspect.isgenerator(v): g=v; v=next(g); done.append(g)
                return v
            raise RuntimeError("unknown fixture "+n)
        def run(n,f):
            for c in itertools.product(*getattr(f,"_params",[])):
                kw={}; [kw.update(x) for x in c]; done=[]
                try:
                    if hasattr(f,"_skip"): raise Skip()
                    for a,g in fx.items():
                        if g._auto: value(a,kw,done)
                    f(**{a:kw[a] if a in kw else value(a,kw,done) for a,p in inspect.signature(f).parameters.items() if a in kw or p.default is p.empty}); r["ran"]+=1
                except (Skip,unittest.SkipTest): r["skipped"]+=1
                except (Exception,SystemExit) as e: r["ran"]+=1; note(n+(str(kw)[:60] if kw else ""),e)
                for g in done: next(g,None)
                if "mp" in kw: kw["mp"].undo()
        for n,f in list(vars(m).items()):
            if n.startswith("test") and inspect.isfunction(f) and f.__module__==m.__name__: run(n,f)
            elif inspect.isclass(f) and n.startswith("Test") and not issubclass(f,unittest.TestCase):
                for k in dir(f):
                    if k.startswith("test"): o=f(); getattr(o,"setup_method",lambda *a:None)(); run(n+"."+k,getattr(o,k))
        s=unittest.defaultTestLoader.loadTestsFromModule(m); t=unittest.TestResult(); s.run(t); r["ran"]+=t.testsRun-len(t.skipped); r["skipped"]+=len(t.skipped)
        for a,b in t.failures+t.errors: r["bad"].append([str(a),b.strip().split("\n")[-1][:160]])
    except Skip: r["skipped"]+=1
    except (Exception,SystemExit) as e: note("(import)",e)
    out.write(json.dumps(r)); out.flush(); os._exit(0)
root=os.path.abspath(sys.argv[1]); jobs=int(sys.argv[2]) if len(sys.argv)>2 else 6
fs=[os.path.relpath(os.path.join(d,f),root) for d,_,n in os.walk(os.path.join(root,"tools")) for f in n if f.startswith("test_") and f.endswith(".py")]
env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONPATH=root)
def go(f):
    try:
        p=subprocess.run([sys.executable,__file__,"--one",f[:-3].replace(os.sep,".")],cwd=root,env=env,capture_output=True,text=True,timeout=120)
        r=json.loads(p.stdout[p.stdout.rindex('{"ran"'):]); 
    except Exception as e: return f,{"ran":0,"skipped":0,"bad":[["(run)",repr(e)[:160]]]}
    if not r["ran"] and not r["skipped"] and not r["bad"]:          # a self-check script
        p=subprocess.run([sys.executable,f],cwd=root,env=env,capture_output=True,text=True,timeout=120); r["ran"]=1
        if p.returncode: r["bad"].append(["(script)",(p.stderr or p.stdout).strip().split("\n")[-1][:160]])
    return f,r
with cf.ThreadPoolExecutor(jobs) as x: R=sorted(x.map(go,fs))
print("files",len(R),"tests",sum(r["ran"] for _,r in R),"failed",sum(len(r["bad"]) for _,r in R),"skipped",sum(r["skipped"] for _,r in R))
for f,r in R:
    for n,e in r["bad"]: print("  FAIL",f.replace(os.sep,"/"),n,"|",e)
