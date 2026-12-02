Title: [crater] Reuse a moved repo's checkout and results

Body:
When a source repo moves (its URL changes but the revision does not, as when it is forked into another organization), crater currently treats its targets as new: the checkout dir `{org}/{name}_{sha}` and the results cache under `crater_cached_results/{org}/{name}_{sha}` are named after the old repo, so it fetches the tarball again, rebuilds every target with fontc and fontmake, and the report lists the targets as lost and added.

This came up with a googlefonts/fontc_crater targets update that moves 620 entries to googlefonts forks of their upstream repos, at the same revisions (google/fonts #11566 to #11573).

With this change, before fetching anything:

* `moves::find` compares the previous run's sources.json with the current sources: a checkout the current sources need and the cache does not have is a move of a previous checkout at the same revision that no current source uses, when there is exactly one such checkout (a fork can also be renamed, so the repo name is not required to match).
* `moves::apply` renames that checkout, and `ResultsCache::move_repo` renames its cached results and updates the checkout paths in their keys (ttx_diff's arguments name the source and config by absolute path), so the results are reused as unchanged.
* In the report, `match_moves` (next to `match_revisions`) matches a lost target with a new one that differs only in its repo, and lists them as "Moved N targets to another repo".

Tests: unit tests for each part. End to end, two entries (Rosario, Diplomata) run at their upstream URLs and then at their googlefonts forks: the second run fetched nothing and reused 8/8 results without running ttx_diff, and the report showed the 8 targets as moved. Logs: https://github.com/felipesanches/gf-source-modernization/tree/main/logs/crater-repo-moves-2026-12-02

Assisted by an AI agent (Claude Opus 5.5)
