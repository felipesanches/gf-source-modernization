Title: Source metadata: 100 families point at their googlefonts forks (Readex Pro to TikTok Sans, 7 of 8)

Body:
Metadata only, no binaries change. One commit per family (METADATA.pb `source` block + upstream_info.md).

These families are developed in designer or foundry repositories. Each repository now has a fork under https://github.com/googlefonts, and `repository_url` points at that fork. The `commit` is unchanged: every fork holds it on the branch the source block names. `config_yaml` and the `files` mapping are unchanged.

So that the upstream project is not forgotten, each commit message (`Upstream:`, `Upstream commit:`) and each upstream_info.md record the upstream repository and commit. Where google/fonts recorded an old owner that GitHub now redirects, both are recorded.

`branch` changed because the named branch no longer exists upstream; the commit is on the new one:

* sixtyfour: `master` -> `main`
* sixtyfourconvergence: `master` -> `main`

Checked with https://github.com/felipesanches/gf-source-modernization at `ae87597` (`tools/verify_repoint_forks.py`): one family per commit; only `repository_url` (and `branch`) change; METADATA.pb parses; the fork's branch holds the commit (git ls-remote of each fork, ancestry in a mirror of the upstream repository); the earlier upstream_info.md text is kept under "Previous investigation".

Assisted by an AI agent (Claude Opus 5.5)
