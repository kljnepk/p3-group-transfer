#!/usr/bin/env python3
"""Reproducible P3 1.0.0 package builder; pinned reference allowlist."""
import argparse, base64, csv, hashlib, io, json, os, stat, sys, zipfile
from pathlib import Path
VERSION = '1.0.0'
RUNTIME_COMMIT = '9ff670834213a16d22b0aa3d998d8a72e647589a'
PUBLIC_COMMIT = '43247aa44000c6c27522b0035f9ce3bbf370b394'
PUBLIC_TREE = '87527e1516834063f8e810ea290aa81e03898f57'
CANDIDATE_MANIFEST = {'.github/workflows/tests.yml': '930ea6ccb7798ee726188de2371fd5209166f5e1facc4c9b22171e2b243f09e3', '.gitignore': '48b597025bc8c724b652a7cf55925fc2be0ecf8620ad8cb937222abb9551b344', 'CITATION.cff': '0515b3797d1d8bf21db54b126a63bea5d572c3b3d8dd6302161dc38801389f38', 'LICENSE': 'c0ea4a896d2c8c394b29f9427589996db826cd501c512279ff0ed3ef48fabbe5', 'NOTICE': 'a6afc65cc8556a02cc2912f0885962d50510de82ba87f6a5adc9ad2a75f54d28', 'README.md': '0d405f7826d579f339036775a1f7ac8a2d9eaa7bea50d88831ec0de9abc814b6', 'compare.py': '77834d37c15aae2c6d1d2a3322e577f3995f643972eb47d5624da893eea3fa6b', 'demo.py': '5fd21eed506db6831f7b90acff69c6e0381825d8a266c6963f359f03b0454a1d', 'docs/concurrent-client-validation.md': '94574391798a2eb933669180a60b6e9873f06810bb0f7eedc868818b0aeba74f', 'docs/coverage.md': 'b722b846f9c0448a83bf72bed1241980a75271fb32e8ca80ae4579998c2b6e00', 'docs/independent-nodes.md': '4552ae6b48e57979c6773fe7536e50dda623f154a69fe2dc410a05aa82e0a86b', 'docs/method.md': '6e1233669da309b87139fadf130e824ac1254696c9470a1db592875b578d9350', 'docs/multihost-validation.md': 'e2cdefc357603e3b6bbfc44f1571cf521291343838967c234bd750275a7741cc', 'docs/offline-snapshots.md': 'de6d1369a4f807ec68f5445fefdab90add7b7ee767d92b087eefb1f00eb6c397', 'docs/owner-integration.md': '13538deb9f69c79c4e3b05af59b9364ad317d1556f96e85c1a819b54874d7e1e', 'docs/release-validation.md': '5d9fff9caf65a555431b334568c159ce00e5fb3739255f87541f06b15b80ad95', 'docs/runtime-profile-validation.md': 'cfb44ade8f51b3192be9a9125d3f52965617290af11abaa689501ad6c964ef04', 'docs/sequential-load-validation.md': '6a0d6df1e534d4a4e98a917969a476fab6804d493e7b1f1d577746581d80cadb', 'docs/three-host-validation.md': '439da96321d4707fc1c9df12c1c45d9a39370cd2f5b4149d19730a6d5a5bd79d', 'evidence/cycle.json': 'e835fb7903746158adfdea2932f5f9af96a5a05b3509ec66c610bc5247157c32', 'evidence/e2-005-two-host.json': '0d58437eb2d2ed46f5b5d36f88ce5655f320e7119a2f69dee2516ee384cc5914', 'evidence/e2-006-three-host.json': '2a14c7a13d2a8b28380bae14997c35362c4abfe020f039ad2d7f3ce4a6cc538c', 'evidence/e2-007-sequential-load.json': '7d258d535007ce84c317f665a2f6d660a09aef313d84ff5c576ef2ff388c3642', 'evidence/e2-008-concurrent-clients.json': '05b0f174fe3007df5aac39106a470c75ecbdccca2256fd18885f93c0a349fc20', 'evidence/e2-009-runtime-profile.json': 'd81872e8893837d40030243f8f14c992358492823e385c819d6f4981e53edab8', 'evidence/example.json': '061217c1fd1a274bb432bf1010daab2862b7cdae18ec6a17f14affd68d0c20e0', 'evidence/r009-checks.json': '3bc8b579498146c7df29745867a0b9145f02d288f28ce2d4a047703d0905a8f7', 'evidence/selection.json': '3a073f9878a5bce4e1b03c69f1f2c524ddbed5a1f2387ba68203624922fd5d7b', 'evidence/v1-rc2-acceptance.json': '765e8f27e8938b62169ea9fb825c4fd129666f2db696385a5013fd79706722dd', 'figures/cycle.png': '2ae9bb0e7f4f66014039001c6530c5c5acbc5508810b01ceb68d07d1365fb9ca', 'figures/render_cycle.py': 'dcf982790101ee4001628bd0252c5ffc0a99276a29240bee02d32b26076a8f5b', 'p3_cluster.py': '9aee99a901b550c00cba0619d978f04a34d72db9fd9d281c557cfca6d4fdb536', 'p3_node.py': 'a40cc4ba7134124919163cb1132c0e2afaab95285689f4cf25f546a86168f52b', 'p3_owner.py': '35cfe9fd9e1410722403a67b47594e21287f446435ec3fe6ece3bdcd9d3b085c', 'p3_recovery.py': '8c5374c213ca84dcd2453c57fe1b462841a421e66f3c0cb80892c3909a8f0b63', 'p3_runtime.py': '92c3c6fa44b9ead2fc956dd62fc06d2785f576ddadea7950b6f12dcb6e363960', 'p3_service.py': '1ef2b03bccd5c658d693a83de9274d39d647e15562e8191bf342cd4f47fe7597', 'p3_snapshot.py': '26db6b3a5982bdea69968be9bdc83f5e4f9973032f31687296badd6b8c4f50b0', 'p3_topology.py': '04910fc475b445d778b934593dd7a1ce8ab84230f42c42b631a3dcd6a2755437', 'p3_types.py': 'b8e2cca7d33cdb9e5dab1b9830e3728673e757601775948e92a184fd79edf8f5', 'tests/__init__.py': 'e6bcabfc2410de8a567234a7a5cf9f30898c9a398354768eb98521c63b1023dd', 'tests/legacy_r002.py': 'ab5dd5876004a23af968ab026c5b4f3841a5dfd8f580edc3744eff5ae1fac0e4', 'tests/test_abort_fence.py': 'd5f9d5589ae2b568e08feece607a9332e4017f70ebf1ac82de42cfbe80474068', 'tests/test_independent_nodes.py': '2c3c7fdf4990b8aef5f1d2674537633d0c89c595aef378a2c73f4898bd233c57', 'tests/test_issued_relation.py': '0e73f0b88d912ab98d218ccd2ea6bb9d95cdd57e2ab3aa972e7a65b54da7c5e1', 'tests/test_owner_lifecycle.py': '550f191a9ab532857f2f8fb457f6ed414f020b81c805b55e515239b915e89b73', 'tests/test_pre_export_recovery.py': 'f3f4110da19cabae976d54ae4aa754cb2fd5af688003bccbe1660c71d53b5101', 'tests/test_reference.py': '2f6ddc409c9d452d62f7b7255d96fc9204fecccab44dd3d5fec358a9defe2d3e', 'tests/test_snapshot.py': '018e525af43a6bd3a30644673fabe7570dfa21dc2c0184edbaabf60e0e4c8e8e', 'tests/test_wide_groups.py': 'f6d56b2e96b86492c60154db32cc9cb8c0d70662ec36ac35e06c773c043d8504', 'verify.py': '73605fe269e1a3c9cacc10da58dfc612611c1bc93d92287dc5a69614674d2ee0'}
DIST = 'p3_group_transfer'
DIST_INFO = DIST+'-'+VERSION+'.dist-info'
WHEEL_NAME = DIST+'-'+VERSION+'-py3-none-any.whl'
CLI = '"""Command wrapper; candidate scripts remain isolated from the caller."""\nimport os\nimport sys\nfrom pathlib import Path\nfrom . import __version__, RUNTIME_COMMIT\n\nCOMMANDS = {"demo": "demo.py", "verify": "verify.py", "compare": "compare.py", "node": "p3_node.py", "snapshot": "p3_snapshot.py"}\nHELP = \'\'\'P3 Group Transfer (1.0.0)\nUsage: p3 --version | path | demo [args] | verify | compare | node [args] | snapshot [args]\n  demo       Run the filing example or --scenario cycle\n  verify     Run the regression suite on the installed reference\n  compare    Reproduce the reference selection experiment\n  node       Standalone service/client (node --help)\n  snapshot   Offline node snapshot and verification (snapshot --help)\n  path       Locate the installed, pinned reference tree\nThe current runtime supports CPython 3.12/3.13 on Linux/macOS.\nUse fresh owner-local runtime directories; never write into the installed tree.\n\'\'\'\ndef main():\n    args = sys.argv[1:]\n    if args in ([], ["-h"], ["--help"]):\n        print(HELP, end="")\n        return 0\n    if args == ["--version"]:\n        print("P3 Group Transfer " + __version__ + " (base runtime " + RUNTIME_COMMIT + "; scalar reference)")\n        return 0\n    reference = Path(__file__).resolve().parent / "reference"\n    if args == ["path"]:\n        print(reference)\n        return 0\n    if args[0] not in COMMANDS:\n        print("Unknown command; use p3 --help", file=sys.stderr)\n        return 2\n    if sys.platform not in ("darwin", "linux") or sys.implementation.name != "cpython" or sys.version_info[:2] not in ((3,12),(3,13)):\n        print("Unsupported reference runtime; use CPython 3.12/3.13 on Linux/macOS", file=sys.stderr)\n        return 2\n    script = reference / COMMANDS[args[0]]\n    # Exec, not an intermediate supervisor: preserve the service PID, signals and status.\n    # Run an absolute script path with isolated environment/user imports and bytecode disabled.\n    os.execv(sys.executable, [sys.executable, "-E", "-s", "-S", "-B", str(script), *args[1:]])\n    return 2\n'
QUICKSTART = '# P3 Group Transfer 1.0.0\n\nUse CPython 3.12 or 3.13 on Linux/macOS with SQLite, venv and ensurepip. No third-party runtime dependencies. Verify the wheel digest before installation.\n\n```sh\npython3.12 -m venv ./p3-env\n./p3-env/bin/python -m pip install --no-index --no-deps ./p3_group_transfer-1.0.0-py3-none-any.whl\n./p3-env/bin/p3 --version\n./p3-env/bin/p3 demo\n./p3-env/bin/p3 demo --scenario cycle\n./p3-env/bin/p3 compare\n./p3-env/bin/p3 verify\n```\n\n`p3 path` locates the installed reference tree. See README.md and docs/independent-nodes.md, docs/owner-integration.md, docs/offline-snapshots.md and docs/release-validation.md there. Use fresh private runtime stores, cooperative authenticated peers and authorized SSH forwarding. Do not restore individual stale stores into a running network or write in the installed tree. The runtime has no guarantee of industrial real-time performance, arbitrary multi-party coordination, adversarial-peer tolerance or atomicity with external devices. PolyForm Noncommercial 1.0.0; commercial use outside the license requires a separate agreement.\n'

def require(ok, code):
    if not ok: raise ValueError(code)
def sha(b): return hashlib.sha256(b).hexdigest()
def js(x): return json.dumps(x, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False).encode()+b"\n"
def pinned_data(folder, manifest):
    folder=Path(folder)
    require(folder.is_dir() and not folder.is_symlink(),"SOURCE_DIRECTORY")
    data={}
    for n,h in sorted(manifest.items()):
        rel=Path(n)
        require(not rel.is_absolute() and ".." not in rel.parts and "\\" not in n,"SOURCE_PATH")
        p=folder
        for part in rel.parts:
            p=p/part
            require(not p.is_symlink(),"SOURCE_SYMLINK")
        require(stat.S_ISREG(p.lstat().st_mode),"SOURCE_FILE")
        b=p.read_bytes()
        require(sha(b)==h,"SOURCE_HASH_MISMATCH")
        data[n]=b
    return data
def write_new(path,b):
    with Path(path).open("xb") as f: f.write(b)
def wheel_entries(data, manifest):
    require(set(data)==set(manifest) and all(sha(data[n])==h for n,h in manifest.items()),"BUILD_INPUT")
    require({"LICENSE","NOTICE","demo.py","verify.py","compare.py","p3_node.py","p3_service.py","p3_runtime.py","p3_recovery.py","p3_topology.py","p3_types.py","p3_cluster.py","tests/__init__.py","tests/legacy_r002.py"}<=set(data),"REQUIRED_RUNTIME")
    # Explicit pinned allowlist only; never enumerate untracked files or private archives.
    e={DIST+"/reference/"+n:b for n,b in data.items()}
    e[DIST+"/__init__.py"]=("__version__ = "+repr(VERSION)+"\nRUNTIME_COMMIT = "+repr(RUNTIME_COMMIT)+"\n").encode()
    e[DIST+"/__main__.py"]=b"from .cli import main\nraise SystemExit(main())\n"
    e[DIST+"/cli.py"]=CLI.encode()
    e[DIST+"/QUICKSTART.md"]=QUICKSTART.encode()
    e[DIST+"/REFERENCE_MANIFEST.json"]=js(manifest)
    e[DIST_INFO+"/METADATA"]=("Metadata-Version: 2.1\nName: p3-group-transfer\nVersion: "+VERSION+
        "\nSummary: Owner-local group transfer between distributed models (reference implementation)"
        "\nRequires-Python: >=3.12,<3.14\nLicense: PolyForm Noncommercial 1.0.0"
        "\nClassifier: Operating System :: MacOS :: MacOS X\nClassifier: Operating System :: POSIX :: Linux"
        "\nClassifier: Programming Language :: Python :: 3.12\nClassifier: Programming Language :: Python :: 3.13"
        "\nProject-URL: Source, https://github.com/kljnepk/p3-group-transfer"
        "\nDescription-Content-Type: text/markdown\n\n"+QUICKSTART).encode()
    e[DIST_INFO+"/WHEEL"]=b"Wheel-Version: 1.0\nGenerator: p3-release-builder-1.0.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    e[DIST_INFO+"/entry_points.txt"]=b"[console_scripts]\np3 = p3_group_transfer.cli:main\n"
    e[DIST_INFO+"/top_level.txt"]=b"p3_group_transfer\n"
    for n in ("LICENSE","NOTICE"): e[DIST_INFO+"/"+n]=data[n]
    csvbuf=io.StringIO(newline="")
    writer=csv.writer(csvbuf,lineterminator="\n")
    for n,b in sorted(e.items()):
        h=base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip("=")
        writer.writerow((n,"sha256="+h,str(len(b))))
    writer.writerow((DIST_INFO+"/RECORD","",""))
    e[DIST_INFO+"/RECORD"]=csvbuf.getvalue().encode()
    return e
def build_bytes(data,manifest):
    e=wheel_entries(data,manifest)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as z:
        # Fixed ZIP metadata; ZIP_STORED avoids compressor/version differences.
        for n,b in sorted(e.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0))
            i.create_system=3; i.external_attr=0o100644<<16
            z.writestr(i,b,compress_type=zipfile.ZIP_STORED)
    result=buf.getvalue()
    verify_wheel(result,data,manifest)
    return result
def verify_wheel(b,data,manifest):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=z.namelist()
        require(z.testzip() is None and len(names)==len(set(names)),"WHEEL_CRC")
        expected=wheel_entries(data,manifest)
        require(set(names)==set(expected) and all(z.read(n)==v for n,v in expected.items()),"WHEEL_CONTENTS")
        rec=list(csv.reader(io.StringIO(z.read(DIST_INFO+"/RECORD").decode())))
        require(len(rec)==len(names) and {r[0] for r in rec}==set(names),"RECORD_COVERAGE")
        for n,h,size in rec:
            if n==DIST_INFO+"/RECORD": require(h==size=="","RECORD_SELF")
            else:
                value=z.read(n)
                require(h=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(value).digest()).decode().rstrip("=") and int(size)==len(value),"RECORD_HASH")
    return len(names)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True,help="Existing directory; wheel must not already exist")
    a=p.parse_args()
    require(len(CANDIDATE_MANIFEST)==51,"CANDIDATE_PIN_COUNT")
    data=pinned_data(a.source,CANDIDATE_MANIFEST)
    b=build_bytes(data,CANDIDATE_MANIFEST)
    write_new(a.output/WHEEL_NAME,b)
    print(json.dumps({"wheel":WHEEL_NAME,"sha256":sha(b),"candidate_files":len(data),"wheel_entries":verify_wheel(b,data,CANDIDATE_MANIFEST),"runtime_commit":RUNTIME_COMMIT,"public_commit":PUBLIC_COMMIT},sort_keys=True))
    return 0
if __name__=="__main__": raise SystemExit(main())
