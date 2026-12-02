#!/usr/bin/env python3
"""Question answered: is a google/fonts branch from tools/repoint_forks.py right to submit?

For every commit between the base and each branch:
  1. it touches exactly <lic>/<family>/METADATA.pb and upstream_info.md, one family;
  2. METADATA.pb parses (gftools' fonts_public_pb2); against the parent, the only changed lines
     are repository_url (now https://github.com/googlefonts/<name>) and, at most, branch; commit,
     config_yaml and files {} are unchanged;
  3. the fork, as GitHub publishes it (git ls-remote), has the source block's branch, and the
     recorded commit is an ancestor of that branch's tip (tested in the source's repo-archive
     mirror; a tip unknown to the mirror is a failure);
  4. the commit message has Repo:, Commit:, Upstream: and Upstream commit: lines; Repo: is the
     new repository_url, both commits equal the source block's commit, and Upstream: is the
     fork's parent on GitHub (forks/canon-*.tsv);
  5. upstream_info.md: the new text above "## Previous investigation" is ASCII, names the
     upstream repository and commit, and has no workstation path; below it, the parent's file
     follows unchanged except that each heading is one level deeper;
and across branches: no family appears twice, and each branch applies cleanly on --base.

  /home/fsanches/compartilhado/gftools/venv/bin/python3 tools/verify_repoint_forks.py \
      --gf ~/compartilhado/google/fonts --base upstream/main --canon forks/canon-2026-12-02.tsv \
      source-metadata-forks-2026-12-02-{1..8}
Exit 1 if anything fails.
"""
import argparse
import collections
import os
import re
import subprocess
import sys

from google.protobuf import text_format
from gftools import fonts_public_pb2

ARCHIVE = os.path.expanduser("~/compartilhado/upstream_repos/repo_archive")
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")
LOCAL = re.compile(r"/home/\w+|compartilhado")


def git(gf, *a, check=True):
    return subprocess.run(["git", "-C", gf, *a], capture_output=True, text=True, check=check, env=ENV).stdout


def norm(u):
    u = re.sub(r"\.git$", "", u.strip().rstrip("/"))
    return u.replace("://www.github.com/", "://github.com/").replace("http://", "https://")


_heads = {}


def fork_heads(url):
    if url not in _heads:
        out = git(".", "ls-remote", url, "refs/heads/*", check=False)
        _heads[url] = dict((m.group(2), m.group(1)) for m in
                           re.finditer(r"^([0-9a-f]{40})\trefs/heads/(\S+)$", out, re.M))
    return _heads[url]


def check(gf, sha, canon_by_fork):
    p = []
    files = git(gf, "show", "--format=", "--name-only", sha).split()
    dirs = {os.path.dirname(f) for f in files}
    if len(dirs) != 1 or sorted(os.path.basename(f) for f in files) != ["METADATA.pb", "upstream_info.md"]:
        return "?", ["touches " + ", ".join(files)]
    d = dirs.pop()
    new_text = git(gf, "show", f"{sha}:{d}/METADATA.pb")
    old_text = git(gf, "show", f"{sha}^:{d}/METADATA.pb")
    new, old = fonts_public_pb2.FamilyProto(), fonts_public_pb2.FamilyProto()
    try:
        text_format.Parse(new_text, new)
        text_format.Parse(old_text, old)
    except text_format.ParseError as e:
        return d, [f"METADATA.pb does not parse: {e}"]
    m = re.match(r"https://github\.com/googlefonts/([\w.-]+)$", new.source.repository_url)
    if not m:
        p.append(f"repository_url {new.source.repository_url} is not googlefonts")
    changed = [(a, b) for a, b in zip(old_text.split("\n"), new_text.split("\n")) if a != b]
    if len(old_text.split("\n")) != len(new_text.split("\n")) or not all(
            re.match(r'\s*(repository_url|branch): "', a) and a.split(":")[0] == b.split(":")[0] for a, b in changed):
        p.append("METADATA.pb changes more than repository_url/branch")
    o, n = old.source, new.source
    if (o.commit, o.config_yaml, list(o.files)) != (n.commit, n.config_yaml, list(n.files)):
        p.append("commit, config_yaml or files changed")
    nwo = "/".join(n.repository_url.split("/")[3:5])
    parent = canon_by_fork.get(nwo.lower())
    if not parent:
        p.append(f"{nwo} is not in the canon table")
    heads = fork_heads(n.repository_url)
    if n.branch and n.branch not in heads:
        p.append(f"the fork has no branch {n.branch!r}")
    elif parent:
        mirror = os.path.join(ARCHIVE, *norm(o.repository_url).split("/")[3:5]) + ".git"
        tips = [heads[n.branch]] if n.branch else list(heads.values())
        if not any(subprocess.run(["git", "-C", mirror, "merge-base", "--is-ancestor", n.commit, t],
                                  capture_output=True).returncode == 0 for t in tips):
            p.append(f"{n.commit[:12]} is not on the fork's {n.branch or 'branches'}")
    msg = git(gf, "show", "-s", "--format=%B", sha)
    lines = dict(re.findall(r"^(Repo|Commit|Upstream|Upstream commit): (\S+)", msg, re.M))
    if lines.get("Repo") != n.repository_url or lines.get("Commit") != n.commit \
            or lines.get("Upstream commit") != n.commit:
        p.append("commit message Repo/Commit/Upstream commit lines do not match METADATA.pb")
    if parent and lines.get("Upstream", "").lower() != ("https://github.com/" + parent).lower():
        p.append(f"commit message Upstream: {lines.get('Upstream')} is not the fork's parent {parent}")
    info = git(gf, "show", f"{sha}:{d}/upstream_info.md")
    before = git(gf, "show", f"{sha}^:{d}/upstream_info.md", check=False)
    head, sep, rest = info.partition("## Previous investigation\n\n")
    if not sep:
        p.append("upstream_info.md has no '## Previous investigation'")
    if any(ord(c) > 127 for c in head):
        p.append("upstream_info.md: non-ASCII in the new text")
    if LOCAL.search(head):
        p.append("upstream_info.md: workstation path")
    if parent and ("https://github.com/" + parent).lower() not in head.lower():
        p.append("upstream_info.md does not name the upstream repository")
    if n.commit not in head:
        p.append("upstream_info.md does not name the commit")
    expect = re.sub(r"^(#+ )", r"#\1", before, flags=re.M) if before else "No earlier upstream_info.md.\n"
    if sep and rest != expect:
        p.append("upstream_info.md: the earlier text is not preserved")
    return d, p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gf", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--canon", required=True)
    ap.add_argument("branches", nargs="+")
    a = ap.parse_args()
    canon_by_fork = {}
    for line in open(a.canon):
        src, nwo, parent, default, redirect = line.rstrip("\n").split("\t")
        canon_by_fork[nwo.lower()] = parent
    seen, bad, total = collections.Counter(), 0, 0
    for br in a.branches:
        shas = git(a.gf, "rev-list", "--reverse", f"{a.base}..{br}").split()
        merge = subprocess.run(["git", "-C", a.gf, "merge-tree", "--write-tree", "--name-only",
                                git(a.gf, "rev-parse", a.base).strip(), br], capture_output=True, text=True)
        if merge.returncode:
            print(f"{br}: does not apply cleanly on {a.base}")
            bad += 1
        for sha in shas:
            d, probs = check(a.gf, sha, canon_by_fork)
            seen[d] += 1
            total += 1
            for pr in probs:
                print(f"{br} {sha[:12]} {d}: {pr}")
                bad += 1
        print(f"{br}: {len(shas)} commits checked")
    for d, c in seen.items():
        if c > 1:
            print(f"{d}: in {c} commits")
            bad += 1
    print(f"{total} commits, {len(seen)} families, {bad} problems")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
