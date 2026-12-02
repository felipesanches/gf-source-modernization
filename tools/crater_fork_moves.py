#!/usr/bin/env python3
"""Question answered: what fontc_crater commits follow google/fonts PRs that moved families'
repository_url to googlefonts forks, one commit per PR, with the smallest possible diff?

Each moved targets.json entry keeps its rev and config; only its repo_url line changes, in
place. Target ids in results/skipped.json, accepted.json and annotations.json start with
"owner/repo/", so each moved repository's prefix is renamed in the same commit. A commit
"0" first applies what else changed in google/fonts between the old fonts_repo_sha and the
PRs' base (entries google-fonts-sources re-pins, adds or drops). After the last commit the
set of (repo_url, rev, config) equals the generator's output (checked; exit 1 otherwise).

Inputs: the fontc_crater worktree (at main), the generator's output at the last merge
(generated.json), the google/fonts clone, the base and each PR's merge commit, and the PR
numbers. A repository belongs to the first PR that moves one of its families.

  python3 tools/crater_fork_moves.py <fontc_crater worktree> <generated.json> <google/fonts> \
      <base> <merge1>:<pr1> <merge2>:<pr2> ...
"""
import collections
import json
import re
import subprocess
import sys


def git(cwd, *a, inp=None):
    return subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, check=True,
                          input=inp).stdout


def norm(url):
    """The same repository however METADATA.pb spells it (www., .git, trailing slash, case)."""
    u = re.sub(r"\.git$", "", url.strip().rstrip("/")).replace("://www.github.com/", "://github.com/")
    return u.replace("http://", "https://").lower()


def nwo(url):
    return "/".join(url.split("/")[3:5])


def main():
    wt, gen_path, gf, base = sys.argv[1:5]
    prs = [a.split(":") for a in sys.argv[5:]]
    gen = json.load(open(gen_path))
    tj = json.load(open(f"{wt}/targets.json"))
    key = lambda e: (e["repo_url"], e["rev"], e["config"])
    want = {key(e) for e in gen["sources"]}

    # family dir -> PR index, and old -> new repository URL, from each PR's METADATA.pb changes
    moves = {}  # old url -> (new url, pr index)
    prev = base
    for i, (merge, _) in enumerate(prs):
        for path in git(gf, "diff", "--name-only", prev, merge, "--", "*/METADATA.pb").split():
            def url(rev):
                m = re.search(r'repository_url:\s*"([^"]+)"', git(gf, "show", f"{rev}:{path}"))
                return m.group(1) if m else None
            old, new = url(prev), url(merge)
            if old and new and old != new:
                moves.setdefault(norm(old), (new, i, old))
        prev = merge

    def write(fonts_sha, sources):
        tj["fonts_repo_sha"] = fonts_sha
        tj["sources"] = sources
        with open(f"{wt}/targets.json", "w") as fh:
            fh.write(json.dumps(tj, indent=2, ensure_ascii=False) + "\n")

    def commit(msg):
        git(wt, "add", "targets.json", "results/skipped.json", "results/accepted.json", "results/annotations.json")
        git(wt, "commit", "-q", "-F", "-", inp=msg + "\n\nAssisted by an AI agent (Claude Opus 5.5)\n")

    # commit 0: what changed in google/fonts before the PRs, as the generator sees it, with the
    # PRs' moves undone (a moved entry is compared by its old URL)
    # the URL as targets.json spelled it before the PRs, for every repository a PR moved
    spelled = {norm(e["repo_url"]): e["repo_url"] for e in tj["sources"]}
    back = {new: spelled.get(key_, old) for key_, (new, _, old) in moves.items()}
    undo = lambda e: dict(e, repo_url=back.get(e["repo_url"], e["repo_url"]))
    want0 = {key(undo(e)) for e in gen["sources"]}
    src = tj["sources"]
    dropped = [e for e in src if key(e) not in want0]
    have = {key(e) for e in src}
    added = [undo(e) for e in gen["sources"] if key(undo(e)) not in have]
    by_slot = {(e["repo_url"], e["config"]): e for e in added}
    src0, notes = [], []
    for e in src:
        if key(e) in want0:
            src0.append(e)
        elif (e["repo_url"], e["config"]) in by_slot:          # re-pinned in place
            n = by_slot.pop((e["repo_url"], e["config"]))
            src0.append(n)
            notes.append(f"{nwo(e['repo_url'])}: rev {e['rev'][:10]} -> {n['rev'][:10]}")
        else:
            notes.append(f"{nwo(e['repo_url'])} {e['config']}: no longer generated")
    for n in by_slot.values():                                  # new entries go at the end
        src0.append(n)
        notes.append(f"{nwo(n['repo_url'])} {n['config']}: new")
    if notes:
        write(git(gf, "rev-parse", base).strip(), src0)
        commit(f"crater targets: google/fonts at {base[:9]}\n\n" + "\n".join(notes))
        print("commit 0:", *notes, sep="\n  ")
    src = src0

    for i, (merge, pr) in enumerate(prs):
        repos = {}
        out = []
        for e in src:
            m = moves.get(norm(e["repo_url"]))
            if m and m[1] == i:
                repos[nwo(e["repo_url"])] = nwo(m[0])
                e = dict(e, repo_url=m[0])
            out.append(e)
        src = out
        renamed = collections.Counter()
        for f in ("results/skipped.json", "results/accepted.json", "results/annotations.json"):
            s = open(f"{wt}/{f}").read()
            for a, b in repos.items():
                renamed[f] += s.count(f'"{a}/')
                s = s.replace(f'"{a}/', f'"{b}/')
            json.loads(s)
            open(f"{wt}/{f}", "w").write(s)
        write(git(gf, "rev-parse", merge).strip(), src)
        moved = sum(1 for e in src if nwo(e["repo_url"]) in repos.values())
        msg = (f"crater targets: {len(repos)} repositories move to their googlefonts forks "
               f"(google/fonts #{pr})\n\n"
               f"google/fonts #{pr} points these families at googlefonts forks of their upstream "
               f"repositories, at the same commits. {moved} entries change repo_url only; rev and "
               f"config are unchanged. Target ids in skipped.json, accepted.json and annotations.json "
               f"move with them ({', '.join(f'{k.split('/')[1]} {v}' for k, v in renamed.items() if v) or 'none'}).")
        commit(msg)
        print(f"PR #{pr}: {len(repos)} repositories, {moved} entries, {dict(renamed)}")

    final = {key(e) for e in src}
    if final != want or src and json.load(open(f"{wt}/targets.json"))["fonts_repo_sha"] != gen["fonts_repo_sha"]:
        print("MISMATCH with the generator:", len(final - want), "extra,", len(want - final), "missing")
        for k in sorted(final ^ want):
            print("  ", "+" if k in final else "-", *k)
        sys.exit(1)
    print("final targets.json equals the generator's output as a set:", len(final), "entries")


if __name__ == "__main__":
    main()
