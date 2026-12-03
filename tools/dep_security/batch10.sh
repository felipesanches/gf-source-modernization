#!/bin/sh
# pilot batch 10: Calistoga frozen with fontTools held at 4.43.0 (its fontTools 4.60.2 build changes
# ccmp/mark shaping and Oslash's hinting). Waits for batch 9.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH9-DONE /home/fsanches/compartilhado/tmp/dep-security-batch9.log 2>/dev/null; do sleep 60; done
python3 -I tools/dep_security/dep_bump.py run Calistoga --freeze-core --hold fonttools==4.43.0 \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH10-DONE
