"""Question answered: do Carlito's shipped TTFs start every composite glyph with a one-point dummy
component (glyph02781) offset by the composite's left side bearing?
Usage: python -I binary_dummy_component.py <google/fonts>/ofl/carlito/Carlito-*.ttf  (needs fontTools)"""
import sys, collections
from fontTools.ttLib import TTFont
for p in sys.argv[1:]:
    f = TTFont(p); gl = f['glyf']; go = f.getGlyphOrder()
    comp = [n for n in go if gl[n].isComposite()]
    first = collections.Counter(gl[n].components[0].glyphName for n in comp)
    print(p.split('/')[-1], 'post format', f['post'].formatType, 'composites', len(comp), 'first component', first.most_common(2))
    for name, _ in first.most_common(1):
        g = gl[name]; c, e, _f = g.getCoordinates(gl)
        print('   %s: points %s, advance %s, in cmap %s, offset == lsb in %d of %d' % (
            name, list(c), f['hmtx'][name][0], name in f.getBestCmap().values(),
            sum(1 for n in comp if gl[n].components[0].x == f['hmtx'][n][1]), len(comp)))
