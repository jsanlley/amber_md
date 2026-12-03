# legacy/

The scripts the amber_md refactor (M0-M7, see `../CHANGELOG.md`) replaced. Kept unedited for
reference and history; nothing in the maintained code runs them, except `tests/make_fixtures.sh`,
which regenerates the golden fixtures (`tests/fixtures/`) from them.

| file | what it was | replaced by |
|---|---|---|
| `old_md_scripts/` | the numbered stage generators (`0-parm` ... `5-prod`), one script per variant (monomer, dimer, dimer_asym, apo, customaa), plus the protein-ligand `1-make_parm`/`2-make_prep`/`3-make_md` sets; `CLAUDE_NOTES.md` lists their reuse problems | `parm/make_parm_{apo,ncov,cov}.sh`, `prep/make_{min,heat,equil,prep}.sh`, `prod/make_prod.sh`, driven by `config/` |
| `prep/make-mdin-peptide-full-main.sh` | monolithic generator for min/heat/equil/prod (monomer, dimer, dimer_asym) | `make_md.sh` + the stage generators |
| `prep/make_prod.sh` | earlier production generator | `prod/make_prod.sh` |
| `prep/analyze_prep.sh` | draft cpptraj checks of the preparation stages | `process_<stage>.cpptraj` (M5.2) + `analyze_md.py` |
| `parm/solvate-pdb.sh` | prototype of a volume-aware solvation / ion calculation | the test solvation in `parm/run_parm.sh` + `parm/calc_ions.sh` (M4.2) |
| `prod/old_cpptraj_scripts/` | trajectory processing (combine replicas, kmeans, RMSF, first-frame pdb) | per-stage processing (M5.2); combine/dry/strip and clustering are planned as later tools |
| `INSTRUCTIONS.md` | step-by-step protocol for the old protein-ligand scripts | `README.md` "Workflow" |
| `calculate_steps.py` | MD steps from a length in ps | `steps_from_ps` in `lib/common.sh` |
