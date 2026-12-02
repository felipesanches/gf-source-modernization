# crater-targets-2026-12-02

The fontc_crater targets PR after google/fonts #11566 to #11573, which pointed 754 families at googlefonts forks of their upstream repositories at the same commits. Branch crater-targets-2026-12-02 on fontc_crater main 454e916: one commit for what else changed in google/fonts since 06bfe0d (06bfe0d..3be84ecb1), then one commit per google/fonts PR.

- `generated.json`: google-fonts-sources 0.11.2 (d7db2d8) against google/fonts 38f49ace7 (the merge of #11573).
- `merge.txt`: `tools/crater_targets.py <main's targets.json> generated.json`: 1648 -> 1647 entries (summary only; the branch keeps main's order).
- `fork-moves.txt`: `tools/crater_fork_moves.py` writing the nine commits: each moved entry changes only its repo_url line, in place; the same repositories' target ids are renamed in results/skipped.json, accepted.json and annotations.json; the last commit's targets.json equals generated.json as a set (1647 entries). Commit 0: Golos Text re-pinned (google/fonts #11233), Commissioner moved from m4rc1e to kosbarts at a new rev (#11232), Cal Sans moved to calcom/sans without a config_yaml (no longer generated).
- `sample.json`, `crater_local.txt`, `crater-local-results.json`: `sh tools/crater_local.sh` (fontc 821ef67d, the rev of crater's 2026-11-24 run; rustc 1.97.1; Python pins in `python-pins.txt`) on Commissioner and 10 moved entries drawn with `random.seed(20261202)` from the 561 moved entries skipped.json does not skip: 40 targets.
- `compare-with-nightly.txt`: each of the 40 against fontc_crater results/2026-11-24-180009.json under the old owner/repo: 38 the same result (identical, the same diff scores, or the same failure), 2 Commissioner (new rev: GDEF 0.9835 vs 0.9831).

Not changed: index.html and results/sources.json (written by crater's automated runs), results/20*.json (past runs).

Publishability: `tools/check_publishable.py <fontc_crater worktree>:origin/main..crater-targets-2026-12-02` (`check_publishable.txt`) flags 151 commit ids, all in renamed target ids of results/*.json: it looks them up under the new googlefonts names, which have no repo-archive mirror, and GitHub's API was rate-limited. `ids-on-upstream-branches.txt`: 150 of them are on a published branch or tag of the upstream repository's mirror; the 151st, 58e7cb1b36 (Golos Text's new rev, commit 0's message), is served by https://github.com/googlefonts/golos-text/commit/58e7cb1b36 (HTTP 200, 2026-12-02).
