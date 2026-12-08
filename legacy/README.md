# legacy/

The scripts the amber_md refactor (milestones M0-M7; history in `git log`) replaced. Kept unedited for
reference and history; nothing in the maintained code runs them, except `tests/make_fixtures.sh`,
which regenerates the golden fixtures (`tests/fixtures/`) from them.

| file | what it was | replaced by |
|---|---|---|
| `old_md_scripts/` | the numbered stage generators (`0-parm` ... `5-prod`), one script per variant (monomer, dimer, dimer_asym, apo, customaa), plus the protein-ligand `1-make_parm`/`2-make_prep`/`3-make_md` sets; their reuse problems are listed below | `parm/make_parm_{apo,ncov,cov}.sh`, `prep/make_{min,heat,equil,prep}.sh`, `prod/make_prod.sh`, driven by `config/` |
| `prep/make-mdin-peptide-full-main.sh` | monolithic generator for min/heat/equil/prod (monomer, dimer, dimer_asym) | `make_md.sh` + the stage generators |
| `prep/make_prod.sh` | earlier production generator | `prod/make_prod.sh` |
| `prep/analyze_prep.sh` | draft cpptraj checks of the preparation stages | `process_<stage>.cpptraj` (M5.2) + `analyze_md.py` |
| `parm/solvate-pdb.sh` | prototype of a volume-aware solvation / ion calculation | the test solvation in `parm/run_parm.sh` + `parm/calc_ions.sh` (M4.2) |
| `prod/old_cpptraj_scripts/` | trajectory processing (combine replicas, kmeans, RMSF, first-frame pdb) | per-stage processing (M5.2); combine/dry/strip and clustering are planned as later tools |
| old protocol (below) | step-by-step protocol for the old protein-ligand scripts | `README.md` "Workflow" |
| `calculate_steps.py` | MD steps from a length in ps | `steps_from_ps` in `lib/common.sh` |

## Old protein-ligand protocol

How the old scripts were run, kept so results made with them can be traced. Use `README.md` "Workflow" for new systems.

Builds a non-covalent protein-ligand complex in explicit solvent (0.150 M NaCl, 310 K, pH 7.4):

1. Put `protein.pdb` and the ligand pdb (`LIG.pdb`, residue name = file name, no CONECT records) in a folder named
   after the system; run everything from there.
2. `1-run_parm.sh LIG <charge>`: antechamber (AM1-BCC charges, GAFF atom types) → `parm/antechamber`, `parm/tleap`.
3. `2-run_prep.sh`: tleap, ff19SB protein + OPC water + GAFF ligand, truncated octahedron 10 Å from the protein,
   Na+/Cl- for 0.150 M. Ion counts were fixed per script and had to be adjusted by hand per protein.
4. `3-make_md.sh <n_protein_residues> <ligand_resid> <pdb_name>`: writes min/heat/equil inputs under `prep/` and
   production under `prod/1`.
5. `prep/min`, `prep/heat`, `prep/equil`: `. run_<stage>.sh` in each, in that order.
6. `cp -r prod/1 prod/2`, `cp -r prod/1 prod/3` for replicas.
7. `run_prod.sh` ran 250 ns; each further 250 ns was enabled by commenting out the previous `pmemd.cuda` line and
   uncommenting the next.
8. `cpptraj -i process_prod.cpptraj` per 250 ns segment; `4-combine_prod.sh <system> <n_residues>` combined four
   segments.

Simulation settings: periodic truncated octahedron; SHAKE on bonds to hydrogen; 2 fs step; 10 Å nonbonded cutoff;
310 K; heating NVT (250 ps restrained + 250 ps unrestrained, 50 frames each); equilibration NPT (500 ps restrained +
500 ps unrestrained, 100 frames each); production NPT, 250 ns at 100 ps/frame (2500 frames). Processed resolution:
equilibration 100 frames (5 ps/frame), production 250 frames (1 ns/frame).

## Reuse problems of the old scripts

What the refactor fixed (the old stages: `0-parm` → `1-prep` → `2-min` → `3-heat` → `4-equil` → `5-prod`):

1. Monomer, dimer, asymmetric-dimer, apo and custom-AA variants were separate files with hard-coded residue masks.
2. The same AMBER namelists and `pmemd.cuda` chains were repeated across generators and the monolithic generator.
3. Generation and execution were mixed, and scripts depended on the caller's current directory.
4. Force fields, water model, ion counts, durations, scheduler settings and environment activation were not
   consistently configurable.
5. Orchestration scripts (`run_scripts/`) referred to the old `make_md_scripts` path or sourced generated scripts.
6. `io/cleanup.sh` moved files with destructive globs and is not idempotent (do not run it on a run folder without a
   backup); `solvate-pdb.sh` is incomplete; `5-prod/put_prod.sh` sources a helper that does not exist; production
   replicas were partly commented out.
7. Most scripts lacked argument validation and `set -euo pipefail`.

Also missing in the old `0-parm`: a generator for the `.mc` file `prepgen` needs for covalent residues (capped with
ACE/NME), and an explicit ligand-extraction step.
