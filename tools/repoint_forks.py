#!/usr/bin/env python3
"""Point google/fonts METADATA.pb at the googlefonts forks of designer/foundry repositories.

Question answered: for every google/fonts family whose source block names a repository that now
has a fork in github.com/googlefonts, what is the one-family commit that moves repository_url to
the fork, keeping the commit, and records the upstream repository and commit (commit message and
upstream_info.md) so it is not forgotten where the project is developed?

Inputs:
  --forks <tsv>   gfonts-ai-usage-report tools/verify_forks.py output: source, fork, status (only
                  "ok" rows: the fork exists and holds every commit google/fonts pins)
  --canon <tsv>   source, fork owner/name as GitHub spells it, its parent owner/name, its default
                  branch (read from each fork's github.com page, forks/fetch_canon.sh)
  google/fonts    the clone (--gf) and the base ref (--base)
  repo archive    the bare mirror of each source, to test that the pinned commit is an ancestor
                  of the fork's default-branch tip (GitHub copied only the default branch)

A family is left out, and listed in the plan with the reason, when: the fork's parent is not the
source; METADATA.pb names a branch that is not the fork's default branch; or the pinned commit is
not reachable from the fork's default branch.

Each commit changes only <dir>/METADATA.pb (the repository_url line) and <dir>/upstream_info.md
(a new top section; the earlier text follows under "## Previous investigation", headings one
level down). Families are cut into branches of --size, alphabetically by directory, named
<prefix>-<n> in the google/fonts clone, written with git plumbing (no checkout, no worktree).

  python3 tools/repoint_forks.py --gf ~/compartilhado/google/fonts --base upstream/main \
      --forks <forks-verified.tsv> --canon forks/canon-2026-12-02.tsv \
      --prefix source-metadata-forks-2026-12-02 --size 100 --date 2026-12-02 [--dry-run]
"""
import argparse
import collections
import concurrent.futures
import csv
import json
import os
import re
import subprocess

ARCHIVE = os.path.expanduser("~/compartilhado/upstream_repos/repo_archive")
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "Claude Opus 5.5"
ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")


def git(*a, cwd=None, check=True, env=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=check,
                          env=env or ENV).stdout


def norm(u):
    u = re.sub(r"\.git$", "", u.strip().rstrip("/"))
    return u.replace("://www.github.com/", "://github.com/").replace("http://", "https://")


def metadata_files(gf, ref):
    files = git("ls-tree", "-r", "--name-only", ref, "--", "ofl", "apache", "ufl", cwd=gf).split()
    metas = [f for f in files if f.endswith("/METADATA.pb") and f.count("/") == 2]
    blob = subprocess.run(["git", "cat-file", "--batch"], cwd=gf, capture_output=True, check=True,
                          input="".join(f"{ref}:{m}\n" for m in metas).encode()).stdout
    out, i = {}, 0
    for m in metas:
        e = blob.index(b"\n", i)
        size = int(blob[i:e].split()[2])
        out[os.path.dirname(m)] = blob[e + 1:e + 1 + size].decode()
        i = e + 1 + size + 1
    return out


def field(meta, key):
    m = re.search(r'^\s*%s:\s*"([^"]*)"' % key, meta, re.M)
    return m.group(1) if m else None


def branches(url):
    """(default branch, {branch: tip}) as GitHub publishes url."""
    out = git("ls-remote", "--symref", url, "HEAD", "refs/heads/*", check=False)
    br = re.search(r"^ref: refs/heads/(\S+)\tHEAD$", out, re.M)
    heads = dict((m.group(2), m.group(1)) for m in re.finditer(r"^([0-9a-f]{40})\trefs/heads/(\S+)$", out, re.M))
    return (br.group(1) if br else None, heads)


def reachable(src, commit, tip):
    owner, name = src.split("/")[3:5]
    mirror = os.path.join(ARCHIVE, owner, name + ".git")
    return subprocess.run(["git", "-C", mirror, "merge-base", "--is-ancestor", commit, tip],
                          capture_output=True).returncode == 0


def info_text(name, fork, src, recorded, commit, branch, old_branch, config, old, date):
    short = commit[:12]
    renamed = "" if not old_branch else (
        f" `branch` was changed from `{old_branch}`, which no longer exists upstream, to `{branch}`,"
        f" which holds the commit.")
    moved = "" if recorded.lower() == src.lower() else (
        f" (recorded as {recorded}, which GitHub redirects to {src})")
    new = f"""# {name}

**Model**: {MODEL}
**Date**: {date}

**Repo**: {fork}
**Commit**: {commit}
**Upstream repo**: {src}
**Upstream commit**: {commit}

## Initial state

The source block of METADATA.pb named the upstream repository, {src}{moved}, at `{short}`.

## Actions taken

{src} was forked into {fork}, the googlefonts repository for this family. The fork holds `{short}` on its `{branch}` branch. `repository_url` in METADATA.pb was changed to the fork; the commit{', config' if config else ''} and file mapping were left unchanged.{renamed}

## Final state

The source is {fork} at `{short}`, the same commit as before. The project is developed upstream at {src}; that repository and commit are recorded here and in the commit message so that later upstream changes can be found and brought into the fork.

## Previous investigation

"""
    if old:
        old = re.sub(r"^(#+ )", r"#\1", old, flags=re.M)
    return new + (old or "No earlier upstream_info.md.\n")


def main():
    ap = argparse.ArgumentParser()
    for k in ("gf", "base", "forks", "canon", "prefix", "date"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--size", type=int, default=100)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--hold", action="append", default=[], metavar="DIR=REASON",
                    help="leave a family out, e.g. ofl/lineseedjp='pin predates the shipped fonts'")
    a = ap.parse_args()
    base = git("rev-parse", a.base, cwd=a.gf).strip()

    ok = {norm(r["source"]).lower(): r for r in csv.DictReader(open(a.forks), delimiter="\t")
          if r["status"] == "ok"}
    canon = {}
    for line in open(a.canon):
        src, nwo, parent, default, redirect = line.rstrip("\n").split("\t")
        canon[norm(src).lower()] = (nwo, parent, default, norm(redirect) if redirect else "")
    metas = metadata_files(a.gf, base)

    families = []
    for d, meta in sorted(metas.items(), key=lambda x: x[0].split("/")[1]):
        url = field(meta, "repository_url")
        if url and norm(url).lower() in ok:
            families.append((d, meta, norm(url)))
    srcs = sorted({u.lower(): u for _, _, u in families}.values(), key=str.lower)
    with concurrent.futures.ThreadPoolExecutor(12) as ex:
        heads = dict(zip(srcs, ex.map(lambda s: branches("https://github.com/" + canon[s.lower()][0]), srcs)))
        up = dict(zip(srcs, ex.map(lambda s: branches("https://github.com/" + canon[s.lower()][1]), srcs)))

    held = dict(h.split("=", 1) for h in a.hold)
    plan, skipped, pushes = [], [], {}
    for d, meta, src in families:
        nwo, parent, _, redirect = canon[src.lower()]
        upstream = "https://github.com/" + parent
        fork = "https://github.com/" + nwo
        default, fheads = heads[src]
        commit, branch = field(meta, "commit"), field(meta, "branch")
        new_branch = None
        why = held.get(d)
        if why:
            pass
        elif parent.lower() != "/".join(src.split("/")[3:5]).lower() and redirect.lower() != upstream.lower():
            why = f"fork parent {parent} is not {src}, which does not redirect to it"
        elif not commit:
            why = "no commit in the source block"
        elif not default:
            why = f"cannot read {fork}'s branches"
        elif branch and branch in fheads:
            if not reachable(src, commit, fheads[branch]):
                why = f"commit {commit[:12]} is not on the fork's {branch} branch"
        elif branch and branch in up[src][1]:
            # the upstream branch still exists; GitHub copied only the default branch
            if reachable(src, commit, up[src][1][branch]):
                pushes.setdefault((src, fork, branch), up[src][1][branch])
                why = f"push upstream branch {branch!r} to the fork first"
            else:
                why = f"commit {commit[:12]} is not on upstream branch {branch!r}"
        elif branch:
            # the branch is gone upstream (renamed, e.g. master -> main): the default must hold it
            if reachable(src, commit, fheads[default]):
                new_branch = default
            else:
                why = f"branch {branch!r} is gone and {commit[:12]} is not on {default}"
        elif not any(reachable(src, commit, t) for t in fheads.values()):
            why = f"commit {commit[:12]} is on no branch of the fork"
        held_branch = new_branch or branch or next(b for b, t in sorted(
            fheads.items(), key=lambda x: x[0] != default) if reachable(src, commit, t)) if not why else None
        if why:
            skipped.append((d, src, why))
        else:
            plan.append(dict(dir=d, name=field(meta, "name"), src=upstream, recorded=src, fork=fork, commit=commit,
                             branch=held_branch, old_branch=branch if new_branch else None, config=field(meta, "config_yaml"), url=field(meta, "repository_url")))

    batches = [plan[i:i + a.size] for i in range(0, len(plan), a.size)]
    report = {"base": base, "families": len(families), "planned": len(plan), "skipped": skipped,
              "branch_changes": [(f["dir"], f["old_branch"], f["branch"]) for f in plan if f["old_branch"]],
              "pushes": [dict(source=s_, fork=f_, branch=b_, tip=t_) for (s_, f_, b_), t_ in sorted(pushes.items())],
              "batches": [{"branch": f"{a.prefix}-{n + 1}", "first": b[0]["dir"], "last": b[-1]["dir"],
                           "families": len(b)} for n, b in enumerate(batches)]}
    print(json.dumps({k: v for k, v in report.items() if k != "skipped"}, indent=1))
    for s in skipped:
        print("SKIP", *s, sep="\t")
    for c in report["branch_changes"]:
        print("BRANCH", *c, sep="\t")
    for (s_, f_, b_), t_ in sorted(pushes.items()):
        owner, name = s_.split("/")[3:5]
        print("PUSH", f"git -C {os.path.join(ARCHIVE, owner, name + '.git')} push {f_}.git {t_}:refs/heads/{b_}", sep="\t")
    if a.dry_run:
        return

    scratch = os.environ.get("TMPDIR", os.path.expanduser("~/compartilhado/tmp"))
    for n, batch in enumerate(batches):
        br = f"{a.prefix}-{n + 1}"
        assert not git("branch", "--list", br, cwd=a.gf).strip(), f"branch {br} exists"
        # commits are written with plumbing on a temporary index: no checkout of google/fonts
        env = dict(ENV, GIT_INDEX_FILE=os.path.join(scratch, f"repoint-forks-{br}.index"))
        git("read-tree", base, cwd=a.gf, env=env)
        parent = base
        for f in batch:
            mp, ip = f["dir"] + "/METADATA.pb", f["dir"] + "/upstream_info.md"
            text = git("show", f"{parent}:{mp}", cwd=a.gf)
            old_line = f'repository_url: "{f["url"]}"'
            assert text.count(old_line) == 1, (f["dir"], old_line)
            text = text.replace(old_line, f'repository_url: "{f["fork"]}"')
            if f["old_branch"]:
                ob = f'branch: "{f["old_branch"]}"'
                assert text.count(ob) == 1, (f["dir"], ob)
                text = text.replace(ob, f'branch: "{f["branch"]}"')
            old = git("show", f"{parent}:{ip}", cwd=a.gf, check=False) or None
            info = info_text(f["name"], f["fork"], f["src"], f["recorded"], f["commit"], f["branch"],
                             f["old_branch"], f["config"], old, a.date)
            for path, body in ((mp, text), (ip, info)):
                blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=body, text=True,
                                      cwd=a.gf, capture_output=True, check=True).stdout.strip()
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", cwd=a.gf, env=env)
            tree = git("write-tree", cwd=a.gf, env=env).strip()
            repo_name = f["fork"].rsplit("/", 1)[1]
            msg = (f"{f['name']}: point at the googlefonts/{repo_name} fork\n\n"
                   f"Repo: {f['fork']}\n"
                   f"Commit: {f['commit']}\n"
                   f"Upstream: {f['src']}\n"
                   + (f"Upstream recorded as: {f['recorded']} (redirects to the above)\n"
                      if f['recorded'].lower() != f['src'].lower() else "") +
                   f"Upstream commit: {f['commit']}\n"
                   f"Config: {f['config'] or 'none in the source block'}\n"
                   + (f"Status: repository_url moved to the googlefonts fork; branch {f['old_branch']} (gone upstream) -> {f['branch']}; commit, config and files unchanged\n"
                      if f["old_branch"] else
                      "Status: repository_url moved to the googlefonts fork; commit, config and files unchanged\n") +
                   f"Confidence: high -- the fork's {f['branch']} branch holds {f['commit'][:12]}\n\n"
                   f"Assisted by an AI agent ({MODEL})\n")
            parent = subprocess.run(["git", "commit-tree", tree, "-p", parent, "-F", "-"], input=msg,
                                    text=True, cwd=a.gf, capture_output=True, check=True, env=ENV).stdout.strip()
        git("branch", br, parent, cwd=a.gf)
        os.remove(env["GIT_INDEX_FILE"])
        print(br, parent[:12], len(batch))
    os.makedirs(os.path.join(HERE, "..", "forks"), exist_ok=True)
    with open(os.path.join(HERE, "..", "forks", f"{a.prefix}.json"), "w") as fh:
        json.dump(report, fh, indent=1)


if __name__ == "__main__":
    main()
