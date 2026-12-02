# crater-repo-moves-2026-12-02

End-to-end check of fontc branch crater-repo-moves (6a4c1abd on googlefonts/fontc main 821ef67d): does crater reuse a moved repo's checkout and results?

Two targets.json files with the same two entries (Rosario d8bf836009, Diplomata 32dc35e6b4), `before.json` at their upstream URLs (Omnibus-Type, etunni) and `after.json` at their googlefonts forks, as fontc_crater branch crater-targets-2026-12-02 moves them. Run from the fontc worktree, release build, with crater's Python venv (fontc resources/scripts/requirements.txt) on PATH and the cache's google/fonts a worktree at 38f49ace7:

    fontc_crater ci before.json --cache <scratch>/cache --out <scratch>/out    # run1.log
    RUST_LOG=info fontc_crater ci after.json --cache <scratch>/cache --out <scratch>/out    # run2.log

- run 1: both tarballs fetched, 8 targets built (all identical), 0 reused.
- run 2: both checkouts moved ("... moved to googlefonts/..., reusing its checkout"; "moved 4 cached results" each), no tarball fetched, "completed 8 targets (8/8 reused without running ttx_diff)"; the report lists "Moved 8 targets to another repo" and no lost or added targets. `summary.json` holds both runs.
- after run 2 the cache holds only googlefonts/ (checkouts and crater_cached_results): the emptied old org directories are removed.
