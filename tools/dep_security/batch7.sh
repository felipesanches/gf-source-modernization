#!/bin/sh
# pilot batch 7: Calistoga with the fontTools>4.37.1 -> ufo2ft>=2.31.0 coupling (its batch-5 run,
# planned before it, stopped on GlyphName). Waits for batch 6.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH6-DONE /home/fsanches/compartilhado/tmp/dep-security-batch6.log 2>/dev/null; do sleep 60; done
python3 -I tools/dep_security/dep_bump.py run Calistoga \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH7-DONE
