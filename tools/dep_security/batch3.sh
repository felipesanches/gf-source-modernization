#!/bin/sh
# pilot batch 3: forks planned with the over-strict wheel rule (gftools moved for a pure-Python
# sdist), redone with the fixed planner; then the --freeze-core fallback for every fork of
# batches 1-3 whose full update is not CLEAN, SAME-AS-BEFORE or UNCHANGED. Waits for batch 2.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH2-DONE /home/fsanches/compartilhado/tmp/dep-security-batch2.log 2>/dev/null; do sleep 60; done
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
run() {
  python3 -I tools/dep_security/dep_bump.py run "$@" --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
}
for f in DTPhudu; do run "$f"; done
for f in Kite-One Calistoga DTPhudu instrument-sans Alata agdasima-fonts Fruktur; do
  v=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('verdict',''))" "logs/dep-security-2026-12-02/$f/result.json" 2>/dev/null)
  case "$v" in CLEAN|SAME-AS-BEFORE|UNCHANGED) ;; *) run "$f" --freeze-core ;; esac
done
echo BATCH3-DONE
