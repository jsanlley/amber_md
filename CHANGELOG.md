# Changelog: amber_md refactor

Running log of the refactor (filetree → parm → prep → prod generators).
Plan: one config-driven bash generator per stage; reproduce the legacy output first (golden-file diffs), then fix the protocol in separate commits.

## Status
- Current milestone: **M0, housekeeping**
- Next: M1, freeze legacy behavior (golden fixtures)

## Open decisions
- M0: keep `make_filetree.py` (SEEKR/qmrebind layout) or replace it with `make_filetree.sh` (README layout)?
- M1: reference legacy script for each stage (proposed: the numbered stage generators in `old_md_scripts/`).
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
