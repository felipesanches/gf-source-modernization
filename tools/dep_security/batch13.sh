#!/bin/sh
# pilot batch 13: Calistoga frozen with fontTools held at its own pin 4.43.0, now that the ufo2ft
# coupling starts above fontTools 4.57.0 (ufo2ft stays 2.27.0): what is left is the compiled
# libraries Python 3.11 forces up. Waits for batch 12.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH12-DONE /home/fsanches/compartilhado/tmp/dep-security-batch12.log 2>/dev/null; do sleep 60; done
rm -rf -- /home/fsanches/compartilhado/gf-source-modernization/logs/dep-security-2026-12-02/Calistoga-frozen-core-hold-fonttools-4.43.0
python3 -I tools/dep_security/dep_bump.py run Calistoga --freeze-core --hold fonttools==4.43.0 \
  --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
  --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
uv cache prune --ci -q
echo BATCH13-DONE
