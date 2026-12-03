#!/bin/sh
# pilot batch 2: forks to redo after planner changes (Kite-One, Calistoga: wheel-availability floors;
# Calistoga also needs Python 3.8 installed for its old build), then
# Fruktur (requirements.txt and requirements-test.txt); waits for batch 1 to finish first
cd /home/fsanches/compartilhado/gf-source-modernization || exit 1
until grep -q BATCH-DONE /home/fsanches/compartilhado/tmp/dep-security-batch1.log 2>/dev/null; do sleep 60; done
for f in Kite-One Calistoga Fruktur; do
  python3 -I tools/dep_security/dep_bump.py run "$f" \
    --db /home/fsanches/compartilhado/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite \
    --gf /home/fsanches/compartilhado/google/fonts --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02 --clean 2>&1 | tail -1
  uv cache prune --ci -q
done
echo BATCH2-DONE
