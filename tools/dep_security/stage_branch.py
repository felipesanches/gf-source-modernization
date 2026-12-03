#!/usr/bin/env python3
"""Stage the dependency update of a googlefonts fork as a branch Felipe can push.

Question answered: given a dep_bump.py result (verdict CLEAN or SAME-AS-BEFORE), what is the
one commit on the fork's default branch that applies it, and the command that publishes it?

For each fork: a clone in ~/compartilhado/dep-security-repos/<fork> that shares objects with the
repo-archive mirror (no network; origin is the googlefonts fork), branch `dep-security-2026-12`
from the fork's default-branch tip (refused unless the requirements files there equal the ones
dep_bump.py planned from, i.e. the files at the pinned commit), with:
  * the planned requirements files (logs/.../<fork>/<file>.new);
  * each CI workflow's `python-version` below 3.11 raised to "3.11" (the fixed Pillow, soupsieve
    and filelock need it; the verification built on 3.11.15);
one commit whose message lists every version change, what is left and why, and cites the
evidence directory. Prints the push command and the compare URL. Never pushes.

  python3 -I tools/dep_security/stage_branch.py logs/dep-security-2026-12-02/<fork> [...] \
      --db ~/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys

REPOS = os.path.expanduser("~/compartilhado/dep-security-repos")
ARCHIVE = os.path.expanduser("~/compartilhado/upstream_repos/repo_archive")
BRANCH = "dep-security-2026-12"
CANON = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "forks", "canon-2026-12-02.tsv")
EVIDENCE = "https://github.com/felipesanches/gf-source-modernization/tree/main/"
TRAILER = "Assisted by an AI agent (Claude Opus 5.5)"


def git(*a, cwd=None, inp=None):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, input=inp)
    if r.returncode:
        sys.exit(f"git {' '.join(a)}: {r.stderr.strip()}")
    return r.stdout


def message(res, name, evidence_rel):
    lines = ["Update pinned dependencies with known vulnerabilities", ""]
    for f, e in sorted(res["files"].items()):
        if e.get("status") != "PLANNED":
            continue
        ch = e["changes"]
        moved = sum(1 for c in ch if c[3])
        lines.append(f"{f}: {e['vulnerable_pins']} pins had published advisories (OSV). {moved} move to the lowest "
                     f"release without them that resolves with the rest of the file (uv, Python 3.11):")
        lines += [f"  {n} {old} -> {new}" for n, old, new, vuln in ch if vuln]
        dep = [c for c in ch if not c[3]]
        if dep:
            lines.append("Moved with them (required by the updated packages, or by the fontTools update: "
                         "uharfbuzz for its serializer, ufoLib2 to read JSON UFOs; setuptools below 82 for fs):")
            lines += [f"  {n} {old or '(new)'} -> {new}" for n, old, new, _ in dep]
        left = e.get("advisories_left") or {}
        if left:
            why = {"protobuf": "diffenator2 or gftools requires protobuf<4",
                   "setuptools": "fs needs pkg_resources, removed in setuptools 82",
                   "fonttools": "held: later fontTools releases change how these fonts shape (aalt from 4.48, mark "
                                "positioning and mark glyph sets by 4.57; measured), 4.43.0 already fixes the high-rated XXE",
                   "lxml": "fontmake requires fonttools[lxml], whose lxml extra caps lxml below 5 up to fontTools 4.47; "
                           "fontTools reads only this repository's own XML sources"}
            lines.append("Left (no release resolves with the other requirements):")
            for pv, ids in sorted(left.items()):
                n = pv.split("==")[0]
                lines.append(f"  {pv}: {' '.join(sorted(ids))}" + (f" ({why[n]})" if n in why else ""))
        lines.append("")
    if res.get("ci_python"):
        lines.append("CI: python-version 3.11, which the fixed Pillow, soupsieve and filelock releases need.")
        lines.append("")
    gn = res.get("gate_new", [])
    if res.get("verdict") == "CLEAN":
        lines.append(f"Built with the new file, every font METADATA.pb in google/fonts takes from this repository "
                     f"({len(gn)}) passes the functional comparison with the binary Google Fonts ships "
                     "(cmap, shaping, rendering, names, line spacing, advances, GDEF, hinting).")
    elif res.get("verdict") == "SAME-AS-BEFORE":
        lines.append("Built with the new file, the fonts are byte-identical, table by table, to the build with the "
                     "previous file (head timestamps aside).")
    else:
        failed = sorted({k for g in gn for k in g.get("failed", [])})
        lines.append(f"Built with the new file, the fonts compare with the binaries Google Fonts ships exactly as the "
                     f"build with the previous file does: both pass every functional check but {', '.join(failed)}, "
                     f"where both differ from the release in the same glyphs (a difference that predates this "
                     f"update).")
    lines += ["", f"Evidence: {EVIDENCE}{evidence_rel}", "", TRAILER]
    return "\n".join(lines) + "\n"


def stage(resdir, db):
    res = json.load(open(os.path.join(resdir, "result.json")))
    if res.get("verdict") not in ("CLEAN", "SAME-AS-BEFORE", "UNCHANGED"):  # never CLEAN-EXCEPT-AALT or worse
        print(f"{resdir}: verdict {res.get('verdict')}, not staged")
        return
    fork = res["fork"]
    name = fork.rstrip("/").split("/")[-1]
    mirror, tip = db.execute("SELECT r.mirror, a.tip FROM repos r JOIN actions a USING(fork) WHERE r.fork = ?", (fork,)).fetchone()
    mirror = os.path.join(ARCHIVE, mirror)
    dest = os.path.join(REPOS, name)
    if not os.path.isdir(dest):
        git("clone", "-q", "--shared", "--no-checkout", mirror, dest)
        git("remote", "set-url", "origin", fork + ".git", cwd=dest)
    if subprocess.run(["git", "-C", dest, "rev-parse", "--verify", "-q", BRANCH], capture_output=True).returncode == 0:
        print(f"{name}: branch {BRANCH} exists, left as is")
        return
    git("checkout", "-q", "-b", BRANCH, tip, cwd=dest)
    for f, e in res["files"].items():
        if e.get("status") != "PLANNED":
            continue
        at_pin = git("show", f"{res['commit']}:{f}", cwd=dest)
        at_tip = git("show", f"{tip}:{f}", cwd=dest)
        if at_pin != at_tip:
            git("checkout", "-q", "--detach", cwd=dest)
            git("branch", "-D", BRANCH, cwd=dest)
            print(f"{name}: {f} changed between the pinned commit and the fork's tip; replan on the tip")
            return
        with open(os.path.join(dest, f), "w") as fh:
            fh.write(open(os.path.join(resdir, f.replace("/", "_") + ".new")).read())
        git("add", "--", f, cwd=dest)
    wf = os.path.join(dest, ".github", "workflows")
    for w in sorted(os.listdir(wf)) if os.path.isdir(wf) else []:
        p = os.path.join(wf, w)
        t = open(p).read()
        u = re.sub(r"(python-version:\s*['\"]?)(3\.(?:[0-9]|10))(?![0-9])(['\"]?)",
                   lambda m: m.group(1) + "3.11" + m.group(3), t)
        u = re.sub(r"(name: Set up Python )3\.(?:[0-9]|10)\b", r"\g<1>3.11", u)
        if u != t:
            with open(p, "w") as fh:
                fh.write(u)
            git("add", "--", os.path.relpath(p, dest), cwd=dest)
    rel = os.path.relpath(os.path.abspath(resdir), os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    git("commit", "-q", "-F", "-", cwd=dest, inp=message(res, name, rel))
    head = git("rev-parse", "HEAD", cwd=dest).strip()
    nwo = "/".join(fork.split("/")[3:5]).lower()
    default = next((row[3] for row in (l.rstrip("\n").split("\t") for l in open(CANON)) if row[1].lower() == nwo), "main")
    print(f"{name}: staged {head[:10]} on {BRANCH}")
    print(f"  git -C {dest} push {fork}.git {BRANCH}")
    print(f"  {fork}/compare/{default}...{BRANCH}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+")
    ap.add_argument("--db", required=True)
    a = ap.parse_args()
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    os.makedirs(REPOS, exist_ok=True)
    for r in a.results:
        stage(r, db)


if __name__ == "__main__":
    main()
