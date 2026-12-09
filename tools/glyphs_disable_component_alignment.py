#!/usr/bin/env python3
"""Question answered / edit made: write `alignment = -1;` on every component of a .glyphs file, so
Glyphs.app shows each component where the file puts it instead of re-positioning it.

Why: Glyphs positions the components of a glyph automatically (component `alignment` default 0,
"automatic positioning follows the normal eligibility rules", GlyphsFileFormatv3.md); `-1` is
"Disabled: automatic positioning is disabled". Sources converted from binaries carry the binary's
absolute component offsets, so Glyphs' re-positioning moves glyphs away from the release (Carlito:
every composite starts with a one-point dummy component that Glyphs takes for the base). fontc and
glyphsLib build from the stored positions either way, so the compiled fonts do not change; check
with investigations/carlito-glyphs-app-2026-12-09/compare_builds.py.

Works on the unindented Glyphs 3 text the converter writes: a component is a `{ ... }` dictionary
holding a `ref = ...;` line; `alignment = -1;` becomes its first key (keys are alphabetical). A
component that already has an `alignment` line is left as it is. Prints per file how many
components it changed. Exit 1 if a file does not look like that layout.

  python3 tools/glyphs_disable_component_alignment.py sources/*.glyphs
"""
import re
import sys


def edit(text):
    lines = text.split("\n")
    stack, comps, has_alignment = [], set(), set()
    in_string = False
    for i, line in enumerate(lines):
        # skip quoted multi-line values (feature code is full of braces)
        quotes = len(re.findall(r'(?<!\\)"', line))
        was_in_string = in_string
        if quotes % 2:
            in_string = not in_string
        if was_in_string or in_string:
            continue
        s = line.strip()
        if s == "{":
            stack.append(i)
        elif s in ("}", "},", "});", "}\n"):
            if stack:
                stack.pop()
        elif s.startswith("ref = ") and stack:
            comps.add(stack[-1])
        elif s.startswith("alignment = ") and stack:
            has_alignment.add(stack[-1])
    todo = sorted(comps - has_alignment)
    out = []
    todo_set = set(todo)
    for i, line in enumerate(lines):
        out.append(line)
        if i in todo_set:
            out.append("alignment = -1;")
    return "\n".join(out), len(todo), len(comps)


def main():
    bad = 0
    for path in sys.argv[1:]:
        text = open(path, encoding="utf-8").read()
        if "\n.formatVersion = 3;" not in text:
            print("%s: not a Glyphs 3 file as the converter writes it" % path)
            bad += 1
            continue
        new, changed, total = edit(text)
        if changed:
            open(path, "w", encoding="utf-8").write(new)
        print("%s: %d of %d components set to alignment = -1" % (path, changed, total))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
