"""Question answered: can this environment's ufoLib2 read a JSON UFO (fontmake's
--ufo-structure=json instance files)? Prints "load OK <glyphs>" or the cattrs sub-exceptions.

Measured 2026-12-03 on Agu-Display's instance_ufos/AguDisplay-Uzo.ufo.json, Python 3.11.15,
attrs 24.2.0, cattrs 24.1.2, fs 2.4.16, orjson 3.11.6 (orjson 3.10.10 the same):
  ufoLib2 0.16.1 + fontTools 4.55.0 / 4.55.3: OK; 4.55.8 / 4.56.0 / 4.57.0 / 4.58.0 / 4.59.0 /
  4.60.2: FAIL (ForwardRef('float') in Transform: "Not enough values ... to structure as
  typing.Tuple[ForwardRef('float'), ...]").
  fontTools 4.60.2 + ufoLib2 0.17.0: FAIL; 0.17.1, 0.18.0, 0.19.1: OK.
  -> rule in dep_bump.py IMPLIES: fonttools > 4.55.3 needs ufoLib2 >= 0.17.1.

  <venv>/bin/python -I probe ufolib2_json_load.py <font.ufo.json>
"""
import sys, ufoLib2
p = sys.argv[1]
try:
    f = ufoLib2.Font.json_load(open(p, "rb"))
    print("load OK", len(f))
except Exception as e:
    print("FAIL", type(e).__name__, e)
    def walk(x, d=1):
        for y in getattr(x, "exceptions", []):
            print("  " * d + type(y).__name__ + ": " + str(y)[:300]); walk(y, d + 1)
    walk(e)
