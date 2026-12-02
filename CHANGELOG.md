# Changelog: amber_md refactor

Running log of the refactor (filetree → parm → prep → prod generators).
Plan: one config-driven bash generator per stage; reproduce the legacy output first (golden-file diffs), then fix the protocol in separate commits.

## Status
- Current milestone: **M1, freeze legacy behavior** (scripts written; fixtures to be generated and committed)
- Next: M2, `lib/common.sh` + config format + `config/*.conf`

## Open decisions
- M6 protocol fixes (each discussed before changing):
  - Restrained heat/equil masks using `&` across ranges that don't overlap (selects 0 atoms).
  - Equilibration length: 250 vs 500 ps.
  - `TIP3PBOX` with OPC in `run_parm_dimer.sh`.
  - `irest`/`ntx` for continued production segments.
  - Ion counts from `../calculate_salt.py`.
  - `barostat` comment wording.

## Log

### 2026-12-02: M0 housekeeping
- Moved the legacy scripts into the new layout (`parm/`, `prep/`, `prod/old_cpptraj_scripts/`, `old_md_scripts/0-parm/old_protein*`). All moves were checked byte-identical against HEAD.
- `old_md_scripts/README.md` → `old_md_scripts/CLAUDE_NOTES.md` (minor edits).
- Removed `old_cpptraj_scripts/clustering/1-copy_clustering.sh` (one-off copy helper with hard-coded `mpro_trajectories_sztain` paths).
- Added `CHANGELOG.md`.

### 2026-12-02: M0 filetree + legacy references
- Committed the reorg (d739ff5).
- Replaced `make_filetree.py` (SEEKR/qmrebind layout) with `make_filetree.sh`, which builds the README `model/` layout: idempotent, never overwrites the pdb, runs nothing. The old script was copied unchanged to `tools/make_filetree.py`.
- Decision: the golden-fixture references are **both** the numbered stage generators in `old_md_scripts/` **and** the monolithic `prep/make-mdin-peptide-full-main.sh`. They disagree on some values (e.g. monomer ligand mask `:307` vs `:307-317`, restrained mask `:1-307` vs `$restraint & $ligand`), so each gets its own fixture set and config. The new generators have to reproduce both, using only config values.

### 2026-12-02: M0 docs + replica layout
- Combined README.md and NOTES.md into README.md. NOTES.md had no content of its own, so it was removed. The two duplicated covalent/non-covalent parameterization paragraphs were merged into one, with no information lost.
- Decision: replicas live in `prod/1..N`, matching the legacy scripts. README layout updated; `make_filetree.sh` takes an optional `n_replicas` (default 3, as in `cleanup.sh` and the processing loops).

### 2026-12-02: M1 golden fixtures (tooling)
- Decision: `old_md_scripts/` is reference-only and is not edited.
- Added `tests/make_fixtures.sh`. It runs the unmodified legacy generators into `tests/fixtures/{stage,monolithic,protein_ligand}/`, with fixed inputs (`sys`, `LIG`, charge 0, 306/307). `$HOME` and `$AMBERHOME` are pinned as literal text, because the unquoted legacy heredocs expand them at generation time. It refuses to overwrite existing fixtures.
- Added `tests/golden_diff.sh [--raw] <fixture> <generated>`. It compares the file lists and the normalized contents: `.mdin` title, `!` comments outside quotes and trailing commas are ignored; tleap/cpptraj trailing `#` comments are ignored; `.sh`/`.slurm` are compared as-is apart from whitespace.
- Coverage gaps (no legacy reference exists): apo heat/equil, apo monomer tleap (`make_prep_apo.sh` is dimer-only), `process_equil.cpptraj` for dimers (hard-codes `:1-306`).

#### Differences between the legacy references (monomer, from golden_diff)
| Item | stage (`old_md_scripts/1-5`) | monolithic (`make-mdin-peptide-full-main.sh`) | protein_ligand (`3-make_md.sh`) |
| --- | --- | --- | --- |
| min4 ligand mask | `:307 & !@H=` | `:307-317 & !@H=` | `:307 & !@H=` (arg) |
| min3 backbone mask | `:1-306@CA,N,C,O` | same | `:1-306@CA,N,C,O,S & !@H=` |
| rheat mask | `:1-306 & :307` (0 atoms?) | `:1-306 & :307-317` (0 atoms?) | `:1-306 & :307` (0 atoms?) |
| requil mask | `:1-307` | `:1-306 & :307-317` (0 atoms?) | `:1-306 & :307` (0 atoms?) |
| equil length | 250 ps | 250 ps | 500 ps |
| system name in files | arg | = state (`monomer_min1...`) | arg |
| run scripts | `set -euo pipefail` (min/heat) | indented heredocs (shebang not on line 1) | copies files to next stage, `ambpdb` snapshots |
