# Dependency security updates for the googlefonts forks

The 471 forks google/fonts #11566-#11573 pointed families at pin pip packages with published advisories (OSV). These tools move the pins to fixed versions and check the fonts still build the same. The census, advisories and fixed versions come from the database `gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite` (tables deps, osv, osv_vulns, dep_fixes, actions); the report is `gfonts-ai-usage-report/28-fork-dependency-security.tex`.

| script              | question it answers                                                                                                                                                                                        |  |
|---------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--|
| `dep_bump.py`       | for one fork: the smallest update of each vulnerable requirements file (uv, lowest versions, conflicts relaxed and bisected, OSV re-check), and whether the fonts built with it pass the functional gate   |  |
| `stage_branch.py`   | for a CLEAN or SAME-AS-BEFORE fork: the commit on the fork's default branch (requirements + CI python-version 3.11) and the push command; never pushes                                                     |  |

```
SHARE=<directory holding the sibling checkouts>
DB=$SHARE/gfonts-ai-usage-report/tools/fork-build-scripts/fork-build-scripts-2026-12-02.sqlite
python3 -I tools/dep_security/dep_bump.py run Kite-One --db $DB --gf $SHARE/google/fonts \
    --gf-ref 38f49ace7 --out logs/dep-security-2026-12-02
python3 -I tools/dep_security/stage_branch.py logs/dep-security-2026-12-02/Kite-One --db $DB
```

Measured constraints built in (see the comments in `dep_bump.py`):

| constraint                                       | why                                                                                                                                           |  |
|--------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|--|
| `setuptools<82` when `fs` is in the file         | fs (fontTools.ufoLib, ufoLib2) imports pkg_resources, removed in setuptools 82: every UFO build fails (probe 2026-12-03)                      |  |
| venv made with the interpreter's `-m venv`       | as the template Makefile; it seeds setuptools on Python <= 3.11, which `uv venv` does not                                                     |  |
| sdists that need system libraries left out       | pycairo needs libcairo2-dev (absent here); QA/proof tools only; recorded as `not_installed` in result.json                                    |  |
| protobuf stays at <=3.20.3                       | diffenator2 caps it; reported as left, with its advisories                                                                                    |  |
| fontTools > 4.55.3 needs ufoLib2 >= 0.17.1       | newer fontTools' string annotations break older ufoLib2's JSON UFO reader: every fontmake instance step fails (`probes/ufolib2_json_load.py`) |  |
| fontTools' extras requested                      | `repacker` etc. carry minimum versions (uharfbuzz for fontTools 4.60's serializer) a freeze without extras never enforces                     |  |
| missing requirements filled after `--no-deps`    | a freeze made on 3.11 lacks backports older Pythons need (exceptiongroup for cattrs on 3.10)                                                  |  |

Evidence per fork in `logs/dep-security-2026-12-02/<fork>/`: `result.json` (plan, builds, gate verdicts, verdict), the new files and their diffs, the uv inputs, `commands.log`, installed package lists, and the functional gate JSON per font. Workstation paths are replaced by placeholders.
