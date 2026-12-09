"""What would Glyphs.app change or show oddly when it opens a babelfont TTF->.glyphs conversion?
Counts: inactive masters/layers (active = 0), composites Glyphs auto-aligns (no alignment = -1)
whose first component is offset or whose width differs from that base glyph's width,
components with transforms, glyph names synthesised (uniXXXX / glyphNNNNN), anchors, kerning.
Usage: python -I glyphs_open_check.py FILE.glyphs ...   (needs openstep_plist)"""
import sys, re, collections, openstep_plist
for path in sys.argv[1:]:
    d = openstep_plist.load(open(path, encoding='utf-8'), use_numbers=True)
    c = collections.Counter()
    masters = d.get('fontMaster', [])
    c['masters'] = len(masters); c['masters inactive'] = sum(1 for m in masters if m.get('active', 1) == 0)
    width = {}
    for g in d['glyphs']:
        for L in g.get('layers', []):
            width[g['glyphname']] = L.get('width', 0); break
    ex = collections.defaultdict(list)
    for g in d['glyphs']:
        n = g['glyphname']
        if re.match(r'^(uni[0-9A-F]{4,}|u[0-9A-F]{5}|glyph\d+)$', n): c['names synthesised'] += 1
        for L in g.get('layers', []):
            c['layers'] += 1
            if L.get('active', 1) == 0: c['layers inactive'] += 1
            if L.get('anchors'): c['layers with anchors'] += 1
            sh = L.get('shapes', [])
            comps = [s for s in sh if 'ref' in s]
            if not comps: continue
            c['layers with components'] += 1
            for s in comps:
                if any(k in s for k in ('scale', 'angle', 'slant')): c['components transformed'] += 1
            if all('ref' in s for s in sh) and not any(s.get('alignment', 0) == -1 for s in comps):
                c['all-component layers auto-aligned'] += 1
                f = comps[0]; pos = f.get('pos', (0, 0))
                if tuple(pos) != (0, 0) and pos[0] != 0:
                    c['  first component x-offset (Glyphs moves it to 0)'] += 1; ex['xoff'].append(n)
                if f['ref'] in width and abs(width[f['ref']] - L.get('width', 0)) > 0.5 and len(comps) >= 1:
                    c['  width differs from base (Glyphs resets it)'] += 1; ex['width'].append(n)
    c['kerning masters'] = len(d.get('kerningLTR', d.get('kerning', {})))
    c['featurePrefix lines'] = sum(p.get('code', '').count('\n') for p in d.get('featurePrefixes', []))
    print('==', path)
    for k, v in c.items(): print('  %-52s %d' % (k, v))
    for k, v in ex.items(): print('  e.g. %s: %s' % (k, ' '.join(v[:12])))
