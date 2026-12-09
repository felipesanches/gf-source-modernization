"""Question answered: do two builds of the same fonts differ in anything but head's timestamps?
Compares every table of each pair of same-named .ttf/.otf files (head created/modified/
checkSumAdjustment zeroed). Prints one line per font; exit 1 if any table differs.
Usage: python -I compare_builds.py <dir A> <dir B>   (needs fontTools)"""
import sys, os
from fontTools.ttLib import TTFont
A, B = sys.argv[1:3]; bad = 0
for n in sorted(os.listdir(A)):
    if not n.lower().endswith(('.ttf', '.otf')):
        continue
    a, b = TTFont(os.path.join(A, n)), TTFont(os.path.join(B, n))
    for f in (a, b):
        for k in ('created', 'modified', 'checkSumAdjustment'):
            setattr(f['head'], k, 0)
    diff = [t for t in sorted(set(a.keys()) | set(b.keys())) if t != 'GlyphOrder' and
            (t not in a or t not in b or
             (a[t].compile(a) if t == 'head' else a.getTableData(t)) != (b[t].compile(b) if t == 'head' else b.getTableData(t)))]
    print(n, 'differs in: ' + ' '.join(diff) if diff else 'identical but for head timestamps')
    bad += bool(diff)
sys.exit(1 if bad else 0)
