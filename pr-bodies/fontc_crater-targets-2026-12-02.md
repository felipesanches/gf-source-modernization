Title: crater targets: 620 entries move to the googlefonts forks of their repositories (google/fonts #11566 to #11573)

Body:
google/fonts #11566 to #11573 pointed 754 families at forks of their upstream repositories under https://github.com/googlefonts, at the same commits. This updates targets.json to match, one commit per google/fonts PR:

* Each moved entry changes only its `repo_url`; `rev` and `config` are unchanged, and each fork holds that rev.
* The target ids of the same repositories in results/skipped.json, accepted.json and annotations.json are renamed in the same commit (59, 244 and 653 ids), so the skips, accepted failures and annotations keep applying.
* The first commit has what else changed in google/fonts since 06bfe0d: Golos Text re-pinned (google/fonts #11233), Commissioner moved to kosbarts/Commissioner at a new rev (#11232), and Cal Sans moved to calcom/sans without a config_yaml, so google-fonts-sources no longer finds it.

The moved entries build exactly what they built before (same rev and config; each fork holds the rev). Target ids start with the repository's owner/name, though, so the first run after this merge will not reuse the previous results for these entries: it downloads the forks' tarballs once and rebuilds their targets once, and that run's comparison with the previous one lists them as removed and added. A googlefonts/fontc PR ([crater] Reuse a moved repo's checkout and results) avoids this if it is merged first.

After the last commit, targets.json equals google-fonts-sources 0.11.2 run against google/fonts 38f49ace7 as a set (1647 entries); main's order is kept so the diff stays small. index.html and results/sources.json are left to the next run.

Local crater (fontc 821ef67d, the rev of the 2026-11-24 run) on Commissioner and 10 moved entries chosen at random, 40 targets: 38 give the same result as the 2026-11-24 run gave under the old URL (identical, the same diff scores, or the same failure); Commissioner's 2 targets build its new rev. Inputs and results: https://github.com/felipesanches/gf-source-modernization/tree/main/logs/crater-targets-2026-12-02

Assisted by an AI agent (Claude Opus 5.5)
