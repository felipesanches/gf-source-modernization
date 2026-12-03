#!/bin/sh
# pilot batch 14: the fontTools 4.43.0 variants again with only the `repacker` extra requested, so
# lxml can leave 4.9.4 (high-rated XXE): DTPhudu (fontTools 4.43.0 + ufo2ft 2.28.0, UNCHANGED before)
# and instrument-sans (fontTools 4.43.0, CLEAN before). Waits for batch 13.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH13-DONE /home/fsanches/compartilhado/tmp/dep-security-batch13.log 2>/dev/null; do sleep 60; done
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
run() {
  python3 -I tools/dep_security/dep_bump.py run "$@" --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
}
rm -rf -- /home/fsanches/compartilhado/gf-source-modernization/logs/dep-security-2026-12-02/DTPhudu-frozen-core-hold-fonttools-4.43.0-hold-ufo2ft-2.28.0 /home/fsanches/compartilhado/gf-source-modernization/logs/dep-security-2026-12-02/instrument-sans-frozen-core-hold-fonttools-4.43.0
run DTPhudu --freeze-core --hold fonttools==4.43.0 --hold ufo2ft==2.28.0
run instrument-sans --freeze-core --hold fonttools==4.43.0
echo BATCH14-DONE
