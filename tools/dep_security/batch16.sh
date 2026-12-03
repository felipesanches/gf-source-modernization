#!/bin/sh
# pilot batch 16: option 2 of bottleneck 00d measured: fontTools held at 4.57.0 (lxml extra uncapped
# from 4.49, so lxml can reach 6.1.0; below 4.58, so ufo2ft keeps its pin; aalt ordering per 4.48),
# toolchain frozen, on instrument-sans, DTPhudu and Calistoga. Waits for batch 15.
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH15-DONE /home/fsanches/compartilhado/tmp/dep-security-batch15.log 2>/dev/null; do sleep 60; done
DB=/home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
for f in instrument-sans DTPhudu Calistoga; do
  python3 -I tools/dep_security/dep_bump.py run "$f" --freeze-core --hold fonttools==4.57.0 --db "$DB" \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
done
echo BATCH16-DONE
