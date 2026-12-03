#!/usr/bin/env python3
"""Can a googlefonts fork's pinned pip requirements be moved off versions with known advisories
without changing the fonts it builds?

Question answered, per fork and requirements file (googlefonts-project-template layout:
`pip install -Ur requirements.txt`, then `gftools builder` on each sources/config*.yaml):

  plan   the smallest update: every exact pin `name==v` becomes `name>=max(v, fix)` (fix = the
         lowest release no stored OSV advisory affects, from tools/fork_deps_fixes.py), and uv
         resolves the LOWEST versions that satisfy all of them together on --python
         (`uv pip compile --resolution lowest-direct`). When no solution exists (another pin caps
         the package, e.g. diffenator2 caps protobuf at 3.20.3), the package the conflict names is
         relaxed and raised to the highest release that still resolves; it is reported as
         relaxed, with the advisories left. The new pins are written back into the file in place
         (same order, same comments), and the whole new set is checked against api.osv.dev again.
  --freeze-core  the fallback when the full update does not give CLEAN or SAME-AS-BEFORE: the font
         toolchain (CORE: gftools, fontmake, glyphsLib, ufo2ft, ...) keeps its pins unless an
         advisory, a missing wheel or an IMPLIES rule moves it; fewer advisories are fixed (protobuf
         stays below gftools' cap), the build is closer to the one that made the shipped fonts.
  build  the repository at the commit METADATA.pb pins, built once with the original file
         (on the first Python of --old-pythons that installs it) and once with the new one,
         each in a fresh uv venv, as the template Makefile does. A package whose source
         distribution cannot be built on this machine (a missing system library: pycairo needs
         libcairo2-dev) is left out of the venv and the rest of the complete freeze installed
         with --no-deps; it is recorded as not_installed (QA/proof tools, not the compiler).
  gate   each font METADATA.pb lists (source_file -> dest_file) from both builds against the
         binary google/fonts ships, with tools/functional_gate.py (cmap, shaping, rendering,
         names, line spacing, advances, GDEF, hinting), plus a table-by-table byte comparison
         of the old and the new build (head timestamps and checksum ignored).

Verdict per fork (verdict()): CLEAN (new build passes the gate on every font), SAME-AS-BEFORE (new
build byte-identical to the old one table by table), UNCHANGED (new build passes every check the
old build passes, and fails the rest with identical findings), CLEAN-EXCEPT-AALT (the old build
passes the gate; the new one differs only in runs with aalt on: fontTools 4.48.0 / 4.58.1's aalt
changes), NEW-BUILD-FAILED or REGRESSION.

  python3 -I tools/dep_security/dep_bump.py run <fork name, e.g. Agu-Display> \
      --db ~/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
      --gf ~/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02

Scratch: $TMPDIR/dep-security/<fork> (checkouts, builds; removed with --clean) and
~/.cache/dep-security-venvs (venvs hardlinked from the uv cache, removed after each build).
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.specifiers import SpecifierSet
from packaging.version import Version

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ARCHIVE = os.path.expanduser("~/compartilhado/upstream_repos/repo_archive")
GATE_PY = os.path.expanduser("~/compartilhado/gftools/venv/bin/python3")
SCRATCH = os.path.join(os.environ.get("TMPDIR", os.path.expanduser("~/compartilhado/tmp")), "dep-security")
VENVS = os.path.expanduser("~/.cache/dep-security-venvs")


def sh(cmd, cwd=None, env=None, log=None, timeout=None):
    t = time.time()
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if log:
        with open(log, "a") as fh:
            fh.write(f"$ {' '.join(cmd) if isinstance(cmd, list) else cmd}  (cwd={cwd}, {time.time() - t:.0f}s, exit {r.returncode})\n")
            fh.write(r.stdout[-20000:] + r.stderr[-20000:] + "\n")
    return r


def info(db, fork):
    row = db.execute("""SELECT fork, "commit", mirror FROM repos WHERE lower(fork) LIKE ?""",
                     (f"%/{fork.lower()}",)).fetchall()
    if len(row) != 1:
        sys.exit(f"{fork}: {len(row)} (fork, commit) pairs; give one with a single pinned commit")
    url, commit, mirror = row[0]
    fams = [r[0] for r in db.execute('SELECT family FROM families WHERE fork=? AND "commit"=?', (url, commit))]
    files = [r[0] for r in db.execute('SELECT path FROM dep_files WHERE fork=? AND "commit"=? ORDER BY path', (url, commit))]
    return dict(fork=url, commit=commit, mirror=os.path.join(ARCHIVE, mirror), families=fams, dep_files=files)


def fixes(db):
    return {(n, p): f for n, p, f in db.execute("SELECT name, pinned, fix FROM dep_fixes")}


def releases(db):
    rel = {}
    for n, v, y in db.execute("SELECT name, version, yanked FROM pypi_releases"):
        try:
            ver = Version(v)
        except Exception:
            continue
        if not y and not ver.is_prerelease:
            rel.setdefault(n, []).append(ver)
    return {n: sorted(vs) for n, vs in rel.items()}


# ---------------------------------------------------------------- plan

def parse_line(line):
    body = line.split(" #", 1)[0].strip()
    if not body or body.startswith(("#", "-")) or "://" in body:
        return None
    try:
        r = Requirement(body)
    except InvalidRequirement:
        return None
    specs = list(r.specifier)
    if len(specs) == 1 and specs[0].operator in ("==", "===") and "*" not in specs[0].version:
        return r, specs[0].version
    return r, None


# Compatibility caps, as uv constraints, applied when the trigger package is in the file. Each was
# measured; the advisories they leave are reported like any other.
CAPS = [  # (constraint, trigger package, trigger version specifier or None = any version)
    # fs (PyFilesystem2; fontTools.ufoLib and ufoLib2 import it) calls
    # pkg_resources.declare_namespace, and setuptools 82.0.0 removed pkg_resources: with it every
    # UFO build fails at import ("No module named 'pkg_resources'"; Agu-Display trial and a probe of
    # 78.1.1 / 80.9.0 / 81.0.0 / 82.0.0 / 84.2.1 on Python 3.11.15, 2026-12-03). 78.1.1+ fixes the
    # high path-traversal advisory; below 82 remain GHSA-h35f-9h28-mq5c (sdist MANIFEST.in) and
    # GHSA-xmj3-9gf7-h52w (Windows paths in legacy wheels), neither reached by a font build.
    ("setuptools<82", "fs", None),
    # gftools 0.9.10 declares no protobuf cap but its builder loads fonts_public_pb2 with protobuf<4
    # only: with 5.29.6 and gflanguages 0.4.0 "generated code is out of date", with gflanguages 0.7.8
    # (gfmetadata) "duplicate file name fonts_public.proto" (Calistoga, 2026-12-03). gftools 0.9.9's
    # builder never loads it (Kite-One CLEAN on protobuf 5.29.6); 0.9.21 declares protobuf<4 itself.
    ("protobuf<4", "gftools", ">=0.9.10,<0.9.21"),
]


# Optional dependencies a frozen file installs without naming the extra that declares their
# minimum version (pip freeze drops extras): requested here when the companion package is in the
# file, so uv enforces those minimums. fontTools >= 4.5x calls uharfbuzz.serialize_with_tag
# (repacker extra); with the frozen uharfbuzz every GSUB/GPOS build failed (Agu-Display trial,
# "module 'uharfbuzz' has no attribute 'serialize_with_tag'", 2026-12-03).
# Only the measured one: requesting fontTools' other extras also imports their MAXIMA (fontTools
# 4.43's `lxml` extra caps lxml below 5, which kept lxml 4.9.4 and its high-rated XXE advisory in
# the fontTools 4.43.0 variants, 2026-12-03).
EXTRAS = {
    "fonttools": {"repacker": "uharfbuzz"},
}


# Version couplings no package declares, measured: (package, above this version, needs package,
# at least this version). See tools/dep_security/probes/.
IMPLIES = [
    # fontTools > 4.55.3 annotates Transform with string types; ufoLib2 < 0.17.1 (cattrs) cannot
    # read fontmake's JSON instance UFOs back ("Not enough values ... ForwardRef('float')"):
    # every instance build fails (Agu-Display, probes/ufolib2_json_load.py, 2026-12-03)
    ("fonttools", "4.55.3", "ufolib2", "0.17.1"),
    # gflanguages before 0.5.0 declares a bare `protobuf` but its generated code needs protobuf < 4;
    # 0.5.0-0.7.7 declare <4; 0.7.8+ go through gfmetadata (protobuf >= 6.33). gftools 0.9.10's
    # builder imports it (Calistoga, probes/pb2_import.sh, 2026-12-03)
    ("protobuf", "3.20.3", "gflanguages", "0.7.8"),
    # fontTools 4.58's feaLib builder sorts the glyphs of class pair positioning; ufo2ft < 2.31.0 hands
    # it GlyphName objects ("'<' not supported between instances of 'GlyphName'"). Measured on Phudu:
    # with fontTools 4.60.2, ufo2ft 2.28.0, 2.29.0, 2.30.0 fail, 2.31.0 and 3.0.0 build
    # (probes/ufo2ft_fonttools_build-DTPhudu.txt); with ufo2ft 2.28.0, fontTools 4.43.0 to 4.57.0
    # build, 4.58.0 to 4.60.0 fail (probes/fonttools_with_ufo2ft228-DTPhudu.txt)
    ("fonttools", "4.57.0", "ufo2ft", "2.31.0"),
]


# The font toolchain: with --freeze-core these keep their pins unless an advisory, a missing wheel
# or an IMPLIES rule moves them (the fallback when a full update does not build the same fonts).
CORE = {"gftools", "fontmake", "glyphslib", "ufo2ft", "fontmath", "cu2qu", "booleanoperations",
        "skia-pathops", "cffsubr", "compreffor", "statmake", "defcon", "fontparts", "mutatormath",
        "ufoprocessor", "fontfeatures", "babelfont", "glyphsets", "axisregistry", "gflanguages", "ufomerge"}
FREEZE = False
HOLD = {}  # name -> Version: --hold pins (a trade-off to measure, e.g. fonttools==4.43.0)


def compile_floors(reqs, floors, python, workdir, log, tag):
    """uv's lowest resolution of reqs (parsed lines) with name -> minimum version floors."""
    lines = []
    present = {canonicalize_name(r.name) for r, _, _ in reqs if r is not None}
    floors = dict(floors)  # couplings follow the floors of THIS attempt (after any relaxation)
    floors.update({n: v for n, v in HOLD.items() if n in floors})
    for a_, above, b_, least in IMPLIES:
        if a_ in floors and b_ in floors and floors[a_] > Version(above):
            floors[b_] = max(floors[b_], Version(least))
    floors.update({n: v for n, v in HOLD.items() if n in floors})  # a --hold overrides couplings: it is what is measured
    for r, pin, raw in reqs:
        if r is None:
            lines.append(raw)
            continue
        name = canonicalize_name(r.name)
        ex = set(r.extras) | {e for e, trig in EXTRAS.get(name, {}).items() if trig in present}
        extras = f"[{','.join(sorted(ex))}]" if ex else ""
        marker = f"; {r.marker}" if r.marker else ""
        spec = f">={floors[name]}" if name in floors else (f">={pin}" if pin else str(r.specifier))
        lines.append(f"{r.name}{extras}{spec}{marker}")
    fin = os.path.join(workdir, f"floors-{tag}.in")
    with open(fin, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    fout = os.path.join(workdir, f"resolved-{tag}.txt")
    names = {canonicalize_name(r.name) for r, _, _ in reqs if r is not None}
    pins_now = {canonicalize_name(r.name): pin for r, pin, _ in reqs if r is not None and pin}
    caps = [c for c, trigger, spec in CAPS if trigger in names
            and (spec is None or (pins_now.get(trigger) and Version(pins_now[trigger]) in SpecifierSet(spec)))]
    caps += [f"{n}=={v}" for n, v in HOLD.items()]
    if FREEZE:  # hold the toolchain at its floor (its pin, or what an advisory/wheel/rule needs)
        caps += [f"{r.name}=={floors[canonicalize_name(r.name)]}" for r, pin, _ in reqs
                 if r is not None and pin and canonicalize_name(r.name) in CORE and canonicalize_name(r.name) in floors]
    cfile = os.path.join(workdir, "caps.txt")
    with open(cfile, "w") as fh:
        fh.write("\n".join(caps) + "\n")
    r = sh(["uv", "pip", "compile", fin, "-o", fout, "--python-version", python, "--resolution", "lowest-direct",
            "-c", cfile, "--no-header", "--no-annotate", "--quiet"], log=log)
    if r.returncode:
        return None, r.stderr
    resolved = {}
    for ln in open(fout):
        q = parse_line(ln)
        if q and q[1]:
            resolved[canonicalize_name(q[0].name)] = q[1]
    return resolved, ""


def plan_file(text, fx, rel, python, workdir, log, extra=None):
    """New text for one requirements file, the changes made, and the fixes that had to be given up.

    Every pin gets the floor max(pin, fix). When uv finds no solution, the vulnerable package the
    conflict names is relaxed back to its pin, and its floor is then raised to the highest release
    that still resolves (bisection over its releases): the best version reachable without changing
    other requirements' upper bounds."""
    lines = text.splitlines()
    reqs = []
    for ln in lines:
        p = parse_line(ln)
        if p:
            reqs.append((p[0], p[1], ln))
        elif ln.strip().startswith(("-e", "git+", "http")) or "://" in ln:
            reqs.append((None, None, ln))
    os.makedirs(workdir, exist_ok=True)
    pins = {canonicalize_name(r.name): pin for r, pin, _ in reqs if r is not None and pin}
    floors = {n: max(Version(v), Version(fx[(n, v)])) for n, v in pins.items() if (n, v) in fx}
    floors.update({n: Version(v) for n, v in pins.items() if n not in floors})
    for n, v in (extra or {}).items():  # floors learnt from a previous round's OSV re-check
        if n in floors:
            floors[n] = max(floors[n], v)
    relaxed, n = [], 0
    while True:
        n += 1
        resolved, err = compile_floors(reqs, floors, python, workdir, log, f"try{n}")
        if resolved is not None:
            break
        names = [m for m in floors if (m, pins.get(m)) in fx and m not in relaxed and Version(str(floors[m])) > Version(pins[m])
                 and re.search(r"(?<![\w-])" + re.escape(m) + r"(?![\w-])", err.lower().replace("_", "-"))]
        if not names:
            return None, err.strip().splitlines()[-12:], relaxed
        culprit = names[0]
        relaxed.append(culprit)
        floors[culprit] = Version(pins[culprit])
    for m in relaxed:  # raise each relaxed floor as far as it still resolves
        cands = [v for v in rel.get(m, []) if v > Version(pins[m])]
        lo, hi, best = 0, len(cands) - 1, None
        while lo <= hi:
            mid = (lo + hi) // 2
            trial = dict(floors, **{m: cands[mid]})
            ok, _ = compile_floors(reqs, trial, python, workdir, log, f"bisect-{m}")
            if ok is not None:
                best, lo = cands[mid], mid + 1
            else:
                hi = mid - 1
        if best:
            floors[m] = best
    resolved, err = compile_floors(reqs, floors, python, workdir, log, "final")
    if resolved is None:
        return None, err.strip().splitlines()[-12:], relaxed
    out, changes, seen = [], [], set()
    for ln in lines:
        p = parse_line(ln)
        if p and p[1]:
            name = canonicalize_name(p[0].name)
            seen.add(name)
            new = resolved.get(name)
            if new and new != p[1]:
                ln = re.sub(r"(===?)\s*" + re.escape(p[1]), lambda m: m.group(1) + new, ln, count=1)
                changes.append((p[0].name, p[1], new, (name, p[1]) in fx))
        elif p:
            seen.add(canonicalize_name(p[0].name))
        out.append(ln)
    added = sorted(set(resolved) - seen)
    if added:
        out.append("# added by the dependency update (new requirements of updated packages)")
        out += [f"{a}=={resolved[a]}" for a in added]
        changes += [(a, "", resolved[a], False) for a in added]
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), changes, relaxed


PYPI = {}    # name -> sorted stable releases
FILES = {}   # (name, version) -> wheel file names


def pypi(name):
    if name not in PYPI:
        url = f"https://pypi.org/pypi/{name}/json"
        d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "font-repo-census"}), timeout=60))
        vs = []
        for v, files in d.get("releases", {}).items():
            try:
                ver = Version(v)
            except Exception:
                continue
            if files and not ver.is_prerelease and not all(f.get("yanked") for f in files):
                vs.append(ver)
                FILES[(name, str(ver))] = [f["filename"] for f in files if f["filename"].endswith(".whl")]
        PYPI[name] = sorted(vs)
    return PYPI[name]


def compiled(name):
    """Does the package ship platform wheels (a C/Cython extension)? A pure-Python package
    (sdist only, or py3-none-any wheels) installs from its sdist on any Python."""
    pypi(name)
    return any(not fn[:-4].endswith("-any") for (n, _), fns in FILES.items() if n == name for fn in fns)


def wheel_ok(name, version, python):
    """Can this Linux x86_64 CPython `python` (e.g. 3.11.15) install `name==version` without
    compiling it? True for pure-Python packages; for compiled ones, a matching wheel must exist."""
    pypi(name)
    if not compiled(name):
        return True
    minor = int(python.split(".")[1])
    for fn in FILES.get((name, str(Version(version))), []):
        parts = fn[:-4].split("-")
        if len(parts) < 5:
            continue
        pytags, abi, plat = parts[-3].split("."), parts[-2], parts[-1]
        if not (plat == "any" or ("linux" in plat and "x86_64" in plat)):
            continue
        for t in pytags:
            if t in ("py3", "py2.py3") or t == f"cp3{minor}" or (abi == "abi3" and t.startswith("cp3") and int(t[3:] or 0) <= minor):
                return True
    return False


def lowest_with_wheel(name, above, python):
    """The lowest stable release above `above` with a wheel for `python`, if any release has one."""
    for v in pypi(name):
        if v > Version(above) and wheel_ok(name, str(v), python):
            return v
    return None


def lowest_clean(name, above):
    """The lowest stable PyPI release of name above `above` that OSV reports nothing for."""
    pypi(name)
    cands = [v for v in PYPI[name] if v > Version(above)]
    if not cands:
        return None
    hits = osv_check([(name, str(v)) for v in cands])
    for v in cands:
        if f"{name}=={v}" not in hits:
            return v
    return None


def osv_check(pins):
    body = json.dumps({"queries": [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in pins]}).encode()
    req = urllib.request.Request("https://api.osv.dev/v1/querybatch", data=body, headers={"Content-Type": "application/json"})
    res = json.load(urllib.request.urlopen(req, timeout=60))["results"]
    return {f"{n}=={v}": [x["id"] for x in r.get("vulns", [])] for (n, v), r in zip(pins, res) if r.get("vulns")}


def pins_of(text):
    out = []
    for ln in text.splitlines():
        p = parse_line(ln)
        if p and p[1]:
            out.append((canonicalize_name(p[0].name), p[1]))
    return out


# ---------------------------------------------------------------- build

def checkout(inf, dest):
    if os.path.isdir(os.path.join(dest, ".git")):
        return
    sh(["git", "clone", "-q", "--shared", "--no-checkout", inf["mirror"], dest])
    r = sh(["git", "-C", dest, "checkout", "-q", inf["commit"]])
    if r.returncode:
        sys.exit(r.stderr)


EXCLUDED = {}


def build(src, reqfile_text, reqname, pythons, label, outdir, log):
    """Build the template way in a copy of src with reqname replaced; returns (python, fonts dir) or (None, reason)."""
    work = os.path.join(os.path.dirname(src), f"build-{label}")
    if os.path.isdir(work):
        shutil.rmtree(work)
    sh(["git", "clone", "-q", "--shared", src, work])
    sh(["git", "-C", work, "checkout", "-q", sh(["git", "-C", src, "rev-parse", "HEAD"]).stdout.strip()])
    with open(os.path.join(work, reqname), "w") as fh:
        fh.write(reqfile_text)
    venv = os.path.join(VENVS, f"{os.path.basename(os.path.dirname(src))}-{label}")
    last = ""
    for py in pythons:
        if os.path.isdir(venv):
            shutil.rmtree(venv)
        env = dict(os.environ, UV_LINK_MODE="hardlink", VIRTUAL_ENV=venv)
        # as the template Makefile: `python3 -m venv venv` (on Python <= 3.11 it seeds pip and
        # setuptools, whose pkg_resources fs imports); uv only installs into it
        interp = sh(["uv", "python", "find", py], log=log).stdout.strip()
        if not interp:  # the CI's Python (3.8, 3.9) may not be installed yet: uv fetches it
            sh(["uv", "python", "install", py], log=log, timeout=1800)
            interp = sh(["uv", "python", "find", py], log=log).stdout.strip()
        r = sh([interp, "-m", "venv", venv], log=log) if interp else None
        if not interp or r.returncode:
            last = f"python {py}: no interpreter or venv failed"
            continue
        r = sh(["uv", "pip", "install", "-q", "-r", reqname], cwd=work, env=env, log=log, timeout=3600)
        excluded, nodeps = [], False
        if r.returncode and "unsatisfiable" in r.stderr:
            # an old freeze can be inconsistent (Calistoga: fonttools==4.43.0 with unicodedata2==14.0.0);
            # the pip of its day installed it anyway, as --no-deps does
            nodeps = True
            r = sh(["uv", "pip", "install", "-q", "--no-deps", "-r", reqname], cwd=work, env=env, log=log, timeout=3600)
        while r.returncode:
            # a package whose sdist does not build here (no system library, e.g. pycairo without
            # libcairo2-dev) is left out of THIS venv, and the rest of the file -- a complete
            # freeze -- installed without dependency resolution; the file itself keeps every pin
            m = re.search(r"Failed to build `([A-Za-z0-9_.-]+)==", r.stderr)
            if not m or len(excluded) >= 5:
                break
            excluded.append(canonicalize_name(m.group(1)))
            filt = os.path.join(venv, "requirements-verify.txt")
            with open(filt, "w") as fh:
                for ln in reqfile_text.splitlines():
                    p = parse_line(ln)
                    if not (p and canonicalize_name(p[0].name) in excluded):
                        fh.write(ln + "\n")
            r = sh(["uv", "pip", "install", "-q", "--no-deps", "-r", filt], cwd=work, env=env, log=log, timeout=3600)
            nodeps = True
        for _ in range(3 if nodeps and not r.returncode else 0):
            # --no-deps skips requirements the freeze lacks on this Python (a freeze made on 3.11
            # has no exceptiongroup, which cattrs needs below 3.11): add what `uv pip check` says is
            # missing, as pip's own -r install would, except the packages left out above
            chk = sh(["uv", "pip", "check"], env=env, log=log)
            miss = {m.group(1): m.group(2) for m in re.finditer(
                r"requires `([A-Za-z0-9_.-]+)([^`;]*)(?:;[^`]*)?`, but it's not installed", chk.stdout + chk.stderr)}
            miss = {k: v for k, v in miss.items() if canonicalize_name(k) not in excluded}
            if not miss:
                break
            sh(["uv", "pip", "install", "-q", "--no-deps"] + [k + v.strip() for k, v in miss.items()], env=env, log=log)
        if r.returncode:
            last = f"python {py}: install failed: " + " | ".join(r.stderr.strip().splitlines()[-6:])
            continue
        EXCLUDED[label] = excluded
        benv = dict(os.environ, VIRTUAL_ENV=venv, PATH=f"{venv}/bin:" + os.environ["PATH"])
        benv.pop("PYTHONPATH", None)
        cfgs = sorted(f for f in os.listdir(os.path.join(work, "sources")) if re.match(r"config.*\.ya?ml$", f))
        ok = True
        for c in cfgs:
            r = sh(["gftools", "builder", f"sources/{c}"], cwd=work, env=benv, log=log, timeout=7200)
            if r.returncode:
                ok = False
                last = f"python {py}: gftools builder sources/{c} failed: " + " | ".join((r.stdout + r.stderr).strip().splitlines()[-6:])
                break
        sh(["uv", "pip", "freeze"], env=env, log=os.path.join(outdir, f"{label}-installed.txt"))
        shutil.rmtree(venv)
        if ok:
            return py, work
    return None, last


# ---------------------------------------------------------------- gate

def shipped_files(gf, ref, family):
    meta = sh(["git", "-C", gf, "show", f"{ref}:{family}/METADATA.pb"]).stdout
    return re.findall(r'source_file:\s*"([^"]+)"\s*dest_file:\s*"([^"]+)"', meta)


COMPARE = r'''
import sys
from fontTools.ttLib import TTFont
a, b = TTFont(sys.argv[1]), TTFont(sys.argv[2])
diff = []
for t in sorted(set(a.keys()) | set(b.keys())):
    if t == "GlyphOrder":
        continue
    if t not in a or t not in b:
        diff.append(t + "(missing)"); continue
    if t == "head":
        ha, hb = a["head"], b["head"]
        f = [k for k in vars(ha) if k not in ("modified", "created", "checkSumAdjustment") and getattr(ha, k) != getattr(hb, k, None)]
        if f: diff.append("head:" + ",".join(f))
        continue
    if a.reader[t] != b.reader[t]:
        diff.append(t)
print(" ".join(diff) if diff else "IDENTICAL")
'''


def gate(gf, ref, family, built_dir, label, outdir, log):
    res = []
    for src, dest in shipped_files(gf, ref, family):
        if not dest.lower().endswith((".ttf", ".otf")):
            continue
        built = os.path.join(built_dir, src)
        shipped = os.path.join(os.path.dirname(built_dir), "shipped", os.path.basename(dest))  # scratch, not evidence
        os.makedirs(os.path.dirname(shipped), exist_ok=True)
        with open(shipped, "wb") as fh:
            fh.write(subprocess.run(["git", "-C", gf, "show", f"{ref}:{family}/{dest}"], capture_output=True).stdout)
        if not os.path.exists(built):
            res.append(dict(file=dest, source=src, verdict="NOT BUILT"))
            continue
        j = os.path.join(outdir, f"gate-{label}-{os.path.basename(dest)}.json")
        os.makedirs(os.path.join(os.path.dirname(built_dir), f"gatework-{label}"), exist_ok=True)
        r = sh([GATE_PY, os.path.join(REPO, "tools", "functional_gate.py"), shipped, built, "--json", j,
                "--workdir", os.path.join(os.path.dirname(built_dir), f"gatework-{label}")], log=log, timeout=7200)
        verdict = {0: "PASS", 1: "FAIL"}.get(r.returncode, "ERROR")
        failed = []
        if os.path.exists(j):
            d = json.load(open(j))
            failed = [k for k, v in d.get("checks", d).items() if isinstance(v, dict) and v.get("status") == "FAIL"]
        res.append(dict(file=dest, source=src, verdict=verdict, failed=failed))
    return res


def compare_builds(old_dir, new_dir, files):
    out = {}
    for src, dest in files:
        if not dest.lower().endswith((".ttf", ".otf")):
            continue
        a, b = os.path.join(old_dir, src), os.path.join(new_dir, src)
        if os.path.exists(a) and os.path.exists(b):
            r = subprocess.run([GATE_PY, "-c", COMPARE, a, b], capture_output=True, text=True)
            out[dest] = r.stdout.strip() or r.stderr.strip()[-200:]
        else:
            out[dest] = "missing in " + ("old" if not os.path.exists(a) else "new")
    return out


# ---------------------------------------------------------------- verdict

def verdict(rep, outdir):
    """CLEAN: every font of the new build passes the gate. SAME-AS-BEFORE: new build byte-identical
    to the old one, table by table. UNCHANGED: the new build passes every check the old build
    passes and fails the others with identical findings (the repository's own build already
    differed from the release in those, the update changes nothing about it). Otherwise
    NEW-BUILD-FAILED or REGRESSION."""
    gn, go = rep.get("gate_new") or [], rep.get("gate_old") or []
    if not (rep.get("build") or {}).get("new", {}).get("python"):
        return "NEW-BUILD-FAILED"
    if gn and all(g["verdict"] == "PASS" for g in gn):
        return "CLEAN"
    on = rep.get("old_vs_new")
    if on and all(v == "IDENTICAL" for v in on.values()):
        return "SAME-AS-BEFORE"
    if gn and go and len(gn) == len(go):
        only_aalt = True
        for g in gn:
            fn = os.path.join(outdir, f"gate-new-{os.path.basename(g['file'])}.json")
            fo = os.path.join(outdir, f"gate-old-{os.path.basename(g['file'])}.json")
            if not (os.path.exists(fn) and os.path.exists(fo)):
                return "REGRESSION"
            a, b = json.load(open(fo)).get("checks", {}), json.load(open(fn)).get("checks", {})
            for k, cb in b.items():
                ca = a.get(k, {})
                if cb.get("status") != "PASS" and (ca.get("status") != cb.get("status") or ca.get("failures") != cb.get("failures")):
                    new = [f for f in cb.get("failures", []) if f not in (ca.get("failures") or [])]
                    # fontTools 4.48.0 (#3430) and 4.58.1 (#3847) changed how feaLib builds aalt;
                    # a build whose only new differences are runs with aalt on gets its own verdict
                    if not (k == "shaping" and new and all(f.startswith("GSUB aalt on:") for f in new)):
                        only_aalt = False
        if only_aalt and any(json.load(open(os.path.join(outdir, f"gate-new-{os.path.basename(g['file'])}.json")))
                             .get("checks", {}).get("shaping", {}).get("status") != "PASS" for g in gn):
            changed = [g for g in gn if g["verdict"] != "PASS"]
            olds = {g["file"]: g["verdict"] for g in go}
            if all(olds.get(g["file"]) == "PASS" for g in changed) and all(g.get("failed") == ["shaping"] for g in changed):
                return "CLEAN-EXCEPT-AALT"
        if not only_aalt:
            return "REGRESSION"
        return "UNCHANGED"
    return "REGRESSION"


def reverdict(a):
    for d in a.results:
        p = os.path.join(d, "result.json")
        rep = json.load(open(p))
        old, rep["verdict"] = rep.get("verdict"), verdict(rep, d)
        with open(p, "w") as fh:
            json.dump(rep, fh, indent=1)
        print(os.path.basename(d.rstrip("/")), old, "->", rep["verdict"])


# ---------------------------------------------------------------- run

def sanitize(outdir):
    """Workstation paths out of the evidence (it is published): scratch, venvs, interpreters,
    the repo archive and google/fonts become placeholders."""
    home = os.path.expanduser("~")
    subs = [(os.path.realpath(SCRATCH), "<scratch>"), (SCRATCH, "<scratch>"), (VENVS, "<venvs>"),
            (os.path.join(home, ".local/share/uv/python"), "<uv-python>"), (os.path.join(home, ".cache/uv"), "<uv-cache>"),
            (ARCHIVE, "<repo-archive>"), (os.path.join(home, "compartilhado/google/fonts"), "<google-fonts>"),
            (REPO, "<gf-source-modernization>"), (os.path.join(home, "compartilhado/tmp"), "<tmp>"),
            (os.path.join(home, "compartilhado"), "<share>"), (home, "<home>")]
    for root, _, files in os.walk(outdir):
        for f in files:
            p = os.path.join(root, f)
            if f.startswith("gate-") and f.endswith(".json"):
                # the word lists' local content digest is not a public id; their fontheight
                # commit (also in the JSON) pins them
                d = json.load(open(p))
                wl = d.get("environment", {}).get("wordlists")
                if isinstance(wl, dict) and wl.pop("digest", None) is not None:
                    with open(p, "w") as fh:
                        json.dump(d, fh, indent=1, ensure_ascii=False)
            if f.endswith((".ttf", ".otf", ".woff", ".woff2", ".png")):
                continue
            try:
                t = open(p).read()
            except UnicodeDecodeError:
                continue
            u = t
            for x, y in subs:
                u = u.replace(x, y)
            if u != t:
                with open(p, "w") as fh:
                    fh.write(u)


def run(a):
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    inf = info(db, a.fork)
    fx = fixes(db)
    rel = releases(db)
    name = inf["fork"].rstrip("/").split("/")[-1]
    global FREEZE
    FREEZE = a.freeze_core
    for h in a.hold or []:
        n, v = h.split("==")
        HOLD[canonicalize_name(n)] = Version(v)
    outdir = os.path.join(a.out, name + ("-frozen-core" if FREEZE else "")
                          + "".join(f"-hold-{n}-{v}" for n, v in sorted(HOLD.items())))
    os.makedirs(outdir, exist_ok=True)
    log = os.path.join(outdir, "commands.log")
    open(log, "w").close()
    scratch = os.path.join(SCRATCH, name)
    src = os.path.join(scratch, "src")
    os.makedirs(scratch, exist_ok=True)
    checkout(inf, src)
    rep = dict(fork=inf["fork"], commit=inf["commit"], families=inf["families"], python_new=a.python, freeze_core=FREEZE,
               hold={n: str(v) for n, v in HOLD.items()},
               started=time.strftime("%Y-%m-%d %H:%M:%S"), files={})
    # plan every vulnerable requirements file; the build uses requirements.txt (the Makefile's)
    new_texts = {}
    for f in inf["dep_files"]:
        if not f.endswith(".txt"):
            continue
        text = open(os.path.join(src, f)).read()
        vuln = [(n, v) for n, v in pins_of(text) if (n, v) in fx]
        if not vuln:
            continue
        extra, rounds = {}, 0
        while True:  # re-check the whole new set; raise floors past advisories the first round did not know
            rounds += 1
            new, changes, relaxed = plan_file(text, fx, rel, a.python, os.path.join(outdir, "plan-" + f.replace("/", "_")),
                                              log, extra)
            if new is None:
                break
            left = osv_check(pins_of(new))
            more = {}
            for pv in left:
                n, v = pv.split("==")
                if n in relaxed:
                    continue
                fix = lowest_clean(n, v)
                if fix and (n not in extra or fix > extra[n]):
                    more[n] = fix
            # every pin must install on the new Python: a pin without a wheel for it (old Cython
            # sources do not compile on 3.11: pyclipper 1.3.0.post2, "longintrepr.h", Kite-One
            # 2026-12-03) moves to the lowest release that has one; a package that never had
            # wheels (pycairo) stays, and the build leaves it out if it cannot compile here
            for n, v in pins_of(new):
                if not wheel_ok(n, v, a.python):
                    w = lowest_with_wheel(n, v, a.python)
                    if w and (n not in extra or w > extra[n]) and n not in more:
                        more[n] = w
            if not more or rounds >= 6:
                break
            extra.update(more)
        entry = dict(vulnerable_pins=len(vuln), relaxed=relaxed, rounds=rounds,
                     extra_floors={k: str(v) for k, v in extra.items()})
        if new is None:
            entry.update(status="UNRESOLVABLE", error=changes)
        else:
            entry.update(status="PLANNED", changes=changes, advisories_left=left)
            new_texts[f] = new
            with open(os.path.join(outdir, f.replace("/", "_") + ".new"), "w") as fh:
                fh.write(new)
            with open(os.path.join(outdir, f.replace("/", "_") + ".diff"), "w") as fh:
                fh.write(sh(["git", "diff", "--no-index", "--", os.path.join(src, f),
                             os.path.join(outdir, f.replace("/", "_") + ".new")]).stdout)
        rep["files"][f] = entry
    # the Python the fork's CI builds with (actions/setup-python); the old build tries it first
    ci = []
    wfdir = os.path.join(src, ".github", "workflows")
    for w in sorted(os.listdir(wfdir)) if os.path.isdir(wfdir) else []:
        ci += re.findall(r"python-version:\s*['\"]?([0-9][0-9.]*)", open(os.path.join(wfdir, w), errors="replace").read())
    rep["ci_python"] = sorted(set(ci))
    old_pythons = ([ci[0]] if ci else []) + [p for p in a.old_pythons.split(",") if not ci or p != ci[0]]
    reqname = "requirements.txt"
    if reqname in new_texts and not a.plan_only:
        old_text = open(os.path.join(src, reqname)).read()
        files = [fd for fam in inf["families"] for fd in shipped_files(a.gf, a.gf_ref, fam)]
        py_old, old_dir = build(src, old_text, reqname, old_pythons, "old", outdir, log)
        py_new, new_dir = build(src, new_texts[reqname], reqname, [a.python], "new", outdir, log)
        rep["build"] = dict(old=dict(python=py_old, error=None if py_old else old_dir, not_installed=EXCLUDED.get("old", [])),
                            new=dict(python=py_new, error=None if py_new else new_dir, not_installed=EXCLUDED.get("new", [])))
        if py_new:
            rep["gate_new"] = [g for fam in inf["families"] for g in gate(a.gf, a.gf_ref, fam, new_dir, "new", outdir, log)]
        if py_old:
            rep["gate_old"] = [g for fam in inf["families"] for g in gate(a.gf, a.gf_ref, fam, old_dir, "old", outdir, log)]
        if py_old and py_new:
            rep["old_vs_new"] = compare_builds(old_dir, new_dir, files)
        rep["verdict"] = verdict(rep, outdir)
    rep["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(outdir, "result.json"), "w") as fh:
        json.dump(rep, fh, indent=1)
    sanitize(outdir)
    if a.clean:
        assert os.path.realpath(scratch).startswith(os.path.realpath(SCRATCH) + os.sep)
        shutil.rmtree(scratch)
    print(name, rep.get("verdict", "PLANNED"), json.dumps({f: e.get("status") for f, e in rep["files"].items()}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("fork")
    p.add_argument("--db", required=True)
    p.add_argument("--gf", required=True)
    p.add_argument("--gf-ref", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--python", default="3.11.15", help="exact version: uv reads 3.11 as 3.11.0")
    p.add_argument("--old-pythons", default="3.11.15,3.10,3.9,3.8", help="tried after the CI's python-version")
    p.add_argument("--plan-only", action="store_true")
    p.add_argument("--clean", action="store_true")
    p.add_argument("--hold", action="append", metavar="NAME==VERSION",
                   help="pin a package to measure a trade-off (e.g. fonttools==4.43.0: the high-rated XXE fixed, "
                        "the moderate varLib advisory left); evidence goes to <fork>[-frozen-core]-hold-<name>-<version>")
    p.add_argument("--freeze-core", action="store_true",
                   help="keep the font toolchain (CORE) at its pins unless an advisory, a missing wheel or a rule moves it; "
                        "evidence goes to <fork>-frozen-core")
    p = sub.add_parser("reverdict", help="recompute verdicts of existing results from their gate JSON")
    p.add_argument("results", nargs="+")
    a = ap.parse_args()
    {"run": run, "reverdict": reverdict}[a.cmd](a)


if __name__ == "__main__":
    main()
