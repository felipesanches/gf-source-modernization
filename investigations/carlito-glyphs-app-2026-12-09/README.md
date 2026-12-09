# googlefonts/carlito: why the .glyphs sources look corrupted in Glyphs (2026-12-09)

Question: Aaron Bell reported that the .glyphs sources in googlefonts/carlito (main a8d610e, our
conversion of 2026-11-04 with babelfont d7f67ca) look corrupted. They build to fonts equivalent to
the release (CLEAN in landed.tsv: 0 table-gate rows, functional PASS, 4 styles), so the problem is
in how Glyphs presents them, not in what fontc compiles. Glyphs.app was not available here; the
findings below are measured on the files, and what Glyphs does with them follows the Glyphs 3 file
format specification (GlyphsSDK, GlyphsFileFormatv3.md).

| finding                                                                                     | files            | cause                                                                 |
|---------------------------------------------------------------------------------------------|------------------|-----------------------------------------------------------------------|
| every master and every layer is written `active = 0` (inactive)                             | all 4            | babelfont d7f67ca: `Layer::new` and the master default left `active` false; fixed upstream by 85e5b99d (2026-10-23), 8606192d (2026-11-12) and `active: master.active` |
| every composite starts with a one-point dummy component (glyph02781) offset by the composite's LSB; Glyphs auto-aligns all-component glyphs (component `alignment` default 0), treating that dummy as the base | Bold, Italic, Regular (1,400 / 1,364 / 1,387 composites) | faithful to the shipped TTFs (`binary_dummy_component.py`); the converter writes no `alignment = -1` |
| glyph names are uniXXXX / glyphNNNNN                                                         | all 4            | the TTFs carry no names (post format 3)                               |
| no kerning or anchors; GDEF and GPOS as 30,000-45,000 lines of feature code in a prefix     | all 4            | the TTF reader keeps the release's layout tables as FEA               |
| implied on-curve points written as nodes (x.5 coordinates)                                   | all 4            | the TTF reader draws through skrifa's pen (pr-bodies/babelfont-ttf-stored-points.md) |

**Confirmed by Aaron (Glyphs 3.5):** "The document “Carlito-Regular.glyphs” could not be opened.
Problem with file at line 36815. Unknown token “active”". Line 36815 is the master's `active = 0;`;
`active` is the only key in the four files that GlyphsFileFormatv3.md does not define. Glyphs 3
refuses the file outright, so the auto-alignment finding shows only once it opens.

Fix: delete every `active = 0;` line (masters and layers default to active). Built with
gftools-builder (gftools-rust, the build land.py uses) before and after, Carlito's four fonts are
identical but for head's timestamps (`compare_builds.py`; `carlito-a8d610e-without-active-builds.txt`).

Second fix, for the composites: `tools/glyphs_disable_component_alignment.py` writes
`alignment = -1;` ("Disabled: automatic positioning is disabled") on every component, so Glyphs
shows each where the file puts it: 4,024 / 3,855 / 4,030 components in Bold / Italic / Regular
(Bold Italic has none). Every component and nothing else changes (openstep_plist; glyphsLib 6.17.2
reads Aacute as width 1185, components at (8,0), (0,0), (236,-78), alignment -1). Built before and
after, the fonts are identical but for head's timestamps (`carlito-alignment-edit-builds.txt`).

Scope of `active = 0` (`scan_inactive.sh`, last pushed commit per repository): 182 of the 225
pushed googlefonts repositories with a local mirror (`inactive-scan-2026-12-09.tsv`, second column =
number of `active = 0` lines; 1 repository has no mirror).

Files:
- `glyphs_open_check.py`: counts what Glyphs would show oddly (inactive masters/layers, auto-aligned
  composites whose base is offset or whose width differs, synthesised names, kerning, prefix size).
  `python -I glyphs_open_check.py sources/*.glyphs` (needs openstep_plist). Output for carlito
  a8d610e: `carlito-a8d610e-glyphs-open-check.txt`.
- `binary_dummy_component.py`: the dummy first component in the shipped TTFs (google/fonts
  07ace6aba). Output: `carlito-binaries-dummy-component.txt`.
- `scan_inactive.sh`: the repository scan above.
- `compare_builds.py`: two builds equal but for head timestamps. `python -I compare_builds.py <A> <B>`.

Model: Claude Opus 5.5.
