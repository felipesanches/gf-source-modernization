#!/bin/sh
# pilot batch 4: Calistoga again after two fixes (inconsistent old freeze installed --no-deps as
# pip did; protobuf > 3.20.3 needs gflanguages >= 0.7.8), full plan, then frozen if needed.
# Waits for batch 3.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH3-DONE /home/fsanches/compartilhado/tmp/dep-security-batch3.log 2>/dev/null; do sleep 60; done
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
run() {
  python3 -I tools/dep_security/dep_bump.py run "$@" --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
}
run Calistoga
v=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('verdict',''))" logs/dep-security-2026-12-02/Calistoga/result.json 2>/dev/null)
case "$v" in CLEAN|SAME-AS-BEFORE|UNCHANGED) ;; *) run Calistoga --freeze-core ;; esac
echo BATCH4-DONE
