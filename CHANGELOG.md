# Changelog: amber_md refactor

Running log of the refactor (filetree → parm → prep → prod generators).
Plan: one config-driven bash generator per stage; reproduce the legacy output first (golden-file diffs), then fix the protocol in separate commits.

## Status
- Refactor M0-M7 complete (M5.4 committed as 0985a56); later sessions below. Current (2026-12-07): production segments run as separate SLURM jobs, chained per replica — **committed and pushed as `228d013`** (this session's entry below; only the corrections to this Status line and to the `irest`/`ntx` open decision came after that commit). VMD files, VMD-M1, VMD-M2 and VMD-M2b are **committed** (`ed2c98d`, `7b6af35`) — the earlier "uncommitted until Javier commits" here was stale. Next: VMD-M3 (run_equil.sh / run_prod.sh / sync_cluster.sh pull call viz/make_vmd.sh; golden check).

## Open decisions
- M6 protocol fixes (each discussed before changing):
  - Restrained heat/equil masks using `&` across ranges that don't overlap (selects 0 atoms).
  - Equilibration length: 250 vs 500 ps.
  - `TIP3PBOX` with OPC in `run_parm_dimer.sh`.
  - ~~`irest`/`ntx` for continued production segments.~~ **Settled 2026-12-07** (entry below):
    `irest=1, ntx=5`, so a segment continues the previous one's coordinates, velocities *and*
    clock and a replica's segments form one continuous trajectory. See README "Replicas and
    segments".
  - Ion counts from `../calculate_salt.py`.


## Log

### 2026-12-07: production segments as separate SLURM jobs, chained per replica

**Why.** The generators treated segments as lines in one run script: `make_prod.sh` wrote all
`PROD_SEGMENTS` chained `pmemd.cuda` calls into both `run_prod.sh` and `run_prod.slurm`, with the
ones past `PROD_ACTIVE_SEGMENTS` commented out, and `submit_prod.sh` submitted one job per
*replica*. That is right on a workstation, where there is no wallclock, but on a cluster it means
`PROD_ACTIVE_SEGMENTS=4` asks one job to run 4 × `PROD_NS`: at 250 ns a segment, ~1 µs and far past
any wall. There was no way to express "one replica = a chain of jobs". The README did not mention
segments at all.

Javier's model, which this implements: **replicas are independent and parallel** (sampling breadth
and a variance estimate, diverging through `ig = -1`), **segments are sequential within a replica**
(one continuous trajectory, cut up only to fit a wallclock and to extend to longer timescales). The
intended baseline for his MD generally is 4 × 250 ns in triplicate.

**Changed.**
- `prep/make_prod.sh`: new `prod_slurm_segments` and `prod_slurm_process`, used for
  `run_prod.slurm` in place of `prod_lines`/`process_lines`. The SLURM script now runs **one
  segment per job**, selected by its first argument (`seg=${1:-1}`) through a generated `case` whose
  branches are the existing `pmemd_line` output, so the restart chain is still produced by one
  helper rather than written twice. Unknown segment numbers exit 2 naming the valid range.
  `run_prod.sh` (local) is unchanged: all active segments chained in one script.
- `prep/make_prod.sh`: processing split. Every cluster segment writes its own
  `dat/<system>_prod<N>_{temp,press,dens,energy}.dat` from its mdout, so a chain can be judged
  after its first segment instead of only after the last; the final segment of the chain
  (`seg -eq PROD_ACTIVE_SEGMENTS`) additionally runs `process_prod.cpptraj` for the full-trajectory
  pass (concatenation, RMSD, RMSF, dry pdbs). Filenames are the ones `analyze_md.py` already
  expects, so plotting needed no change. *Deviation from the plan as discussed:* this needed no new
  `process_prod_seg.cpptraj` and no cpptraj `$SEG` variable — the segment number is a shell
  variable in a heredoc, which keeps the existing `<system>_prodN_*.dat` names (a cpptraj `$SEG`
  would have forced `$SEG`-suffixed names, since `$SEG_temp` parses as one variable).
- `make_cluster.sh`: `submit_prod.sh` builds the chain. Per replica it submits segments
  1..`PROD_ACTIVE_SEGMENTS` with `sbatch --parsable`, each but the first carrying
  `--dependency=afterok:<previous job>`; job names are `<SCHED_JOB_NAME>_rep<N>_seg<S>`. New
  `--from <segment>` resumes a chain that stopped. `--parsable` output is trimmed at `;` (it can
  print `jobid;cluster`). Replicas get no dependency on each other, so they still run in parallel.
- `README.md`: new "Replicas and segments" section stating the distinction, the per-path table
  (local vs cluster), what `afterok` does to a failed chain, how to extend with
  `PROD_ACTIVE_SEGMENTS` + `--from`, and the benchmark-before-a-full-matrix step. Tree entries for
  `make_prod.sh`, `prod/` and `submit_prod.sh` updated; workflow step 6 points at the new section.

**No config keys added.** The chain length is `PROD_ACTIVE_SEGMENTS`, which already governed the
span of `process_prod.cpptraj`, so "segments intended to run" has one meaning everywhere.
`SCHED_WALLTIME` already existed for the per-segment wall.

**Checked (scratch copy of the mpro_nirm_wt_7VH8_4WI model, `PROD_ACTIVE_SEGMENTS=4`; nothing in
any project touched).**
- `bash -n` on both generators and on every generated script.
- Generated `run_prod.slurm`: 4 case branches, restart chain `equil.rst → prod1.rst → prod2.rst →
  prod3.rst` as intended, each segment writing its own `.nc`/`.rst`/`.info`.
- `run_prod.slurm 7` → `segment 7 is not in 1-4: regenerate with a larger PROD_SEGMENTS`, exit 2.
- `submit_prod.sh` dry-run against a stub `sbatch` on PATH (three replicas): each replica's segment
  1 has no dependency; segments 2-4 depend on the preceding segment **of the same replica**; no
  cross-replica dependency; 12 distinct job names.
- `./submit_prod.sh 2 3` submits only those replicas; `--from 3 1` submits replica 1 segments 3-4
  with 4 depending on 3; `--from 0`, `--from 9`, `--from x` and a bare `--from` are all rejected.
- The per-segment thermo block run for real under `cpptraj` (an existing equilibration mdout stood
  in for `prod1.mdout`): all four `.dat` files written, `prod1[TEMP]` etc. resolving correctly,
  header `#Time prod1_TEMP`.
- Local `run_prod.sh` still carries 4 chained `pmemd.cuda` lines and one end-of-run processing call.

**Decided (Javier), and applied.**
- `config/defaults.conf`: `PROD_ACTIVE_SEGMENTS` **1 → 4**, making 4 × `PROD_NS` (1 µs at 250 ns)
  per replica the baseline for every system generated from now on, not a per-project override. The
  key's comment now states the baseline, the triplicate convention and the local-vs-cluster
  difference. Consequence to be aware of: a *local* `run_prod.sh` now chains four segments in one
  script, i.e. 1 µs serially on the workstation, where before it ran one.
- **Frame density kept as it was**: `PROD_WRITE_PS=100` (2,500 frames a segment) and
  `PROD_PROCESS_STRIDE=10` (250 kept, so 1,000 frames per 1 µs replica, 3,000 per system). Raised
  because `ntwx` cannot be revisited once the jobs have run, and 100 ps smooths side-chain and
  H-bond dynamics; the raw `.nc` keeps all 2,500 per segment on the cluster, so the *stride* stays
  recoverable even though `ntwx` does not. Kept at Javier's decision.
- Checked after the default change: an **unedited** config now generates 4 active segments,
  `submit_prod.sh` with `segments=4`, the full-trajectory pass triggering at `seg -eq 4`,
  `process_prod.cpptraj` spanning all four, and `prod.mdin` unchanged at `ntwx=50000` (100 ps).
  No per-system override is needed for the baseline any more.

**Noticed, not changed:** the Status line above says the VMD work is "uncommitted until Javier
commits", but the worktree is clean and `ed2c98d viz: black background, 500px view` is in history —
the line is stale.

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

### 2026-12-02: M2 lib/common.sh + config format
- Committed the M1 fixtures (c5bd399).
- `config/defaults.conf`: protocol defaults (ff19SB/gaff/OPC, 10 Å octahedron, 310 K, 2 fs, stage lengths and output frequencies in ps, production segments, run environment, SLURM/Delta). The values reproduce the stage reference.
- `config/example.conf`: documented per-system template. Required: `SYSTEM_NAME`, `NRES`, `LIGAND_MODE` (none/noncovalent/covalent). Ion counts are required only by the tleap stage. `LIGAND_MASK` is required for covalent systems, because the custom residue sits inside the protein numbering.
- `lib/common.sh`: `die`, `require_int`, `require_keys`, `load_config` (defaults → system config → validation → `derive_defaults`), `make_stage_dir` (keeps the legacy 'file already exists...' skip, plus force), `steps_from_ps` (calculate_steps.py math), `pmemd_line` (the restart-chained pmemd.cuda command).
- Derived masks follow `make_min.sh`. Heat/equil restraint masks default to `:1-(NRES+LIGAND_NRES)`, which is the legacy behavior for dimer/dimer_asym heat and for all stage equil. Only legacy monomer heat (`&` form) differs, and its config sets that explicitly.
- Ligand file defaults follow the protein_ligand parm scripts (`LIG.frcmod/.lib`; `LIG_capped.prepin`, `LIG_capped_ff19SB.frcmod LIG_capped_gaff.frcmod`). The stage customaa configs override them with the legacy `LIG.frcmod2 LIG.frcmod1`.
- `tests/configs/{stage,monolithic,protein_ligand}/*.conf`: 12 configs, one for each fixture, setting only values that differ from the defaults.
- `tests/check_configs.sh`: loads each config and compares the masks, step counts, temperature, fit mask and SLURM fields with the values in its fixture. All 12 match; a deliberately broken mask is reported.

### 2026-12-02: M3.1 prep/make_min.sh
- Committed M2 (6211a5e).
- Decisions: generated run scripts always start with `set -euo pipefail`, so a failed round stops the chain; `golden_diff.sh` ignores `wait` and `set -euo pipefail` lines. The protein_ligand run-script extras (progress echoes, copies to the next stage, `ambpdb` snapshots, `process_prod.cpptraj`) are deferred to M5 and are accepted golden differences until then.
- `prep/make_min.sh [-f] <system.conf> [out_dir=prep/min]`: min1-min5 from config masks; min4 is written only when `MIN_LIGAND_MASK` is set (apo); restart chain built with `pmemd_line`. Based on `old_md_scripts/2-min/make_min.sh` (logic) and the annotated heredocs of `make_min_monomer.sh`. The per-line `! ... (p.xxx)` comments are kept; the mask-description comments now match the actual masks (the old copies said 'strong restraint on all non-hydrogen atoms' for the min2 protein mask, etc.).
- `make_stage_dir`: skips a stage only when its directory already has files, so empty directories from `make_filetree.sh` are used.
- `tests/run_golden.sh <stage> [ref]`: generates the stage for every config whose fixture has it and diffs against the fixture. min: 8/8 stage + monolithic identical; protein_ligand differs only by the M5 extras.

### 2026-12-02: M3.2 prep/make_heat.sh
- Committed M3.1.
- Decision: `parm/make_parm_cov.sh` and `parm/make_parm_ncov.sh` (Javier's current edits) are M4 references, alongside the protein_ligand parm scripts.
- `prep/make_heat.sh [-f] <system.conf> [out_dir=prep/heat]`: rheat (restrained by `HEAT_RESTRAINT_MASK`, tempi 0) → heat (tempi = TEMP), NVT Langevin. `nstlim` and the output frequency come from `HEAT_PS`/`HEAT_WRITE_PS`; rheat restarts from min5. The template and its manual comments come from the heat heredocs in `make-mdin-peptide-full-main.sh` (the stage `make_heat.sh` had none).
- Golden: 6/6 stage + monolithic identical; protein_ligand differs only by the M5 extras. Apo heat (no legacy fixture) gives rheat mask `:1-NRES`.

### 2026-12-02: M3.3 prep/make_equil.sh
- Committed M3.2.
- Decisions:
  - The equilibration processing input exists to produce an autoimaged, aligned equilibration trajectory for every system, whatever the ligand or state. One file, named `process_equil.cpptraj`.
  - The representative structure is the last frame of the equilibration run, selected by cpptraj (`trajin ... lastframe`) instead of a hard-coded `onlyframes 50 50 1`. No config key.
- `prep/make_equil.sh [-f] <system.conf> [out_dir=prep/equil]`: requil (restrained by `EQUIL_RESTRAINT_MASK`, NPT) → equil (unrestrained), both `ntx=5, irest=0` as in legacy; `nstlim` and output frequencies from `EQUIL_PS`/`REQUIL_WRITE_PS`/`EQUIL_WRITE_PS`. `run_equil.sh` chains from heat and ends with `cpptraj -i process_equil.cpptraj`. Template from the annotated `make_equil_monomer.sh`; the `barostat=1` comment now says "Berendsen barostat" (was "thermostat"; comment only).
- `process_equil.cpptraj`: pass 1 runs autoimage → `rms fit $FIT_MASK` → `<sys>_equil_aligned.nc`; pass 2 runs `clear actions/trajin/trajout` → `trajin <sys>_equil_aligned.nc lastframe` → `<sys>_equilibrated.pdb`.
- Verified with cpptraj V6.4.4 (`module load amber/22`) on a toy ACE-ALA-ALA-NME/OPC system with a 5-frame trajectory where each frame is different: the PDB is byte-identical to frame 5 of the aligned trajectory and differs from frame 1.
- Golden (`tests/run_golden.sh equil`): every requil/equil mdin and the restart chain are identical across the 3 references (including protein_ligand's 500 ps). Accepted differences:
  - stage: `combine_equil.cpptraj` → `process_equil.cpptraj`.
  - monolithic: the processing file and the `cpptraj` line are new.
  - All references: the PDB comes from the `lastframe` pass.
  - protein_ligand: the M5 extras.
- Removed from the M6 list: the barostat comment (fixed), and protein_ligand's middle-frame PDB (replaced by the last frame).

### 2026-12-02: M3.4 prep/make_prep.sh
- Committed M3.3.
- `prep/make_prep.sh [-f] <system.conf> [prep_dir=prep]`: validates the config once, then runs `make_min.sh`, `make_heat.sh` and `make_equil.sh` into `<prep_dir>/{min,heat,equil}`, passing `--force` through. It doesn't write anything if the config is invalid.
- README's `prep/run_prep.sh` (run all prep stages in sequence) is deferred to M5. It needs the restart/topology copies between stage folders, which are also M5 work.
- `tests/run_golden.sh prep`: runs the wrapper once and compares each stage folder with its own fixture. Results match the single-stage runs. The wrapper output is also byte-identical (`--raw`) to running the three generators separately, for all 12 configs.

### 2026-12-02: M3.5 prod/make_prod.sh
- Committed M3.4.
- Decision: only `prod/1` is generated; replicas are made by copying it (legacy INSTRUCTIONS, `cp -r 1 2`). So `prod.mdin`, `run_prod.sh` and `run_prod.slurm` all go in `prod/1`, as in `3-make_md.sh`, and copies carry all three.
- `prod/make_prod.sh [-f] <system.conf> [out_dir=prod/1]`: `prod.mdin` with `nstlim`/`ntpr`/`ntwx` from `PROD_NS`/`PROD_PRINT_PS`/`PROD_WRITE_PS`. The comments are computed from those values; the legacy comment said "250ps write", but 50000 steps = 100 ps/frame = 2500 frames. The barostat comment is fixed. The `prod1..prodN` chain is generated in a loop (`PROD_SEGMENTS`); segments after `PROD_ACTIVE_SEGMENTS` are commented out, and the default (4 segments, 1 enabled) is the legacy behavior. The same chain goes into `run_prod.sh` (local) and `run_prod.slurm` (header from `SCHED_*`).
- `run_prod.slurm` loads its environment (`set -xv`, `source $HOME/.bashrc`, `conda activate amber`) before `set -euo pipefail`, because the workstation's `~/.bashrc` fails under `set -u`. `module load amber/22` was tested under `set -euo pipefail` in a login shell and works, so the local run scripts are unchanged.
- Golden (`tests/run_golden.sh prod`): every file's content is identical across the 3 references, including the protein_ligand 47 h / `0_0_??` header (from config). Accepted file-list differences: the stage scripts had no `run_prod.sh`; the monolithic `run_prod.slurm` was next to `prod/` (the runner assembles that fixture); `process_prod.cpptraj` is M5.
- Decision: `make_filetree.sh` creates only `prod/1`. Pre-created empty `prod/2..N` made the legacy `cp -r 1 2` copy into `prod/2/1/`. The `n_replicas` argument was removed; replicas are made with `cp -r 1 2` after `make_prod.sh`. Tested: filetree → make_prod → `cp -r 1 2; cp -r 1 3` gives three complete replica folders. README's `prod/1..N/` layout line still holds, so it is unchanged.

### 2026-12-02: M4 design + M4.1 lib/tleap.sh, parm/write_build.sh
- Committed M3.5 (1df186a).
- Decisions (Javier), which restructure M3.6/M4 into one parm stage:
  - The tleap build depends on (1) the ligand type, which picks the parametrization protocol, and (2) ion counts from a **test solvation**. One script per ligand type, using Javier's `parm/make_parm_{ncov,cov}.sh` drafts as the template, plus `make_parm_apo.sh`. Each writes `parm/run_parm.sh`: parametrize → test-solvate the full system (same force fields, ligand loads and box as the build) → calculate ions → write and run the build.
  - Salt from the **box volume** tleap reports after `solvateoct`: `N_salt = round(V[Å³] × 1e-27 × SALT_CONC × N_A)`, the same formula as `../calculate_salt.py`. Neutralizing ions come from the net charge.
  - Ligand extraction, capping and `.mc` generation stay manual for now (separate tools later). Javier commits his drafts before M4.4, so git history keeps them.
- `lib/tleap.sh`: `tleap_sources`, `tleap_ligand_loads` (noncovalent frcmod + lib; covalent prepin + `LIGAND_FRCMODS` in order; nothing for apo) and `tleap_load_solvate`, shared by the test solvation and the build.
- `parm/write_build.sh [-f] [--salt N] [--na-neutral N] [--cl-neutral N] <system.conf> [out_dir=parm/tleap]` writes `tleap_build.in`. Ion counts set in the config override the options (legacy systems, manual values); with neither, it stops with an error. A negative charge is neutralized with Na+ and a positive one with Cl-. It doesn't overwrite an existing `tleap_build.in` without `--force`.
- New config keys: `SALT_CONC=0.150` (defaults.conf) and `PDB` (derived default `<SYSTEM_NAME>.pdb`).
- Golden (`tests/run_golden.sh build`): the 5 legacy `1-prep/make_prep_*.sh` inputs (monomer, dimer, apo_dimer, customaa monomer/dimer) are identical. protein_ligand differs only by the accepted `check pdb` line (noncovalent) and missing `quit` (covalent).
- Real tleap (amber/22) on a toy ACE-ALA-GLU-ALA-NME peptide: the generated build runs with 0 errors and writes `toy_solvated.{lib,prmtop,inpcrd,pdb}`.

### 2026-12-02: M4.2 test solvation + parm/calc_ions.sh
- Committed M4.1 (6858568).
- `lib/tleap.sh`: new `tleap_solvate_test`, which writes the whole test solvation input: the same sources, ligand loads, `loadpdb` and `solvateoct` as the build, plus `charge`; no ions, nothing saved. It depends only on the config, so `make_parm_*.sh` (M4.3+) write it at generation time.
- `parm/calc_ions.sh <system.conf> <tleap output|leap.log>` reads the **last** `Total unperturbed charge:` and `Volume: … A^3` lines (leap.log is appended to on every run). Results:
  - `N_salt = round(V × 1e-27 × SALT_CONC × N_A)`.
  - Neutralizing ions from the rounded charge: Na+ for q < 0, Cl- for q > 0.
  - stderr: the volume, charge and counts; also the config's ion keys if set, since write_build.sh uses those instead.
  - stdout: the `write_build.sh` options: `ions=$(parm/calc_ions.sh conf out); parm/write_build.sh $ions conf`.
  - It stops with an error if either line is missing.
- Real tleap (amber/22) on the toy peptide: test solvation → V = 42632.229 Å³, q = −1 → 4 salt pairs + 1 Na+. Fed into write_build, the build runs with 0 errors and places 9 ions.
- Hand-written logs: V = 575,700 Å³, q = −4 → 52 + 4 Na+; q = −3.9999 → 4 Na+; q = +2.0001 → 2 Cl-; SALT_CONC = 0.100 → 35. Before rounding, the counts match the `../calculate_salt.py` formula (52.0042, 3.8511). The script itself can't run here: no scipy in the default python3.

### 2026-12-02: M4.3 parm/make_parm_apo.sh
- Committed M4.2 (7e1c44c).
- `parm/make_parm_apo.sh [-f] <system.conf> [parm_dir=parm]`, run from the model directory:
  - Checks that `LIGAND_MODE=none` and that `PDB` is a file in the model directory.
  - Copies the PDB into `parm/tleap/` (tleap loads it there, as in legacy) and writes `parm/tleap/tleap_solvate_test.in` and `parm/run_parm.sh`.
  - Skips if `parm/tleap` is not empty, unless `--force`.
- Generated `run_parm.sh`, which works in `parm/tleap`:
  - PART 1: test solvation → `calc_ions.sh`.
  - PART 4: `write_build.sh --force $ions` → tleap build.
  - Each tleap output is checked for `Errors = 0;`, since tleap exits 0 even on errors.
  - The amber_md scripts and the config are called by absolute paths taken at generation time.
- Toy peptide (filetree-built model folder, scratchpad): run_parm.sh writes `toy_solvated.{lib,prmtop,inpcrd,pdb}` with 0 errors and prints the counts. The rerun skips, the wrong `LIGAND_MODE` stops with an error, and so does a missing PDB.
- Finding: default `module load amber` = amber/26, whose `solvateoct` box differs from amber/22's (see Open decisions).

### 2026-12-02: M4.4 parm/make_parm_ncov.sh
- Committed M4.3 (016ca7f). Javier's drafts of `parm/make_parm_{cov,ncov}.sh` are in history (9f8e935).
- `lib/tleap.sh`: new pieces shared by the `make_parm_*.sh` scripts:
  - `parm_check_file`: a config key must name a file in the model directory.
  - `parm_write_tleap`: copies the PDB and writes the test solvation input.
  - `run_parm_header`: start of `run_parm.sh` (environment, paths, `check_tleap`); `run_parm.sh` now starts in `parm/`.
  - `run_parm_build`: PART 1 + 4, in `parm/tleap`.
- `make_parm_apo.sh` now uses these. Its `run_parm.sh` gains a `cd tleap` before PART 1; otherwise the same.
- New config keys:
  - `LIGAND_CHARGE=0` (defaults.conf; antechamber `-nc`).
  - `LIGAND_PDB`, derived: `<LIG>.pdb` for noncovalent, `<LIG>_capped.pdb` for covalent.
- `parm/make_parm_ncov.sh [-f] <system.conf> [parm_dir=parm]` replaces Javier's draft and keeps its PART 1–4 structure. It writes:
  - `antechamber/run_antechamber.sh`: antechamber `-c bcc -s 0 -nc $LIGAND_CHARGE -rn $LIG -at $FF_LIGAND` → mol2; parmchk2 → frcmod.
  - `antechamber/tleap_lib.in`: ligand `.lib`.
  - The PDB copies and `run_parm.sh`, which runs: PART 2 → PART 3 (frcmod + lib copied to `parm/tleap`) → PART 1 → PART 4.
- Content follows legacy `1-make_parm.sh`, where it differs from the draft: `-rn`/`-at`, the parmchk2 echo, and `check` + `.inpcrd` in the lib input. File names follow the draft.
- Golden (`tests/run_golden.sh parm_ncov`): identical to the legacy `antechamber/run_parm.sh` and `tleap/parm_tleap.in`. Raw diff: only the legacy `wait`.
- Real run (amber/22, scratchpad): toy peptide + efavirenz (AmberTools `test/antechamber/sustiva`, renamed LIG, shifted 15 Å).
  - antechamber/sqm AM1-BCC (8 s) → parmchk2 → lib → test solvation (V = 58,160 Å³, q = −1.002: the AM1-BCC sum isn't an exact integer, and rounding handles it) → 5 pairs + 1 Na+ → build.
  - All tleap runs had 0 errors.
- Same as legacy: `run_antechamber.sh` doesn't stop when antechamber fails. A failure is caught at the next step, because `tleap_lib.in` then fails `check_tleap`.

### 2026-12-02: M4.5 parm/make_parm_cov.sh
- Committed M4.4 (0d7c5af).
- Decisions (Javier):
  - `LIGAND_FRCMODS` default order is **gaff, then ff19SB**; the later file wins for parameters in both.
  - The `_ff19SB.frcmod` comes from `parmchk2 -a Y -p parm19.dat` (new key `LIGAND_PARMCHK_PARM`, default `parm19.dat`; legacy used `parm10.dat`).
  - DU atoms: new key `LIGAND_DU_TYPE`. If it's set, DU is replaced in the atom-type column only; if not, `run_antechamber.sh` stops and lists the DU atoms.
- Covalent file names now come from the prefix of `LIGAND_PDB` (default `<LIG>_capped.pdb`): `LIGAND_MC`, `LIGAND_PREPIN` and `LIGAND_FRCMODS` (`lib/common.sh`). The residue name stays `LIGAND_NAME`.
- `tests/configs/protein_ligand/covalent.conf` sets its legacy `LIGAND_FRCMODS` order and `parm10.dat`.
- `parm/make_parm_cov.sh [-f] <system.conf> [parm_dir=parm]`:
  - If `LIGAND_MC` is missing, it writes the legacy `.mc` template to the model directory and stops, asking for the OMIT_NAME cap atoms to be edited.
  - Otherwise it writes `antechamber/run_antechamber.sh`, which runs with `set -euo pipefail`: CONECT strip → `antechamber -at amber -rn $LIG -nc $LIGAND_CHARGE -c bcc` → DU check/fix (`<prefix>_<type>.ac`) → prepgen → parmchk2 gaff + `-a Y -p $LIGAND_PARMCHK_PARM`.
  - `run_parm.sh` runs: PART 2 → PART 3 (prepin + frcmods copied to `tleap/`) → shared PART 1 + 4.
  - It stops if `LIGAND_PREPIN`/`LIGAND_FRCMODS` aren't the files it generates.
- Golden (`tests/run_golden.sh parm_cov`): the `.mc` template is identical to legacy `LIG_capped.mc`. In `run_antechamber.sh`, the antechamber/prepgen/parmchk2 commands are identical to legacy `run_parm.sh`. Accepted differences: `module load` and the `cp` lines moved to `run_parm.sh`; DU grep → check/fix; echo lines.
- Real test (amber/22, scratchpad; inputs copied read-only from Javier's tutorial `learning/tutorials/nirm-parm-amber/mpro_nirm/nirm_capped_ff19SB`, nirmatrelvir 4WI on MPro Cys145, 306 residues). The full `run_parm.sh` took 6 min 47 s.
  - `.ac`, `_N2.ac` (N5: DU → N2), `.prepin`, `_gaff.frcmod` and `_ff19SB.frcmod` are **byte-identical** to the tutorial's.
  - The test solvation volume (567,531.587 Å³) is identical to the tutorial's leap.log, with net charge −4 → **51** pairs + 4 Na+. The tutorial had 53 pairs hand-entered; 51.27 before rounding.
  - With the tutorial's choices (ff19SB → gaff order, 53/53/4, unit `pdb`), the build prmtop is identical to the tutorial's `mpro_nirm_solvated.prmtop` apart from `%VERSION` (65,847 atoms).
  - Without `LIGAND_DU_TYPE`, `run_antechamber.sh` stops listing N5.
- Note: `data/mpro/.../mpro_nirm_monomer/nrm_145` (residue NRM, caps C27…/N7…) is a different preparation from the tutorial's, and its `.mc` isn't on disk.

### 2026-12-02: AMBER version pinned to amber/22
- Committed M4.5 (aecfa76).
- Decision (Javier): `LOCAL_ENV_SETUP="module load amber/22"` in defaults.conf. The unversioned `module load amber` loads amber/26 here, whose `solvateoct` builds a ~15% smaller box for the same input (toy peptide: 36,422 vs 42,632 Å³; scale factor 1.046 vs 1.202 for the diagonal cut). The force field files are identical. With 22, new systems' boxes and ion counts are comparable with existing ones; the nirm tutorial reproduces byte-for-byte with 22.
- `tests/golden_diff.sh` compares `module load amber/<version>` in run scripts as `module load amber`; the legacy fixtures load the default version. All golden results are unchanged.
- `SLURM_ENV_SETUP` (Delta: `conda activate amber`) is unchanged.

### 2026-12-02: M5 design + M5.1 relative-path hand-off
- Committed: AMBER pin (3f87af2).
- M5 decisions (Javier):
  - **No copies between stages** (prmtop/nc/rst can be large). Each stage reads files where they live, as `prep/make-mdin-peptide-full-main.sh` intended.
  - Every stage writes its own `process_<stage>.cpptraj` (min, heat, equil, prod), and its run script runs it at the end. The content starts from `prep/analyze_prep.sh`, and each stage gets its own specification.
  - The equil snapshot comes from cpptraj only.
  - `make_md.sh <structure.pdb> <system.conf> [model_dir]` makes the tree + all inputs.
- `lib/common.sh`:
  - New derived `TOPOLOGY=../../parm/tleap/<sys>_solvated`, relative to any stage folder; every stage folder is two levels down.
  - `pmemd_line`: `-p $TOPOLOGY.prmtop`; `solvated` starts from `$TOPOLOGY.inpcrd`; `prev` may carry a folder (`../min/min5` → `../min/<sys>_min5.rst`).
- Generators: rheat starts from `../min/<sys>_min5.rst`, requil from `../heat/<sys>_heat.rst`, prod1 from `../../prep/equil/<sys>_equil.rst`. `process_equil.cpptraj` reads `parm $TOPOLOGY.prmtop`.
- `run_min.sh` ends with the legacy ambpdb `<sys>_minimized.pdb` snapshot.
- `tests/golden_diff.sh`: in `.sh/.slurm/.cpptraj`, relative folders in front of file names are dropped before comparing. Golden results are unchanged, except min (the new snapshot line, accepted; documented in `run_golden.sh`).
- Check on real outputs (nirm monomer, linked read-only into a scratch model layout): every `-p/-c/-ref` file of the generated run scripts resolves. The generated ambpdb line writes `mpro_nirm_monomer_minimized.pdb` (51,981 atoms).

### 2026-12-02: M5.2 per-stage processing (process_<stage>.cpptraj)
- Committed M5.1 (dcd6d26).
- Dataset names checked with cpptraj (amber/22) on real mdout files:
  - Minimization gives `EPtot GMAX RMS` (+ energy terms). There is no `ENERGY` set, as the draft assumed.
  - MD gives `Etot EPtot EKtot TEMP PRESS` (+ `Density VOLUME` only for NPT). The name is `TEMP`, not `TEMP(K)`.
  - Heating is NVT, so PRESS is 0 and there is no Density.
- Specifications (Javier), starting from `prep/analyze_prep.sh`:
  - **min:** `dat/minN_energy.dat` per round (EPtot, GMAX, RMS); snapshot from ambpdb (M5.1).
  - **heat:** `dat/<sys>_{rheat,heat}_temp.dat` (TEMP), `_energy.dat` (Etot, EPtot, EKtot); `<sys>_heat_aligned.nc` (autoimage, fit FIT_MASK); `<sys>_heated.pdb` = last frame (cpptraj, replacing the legacy ambpdb).
  - **equil:** `dat/<sys>_{requil,equil}_{temp,press,dens,energy}.dat`; heavy-atom RMSD over equil vs its first frame, `dat/<sys>_rmsd_equil.dat` (new derived `RMSD_MASK=PROTEIN_MASK&!@H=`); aligned trajectory + `<sys>_equilibrated.pdb`, as before.
  - **prod:** per active segment `dat/<sys>_prodN_{temp,press,dens,energy}.dat`; the legacy aligned trajectory over the active segments, every `PROD_PROCESS_STRIDE` (new key, 10) frames, plus the heavy-atom RMSD. It runs at the end of `run_prod.sh` and `run_prod.slurm`.
- Each run script ends with `mkdir -p dat` and `cpptraj -i process_<stage>.cpptraj`. The legacy `# Run analysis script …` comments are kept as section comments.
- New `lib/process.sh` (`cpptraj_readdata`, `cpptraj_writedata`, `cpptraj_align`, `cpptraj_lastframe`) is shared by the four generators.
- Draft fixes:
  - `mkdir` moved to the run script.
  - Dataset names follow cpptraj.
  - No trailing `run` for min (no trajectory: cpptraj only warns).
  - The equil RMSD uses the unrestrained equil run.
- Tests on Javier's real nirm monomer outputs (linked read-only into a scratch model folder, amber/22):
  - min, heat and equil processing: exit 0, no errors, all `dat/` files written.
  - Values: rheat 0 → 311 K; heat ends at 310 K; equil density 1.028 g/cc; equil heavy-atom RMSD up to 1.27 Å.
  - `heated.pdb` / `equilibrated.pdb` have one frame each (51,981 atoms).
  - prod with 2 active segments (2 × 2,501 frames) → 500-frame aligned trajectory in 14 s; mean T 310.0 K; heavy-atom RMSD mean 4.2 Å, last 7.4 Å.
- Golden: new processing lines are accepted differences (documented in `run_golden.sh`). In the legacy protein_ligand `process_prod.cpptraj`, every line is unchanged. build/parm modes and `check_configs.sh` are unchanged.

### 2026-12-02: M5.3 run_prep.sh, make_md.sh, system/ test system
- Committed M5.2 (a1b2c55).
- `prep/make_prep.sh` also writes `prep/run_prep.sh`: min → heat → equil in order (`set -euo pipefail`). Each stage can still be run on its own.
- New `make_md.sh [-f|--force] <structure.pdb> <system.conf> [model_dir]`, generation only:
  - It validates the config and checks that the pdb name matches `PDB` before creating anything.
  - It runs `make_filetree.sh`, then copies `LIGAND_PDB` (covalent: also `LIGAND_MC`) from the pdb's folder into the model folder, never overwriting.
  - It then runs `make_parm_{apo,ncov,cov}.sh` (from `LIGAND_MODE`), `make_prep.sh` and `make_prod.sh`, passing `--force` through.
- New `system/` folder (Javier): a shared test system run through the whole pipeline. It's MPro monomer + nirmatrelvir covalently bound to Cys145, NRM, copied read-only from `data/mpro/.../mpro_nirm_monomer`:
  - Inputs: `mpro_nirm_monomer.pdb`, `nrm_145.pdb`, and `reference/nrm_145/` (prepin + frcmods).
  - `nrm_145.mc` was reconstructed from the CONECT caps: OMIT ACE C27 O6 C28 H39-41 and NME N7 H38 C29 H42-44.
  - `mpro_nirm_monomer.conf` uses short test lengths: heat/equil 2 ps, prod 1 ns, `PROD_WRITE_PS=10`.
  - Also a README and a `.gitignore` for the generated model folder.
- Toy peptide end-to-end (scratch, `BOX_PAD=20`; with 10 Å, pmemd.cuda refused the 38 Å box, ≤ 2 hash cells): make_md → parm → prep → prod ran with exit 0, and every `dat/` series and aligned trajectory was written.
- system/ parm results:
  - antechamber leaves the thioimidate N (C5=N2-H, from Cys addition to the nitrile) as DU. Javier chose `LIGAND_DU_TYPE=N`, the reference type.
  - The regenerated `nrm_145.prepin` is byte-identical to the reference, which confirms the `.mc`.
  - The gaff frcmod equals `.frcmod2` apart from line order and the `CT-N-C-O` improper (1.1 vs 10.5; parmchk2 version).
  - Test solvation: V = 583,093 Å³, q = −4 → 53 Na+/Cl- + 4 Na+ (legacy 52 + 4). Build `Errors = 0`.
- **Fix (Javier: option A):** parmchk2 `-a Y -p parm19.dat` (parm10.dat gives the same) writes 9 zero terms marked `ATTN, need revision`, e.g. the CM-S bond. Loaded after the gaff frcmod, these zeros replaced gaff's values, so in the prmtop the SG–C5 bond was 0.00.
  - `run_antechamber.sh` now drops those lines from `<prefix>_ff19SB.frcmod` (`sed -i '/ATTN, need revision/d'`), which reproduces the reference `.frcmod1`. The original parametrization had done the same.
  - The test system's existing frcmod was fixed in place and the build rerun, without rerunning antechamber. SG–C5 is now 249.8 kcal/mol/Å², 1.781 Å.
- Golden: `parm_cov` gets one new accepted line (the sed), documented in `run_golden.sh`. The parm_cov/build/prep exit codes are unchanged from HEAD; parm_ncov and `check_configs.sh` pass.
- Committed the above (c47ff7b).
- system/ prep, first chain (GPU 1, 1 min 48 s, exit 0):
  - min: EPtot drops in every round, from −176,080 (min1 start) to −290,190 (min5 end), final GMAX 2.5; min4 ran (ligand).
  - rheat: 0 → 311 K.
  - equil: T 310.7 K; density 0.971 → 0.998 g/cc and pressure −337 bar, still settling after 2 + 2 ps; heavy-atom RMSD up to 0.73 Å.
- **Heat fix (Javier):** `heat.mdin` used `ntx=1, tempi=TEMP`. It read only the rheat coordinates and drew new velocities, giving 452.7 K at step 0, back to 309 K by 0.2 ps.
  - It now uses `irest=1, ntx=5` and continues rheat's coordinates and velocities. The `tempi` line is kept, with a note that it is ignored.
  - Rerun side by side (`prep/heat_ntx5`): no step-0 frame, and the time continues from rheat (2.2–4.0 ps). First frame 309.7 K; mean 309.9 K vs 323.5 K before.
  - requil, equil and prod already read velocities (`ntx=5, irest=0`). Whether they should use `irest=1` is still on the M6 list.
  - The heat golden now differs by `irest=1/ntx=5`, an accepted difference documented in `run_golden.sh`.
  - `prep/heat_ntx5` replaced `prep/heat` in the test system, and equil and prod are being rerun on the new chain. The first production run, on the old chain, was stopped.
- Committed the heat change (f7d19c8).
- **New `analyze_md.py`** (Javier: plots only, in the matplotlib style of the mpro-analysis utils):
  - For each stage folder given (default `.`), it plots every `dat/*.dat` to `dat/<same name>.png`.
  - One stacked subplot per column against the first column (Nstep → Step, Time (ps), Frame), with units by cpptraj set name.
  - Needs numpy + matplotlib only. It works with the amber/22 miniconda python (matplotlib 3.5.2) and with mdaenv.
- The local `run_min/heat/equil/prod.sh` end with `$PLOT_PYTHON <repo>/analyze_md.py` after the processing (`plot_line` in `lib/process.sh`). `run_prod.slurm` has no plot call, because the repo path is local.
  - New key `PLOT_PYTHON='$AMBERHOME/miniconda/bin/python'` in `defaults.conf`.
  - New accepted golden difference, documented in `run_golden.sh`. `check_configs.sh` passes.
- Tested on the system/ min, heat and equil `dat/` files: 18 plots. The generated line also runs under `set -euo pipefail` after `module load amber/22`.
- Committed analyze_md.py (6e53f3d).
- **system/ end to end, new chain** (heat with `irest=1`):
  - equil: T 310.6 K; density 0.969 → 0.998 g/cc; heavy-atom RMSD up to 0.69 Å.
  - prod (1 ns NPT, exit 0, 56 min):
    - T 311.2 K mean.
    - Density 0.998 → 1.027–1.030 g/cc from 200 ps on.
    - Pressure −393 → ~0 bar (mean −44).
    - Heavy-atom RMSD 1.2–1.7 Å, last 1.49 Å.
    - `prod_aligned.nc` has 10 frames (100 frames, stride 10).
  - Plots: `analyze_md.py` was run by hand on equil and prod/1, which were generated before the hook; 14 plots.
- **GPU numbering:** CUDA orders devices fastest-first, so `CUDA_VISIBLE_DEVICES=1` selected the **T1000**, not the RTX 6000 Ada (`nvidia-smi` index 1). Every pmemd.cuda run so far in M5.3 ran on the T1000 (25–28 ns/day). With `CUDA_DEVICE_ORDER=PCI_BUS_ID` the indices match `nvidia-smi`.
- **Benchmarks** for this system (67,683 atoms), RTX 6000 Ada (`system/mpro_nirm_monomer/bench`, not committed):

  | engine | setup | ns/day |
  |---|---|---|
  | pmemd.cuda | NPT (Berendsen) | 285.8 |
  | pmemd.cuda | NVT | 386.8 |
  | OpenMM 8.1.2 (QMMM env) | NPT (MC barostat) | 380.1 |
  | OpenMM 8.1.2 | NVT | 480.0 |
  | OpenMM 8.1.2 | NPT, HMR 4 fs | 711.2 |
  | OpenMM 8.1.2 | NVT, HMR 4 fs | 889.8 |
  | pmemd.cuda | T1000, NPT | 28.1 |
  | pmemd.MPI | 64 cores, NPT | 12.7 |

  - cuPotential (`nv-openmm-plugin` 0.3.5) needs OpenMM 8.4 and CUDA 13.4 (driver R615, or `cuda-compat-13-4` on R580). Not installed; moved to Later.
- **New M6 candidates:**
  - `CUDA_DEVICE_ORDER=PCI_BUS_ID` in `LOCAL_ENV_SETUP`.
  - Monte Carlo barostat (`barostat=2`).
  - HMR with a 4 fs step.
  - `irest=1` for equil and prod (already listed).

### 2026-12-03: finishing the refactor (plan: M6.1, M6.2, M7, then the M5.4 README)
- Agreed (Javier):
  - M6 covers two fixes: GPU numbering and `irest=1` for equil/prod. The Monte Carlo barostat, HMR/4 fs, equil length and cuPotential are deferred.
  - M7 moves the legacy code into `legacy/` (`git mv`, nothing deleted).
  - Tests stay as the legacy golden comparison, with documented accepted differences.
  - No reruns of `system/` unless absolutely necessary; a new test case comes later.
  - **Later, important:** re-evaluate how the outputs are organized: the processed trajectories, and the data each step writes (min, heat, equil, prod).
- **M6.1 GPU numbering:** `LOCAL_ENV_SETUP` (`config/defaults.conf`) now also does `export CUDA_DEVICE_ORDER=PCI_BUS_ID`, so `CUDA_VISIBLE_DEVICES` uses the `nvidia-smi` indices. CUDA's default is fastest-first, which made index 1 the T1000.
  - It is written into every local run script: run_parm, run_min, run_heat, run_equil, run_prod. `run_prod.slurm` is unchanged, since Delta assigns the GPU.
  - Checked with no MD run: a scratch `make_md.sh` generation has the line in all 5 local scripts and not in the slurm script. A CUDA driver query with `CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1` sees one device, the RTX 6000 Ada.
  - Golden: the extra line is an accepted difference (`run_golden.sh` header). Exit codes are unchanged (parm_ncov 0, the others 1 with only documented differences), and `check_configs.sh` passes.
- Committed M6.1 (d626761). Javier: the barostat stays Berendsen (no Monte Carlo), and HMR is not wanted; ask before implementing any technical suggestion.
- **M6.2 `irest=1` for equil and prod:** `requil.mdin`, `equil.mdin` (`prep/make_equil.sh`) and `prod.mdin` (`prod/make_prod.sh`, shared by every segment) now use `irest=1` with `ntx=5`. They continue the previous run's velocities and clock, as heat already does.
  - Before, `irest=0` read the same velocities but restarted the clock at 0 and printed a step-0 report.
  - Javier's comment lines are kept, with the reason appended; the header comments are updated.
  - Checked with no MD run (scratch `make_md.sh --force`): requil, equil and prod have `irest=1, ntx=5`. Every `-c` file is an MD restart with velocities: heat.rst → requil, requil.rst → equil, equil.rst → prod1, prodN-1.rst → prodN. min and rheat are unchanged.
  - The existing `system/` outputs were made with `irest=0` and were not rerun. The run behaviour (no step-0 frame, continuous time) will be checked on the next test case.
  - Golden: `irest=1` in equil/prod is an accepted difference (`run_golden.sh` header). Exit codes are unchanged, and `check_configs.sh` passes.
- Committed M6.2 (4a9f484).
- **M7 legacy code moved to `legacy/`** (`git mv`, history kept, nothing edited or deleted):
  - `old_md_scripts/` → `legacy/old_md_scripts/`
  - `prep/{make-mdin-peptide-full-main.sh,make_prod.sh,analyze_prep.sh}` → `legacy/prep/`
  - `parm/solvate-pdb.sh` → `legacy/parm/`
  - `prod/old_cpptraj_scripts/` → `legacy/prod/`
  - `INSTRUCTIONS.md`, `calculate_steps.py` → `legacy/`
  - `prep/run_gamd_test.sh` stays, for the later GaMD workflow.
  - New `legacy/README.md`: what each file was and what replaced it.
- Paths updated:
  - `tests/make_fixtures.sh` (`legacy=$repo/legacy/old_md_scripts`, plus the monolithic generator path).
  - Path mentions in comments: `lib/common.sh`, `config/defaults.conf`, `tests/configs/*/*.conf`.
- Checks:
  - Golden output for every mode is identical before and after the move, apart from temporary folder names, with the same exit codes. `check_configs.sh` passes.
  - `tests/make_fixtures.sh`, run in a scratch copy of the repo with `tests/fixtures` removed, regenerates fixtures identical to `tests/fixtures/` (`diff -r`).
  - `make_md.sh` still generates every stage in a fresh scratch model folder.
- **Later (Javier, important, after the refactor):** re-evaluate how the outputs are organized, especially the processed trajectories (`processed/`, the `<sys>_*_aligned.nc` in each stage) and the data each step writes in min, heat, equil and prod (mdout/rst/nc/info, `dat/*.dat` + `.png`, snapshot pdbs).
- Committed M7 (70dd8aa), with the project `CLAUDE.md` path line updated to `legacy/old_md_scripts`.
- **Fix: `config/example.conf` ion counts.** It still set `NA_SALT=52 CL_SALT=52 NA_NEUTRAL=4` uncommented, as "required". Values set in a config override the ions calculated from the test solvation, so a config copied from the example would silently get the legacy 52 + 4.
  - They are now commented out, documented as optional overrides of the calculation (`parm/calc_ions.sh`), and `CL_NEUTRAL` was added.
  - Checked: a config copied from the example (with `LIGAND_MODE=none`) generates every stage with `make_md.sh`, and its `run_parm.sh` passes the calculated ions to `write_build.sh`. `check_configs.sh` passes; the test configs are unaffected.
- **M5.4 README:**
  - New "Setup" section: requirements, cloning, and using the repository from a separate project directory of pdbs + configurations, with a `make_md.sh` example.
  - "Repository Structure" shows the real tree; the planned tools are listed separately.
  - "Output layout" shows the per-stage outputs (`dat/`, snapshots, aligned trajectories, `prod/1` replicas) and notes that files are read in place.
  - "Workflow" Part 1 has the actual commands and checks; notes cover GPU selection and the benchmark, plus the output-organization to-do.
  - Part 2 points to the per-stage processing.
  - Javier's wording is kept, with grammar, capitalization and markdown syntax corrected.
- With M5.4, the refactor plan (M0-M7) is complete. Next: Javier's new test case, then the Later list (output organization first).

### 2026-12-03: plots in their own directory
- Committed M5.4 (0985a56) and pushed to origin.
- Javier: each stage's `.dat` files stay in `<stage>/dat/`, and the plots go to a separate `<stage>/plots/`.
  - `analyze_md.py` now writes `<stage>/plots/<name>.png`, creating `plots/`. This applies to min, heat, equil and prod/N, since the same script serves every stage.
  - Updated: the run-script comments (`make_min/heat/equil/prod.sh`), `lib/process.sh`, the `run_golden.sh` header and the README (text and output layout).
- Checked without running MD: re-plotting the existing `system/` data gave plots in `plots/` matching the `.dat` count in each stage (min 5, heat 4, equil 9, prod/1 5). Golden exit codes are unchanged.
- Committed the plots directory change (f5e949a).

### 2026-12-03: trajectory processing into processed/ (from the old cpptraj scripts)
- Javier reviewed `legacy/prod/old_cpptraj_scripts` and chose what to fold into `process_equil`/`process_prod`:
  - dry trajectory + prmtop (`combine_prod.sh`), RMSF (`calc_rmsf_all.cpptraj`), and first/average/multi-frame dry pdbs (`cpptraj_process_replicas.sh`, `cpptraj_get_average_dimer.in`, `get_dry_pdb_from_prod.cpptraj`) for prod;
  - a dry trajectory + dry equilibrated pdb (`cpptraj_pdb_from_equil.sh`) for equil.
  - Every trajectory is autoimaged and fitted to its first frame.
  - Not included: ligand stripping (WISP input) and clustering.
- Layout (Javier):
  - In `model/processed/`: `pdb/`, `trajectories/` (solvated and dry), `dat/rmsd/`, `dat/rmsf/`, plus `plots/rmsd/`, `plots/rmsf/` and `<sys>_dry.prmtop` (one shared dry topology).
  - Thermo series stay in each stage's `dat/`.
  - Heat and min are unchanged.
  - The solvated `equilibrated.pdb` moved to `processed/pdb/`.
- New keys:
  - `EQUIL_PROCESS_STRIDE=2` (Javier: equil every 2nd frame, prod every 10th; frame resolution matters).
  - `PDB_FRAME_STRIDE=100` and `STRIP_MASK=':WAT,Na+,Cl-'` (`config/defaults.conf`).
  - Derived in `lib/common.sh`: `RMSF_MASK` (protein `@C,CA,N`), `PROCESSED=../../processed`, `DRY_PRMTOP`.
- Replicas are named `<sys>_rep<N>_...`. N is the `prod/N` folder name. `run_prod.sh`/`run_prod.slurm` pass it as `set REP = N` in front of `process_prod.cpptraj`, so copied replicas need no edits. Checked: cpptraj substitutes `$REP` inside file names (`$REP_prod` → `1_prod`).
- `lib/process.sh` adds:
  - `cpptraj_process`: autoimage, RMSD, fit first, optional RMSF, `outtraj` solvated, strip + parmout, optional average, dry trajout;
  - `cpptraj_dry_parm` and `cpptraj_dry_frames`: dry pdbs read with the `[dry]` topology. The trajout needs `parm [dry]` too; without it cpptraj silently writes nothing ("NO ACTIVE OUTPUT TRAJECTORIES").
  - `processed_dirs`, and a `plot_line` that takes folders.
- `analyze_md.py` plots `dat/**/*.dat` into the matching `plots/` subfolder, and gains a `Residue` x-axis and an RMSF label. The run scripts call it on `.` and `../../processed`.
- Checked by running only the processing (no MD) on the existing `system/` outputs, after `make_md.sh --force`:
  - exit 0, no errors;
  - trajectories: equil solvated + dry (5 frames), rep1 prod solvated + dry (10 frames);
  - dry prmtop: 4,749 atoms, no water or ions, NRM kept;
  - pdbs: equilibrated (solvated + dry), prod first/last/average dry, multi-model every-100 (1 model: only 10 frames);
  - data: RMSD equil + prod, RMSF for 306 residues, with plots.
- Golden: the new `processed/` products are an accepted difference (`run_golden.sh` header). Exit codes are unchanged, and `check_configs.sh` passes. The README output layout is updated.
- Committed the processing change (4d8c4df). Deleted the superseded outputs in `system/mpro_nirm_monomer` (32 files, git-ignored): the old equil/prod aligned trajectories, the stage-folder `equilibrated.pdb`, the stage `dat/*rmsd*` files and the old `.png` in `dat/`. Heat's outputs are kept.

### 2026-12-03: y-axis ranges for the plots (Javier: options 1 and 2)
- `analyze_md.py --ylim KEY=MIN:MAX` (repeatable) fixes the y range of one quantity by its data set name (TEMP, PRESS, Density, Etot, EPtot, EKtot, GMAX, RMS, rmsd_heavy, rmsf).
  - Either end may be empty (`PRESS=:500`), and the other quantities keep the automatic range.
  - A malformed value stops with a usage message.
- New key `PLOT_YLIM` (`config/defaults.conf`, empty; example in `config/example.conf`), space-separated `KEY=MIN:MAX`. `plot_line` turns each entry into a `--ylim` in the local run scripts.
- Checked: with `PLOT_YLIM='TEMP=300:320 PRESS=-500:500 rmsf=0:4'`, the generated run_min/run_prod lines carry the three `--ylim`, and the re-plotted prod temperature uses 300-320 K. Golden exit codes are unchanged (default empty), and `check_configs.sh` passes. The README notes are updated.

### 2026-12-03: test system moved out of the repository (code and data apart)
- Javier: code and data in separate places. The repository keeps the code only.
- `system/` (inputs + the git-ignored model folder with every run's outputs, 166 MB) was copied to `/net/gpfs-amarolab/jsanlleyhernandez/data/test_md_project/` (= `/data/users/jsanlleyhernandez/data/...`) and checked identical (`diff -r`). Following the storage layout rule ("simulations run in data/, projects symlink the data subfolders they use"), `projects/test_md_project/` holds a README and a link `mpro_nirm_monomer -> ../../data/test_md_project/mpro_nirm_monomer`.
- The inputs were regenerated in the new location (`make_md.sh --force`, no MD), so `run_parm.sh` points to the new config path. My scratch folder `scratch_gen` was deleted before the copy.
- The moved README now describes the new location, how to run with `$AMBER_MD/make_md.sh`, and the `plots/` and `processed/` checks.
- Removed from the repository with `git rm -r system` (history keeps it). The README points to the external worked example.
- README (Javier: reflect the move, especially in Setup): the Setup example now separates the data directory (`data/my_project/`: pdbs, configs, model folders with outputs) from the project directory (`projects/my_project/`: README + symbolic links to the model folders), with the `make_md.sh` and `ln -s` commands; the worked example is described as following that layout; the intro and output layout lines say "data directory"; the `analyze_md.py` line in Repository Structure also mentions `processed/` and `--ylim`.

### 2026-12-03: default model folder name is `pdb/`
- Javier: the model folder is named `pdb` instead of the pdb's name. `make_filetree.sh` and `make_md.sh` default `model_dir` to `pdb` (usage/header text updated); the pdb is still copied in under its own name.
- README Setup: the two-system example passes `model_dir` explicitly (both systems share `data/my_project/`, so the default would put them in the same `pdb/`), and the setup paragraph states the default.
- Test system README (`data/test_md_project/README.md`, outside the repo): the `make_md.sh` command passes `mpro_nirm_monomer`, and the rerun/`--force` note says to keep it.

### 2026-12-03: `network/` removed from the model folder tree
- Javier: network analysis (distance/covariance/MI matrices, WISP) is a separate workflow, so `make_filetree.sh` no longer creates `network/{distmat,covarmat,mimat,wisp}`. Header comments in `make_filetree.sh` and `make_md.sh` and the README output layout updated (`processed/` is now the last entry).

### 2026-12-03: downstream analyses moved to `ANALYSIS_README.md`
- Javier: networks and pocket volumes are separate analyses, written later; the goal of amber_md is to prepare, simulate and process simulations for subsequent analysis.
- New `ANALYSIS_README.md` (planned, not implemented): the processed inputs it starts from, the removed `network/` layout (distmat, covarmat, mimat, wisp + WISP outputs, `run_wisp.py`), and pocket volumes.
- README: the intro states the scope and points to it; Workflow Part 2 step 2 keeps only clustering (MDANCE, `processed/clustered/`) plus a pointer; Repository Structure lists the new file.

### 2026-12-03: production moved into prep/, processed/ split by stage
- Javier: `processed/` holds only the processed trajectories, one folder per stage: `processed/equil` (visualization, quick inspection) and `processed/prod` (visualization and subsequent analysis). Inside each, `rmsd/{dat,plots}` and `rmsf/{dat,plots}`. Production moves into `prep/` (`prep/prod/<N>`).
- Decisions (Javier): 1a, production paths: config paths stay relative to a prep stage folder, and `make_prod.sh` adds the extra `../` to relative `TOPOLOGY`, `PROCESSED` and `DRY_PRMTOP` (absolute paths kept). 2a: `prod/make_prod.sh` → `prep/make_prod.sh`, so the repo keeps mirroring the model folder.
- `lib/process.sh`: `processed_dirs <stage>` makes `processed/<stage>/{trajectories,pdb,rmsd/dat,rmsf/dat}`.
- `make_equil.sh`: writes to `processed/equil/` and adds a backbone RMSF (`RMSF_MASK`, `rmsf/dat/<system>_equil_rmsf.dat`). `make_prod.sh`: writes to `processed/prod/`, default out dir `prep/prod/1`, restart `../../equil/equil`.
- The dry topology stays at `processed/<system>_dry.prmtop` (shared by both stages); `processed/clustered/` is unchanged.
- `analyze_md.py` logic unchanged (`<dir>/dat` → `<dir>/plots`); the run scripts pass `processed/<stage>/rmsd` and `processed/<stage>/rmsf`. Docstrings, `make_md.sh`, `make_filetree.sh` (`prep/prod/1`), `lib/common.sh`, `config/defaults.conf`, `tests/run_golden.sh` (generator path, accepted-differences notes), README (structure, output layout, workflow), `ANALYSIS_README.md` (input paths) and the test system README updated.
- Checked: golden runs differ from the baseline only in folder names (stripped by `golden_diff.sh`), the plot lines and the new equil `atomicfluct` line; `check_configs.sh` passes. A full `make_md.sh` generation of the test system in a scratch folder writes `prep/prod/1` with paths that resolve (`../../../parm/tleap`, `../../equil`, `../../../processed/prod`), and `analyze_md.py` writes `processed/prod/{rmsd,rmsf}/plots` from the existing test data. Nothing was run with AMBER.
- The test system outputs (`data/test_md_project/mpro_nirm_monomer`) are still in the old layout.

### 2026-12-03: clustering moved to `ANALYSIS_README.md`
- Javier: clustering (MDANCE) is also part of the separate analysis code, refactored next. `make_filetree.sh` no longer creates `processed/clustered/` (it creates `processed/`; the run scripts make `equil/` and `prod/`). README: `clustered/` removed from the output layout, Workflow Part 2 step 2 removed (clustering joins the pointer to `ANALYSIS_README.md`), the intro and Repository Structure list clustering among the separate analyses. `ANALYSIS_README.md`: new Clustering (MDANCE) section with the old `processed/clustered/{kmeans,mdance-nani}` layout.
- README Workflow (Javier): Part 2 removed (its only step pointed to a `process_prod.sh` that doesn't exist); Part 1 gains step 7, checking the processed trajectories in `processed/{equil,prod}`, followed by the pointer to `ANALYSIS_README.md`. The "To do: re-evaluate how the outputs are organized" note is removed (done by this reorganization).

### 2026-12-03: `run_parm.sh` reports its errors (screen + `parm/error.log`)
- Javier: `run_parm.sh` exited without saying why when a step (usually tleap) failed. `run_parm_header` in `lib/tleap.sh` now writes:
  - `set -Eeuo pipefail` and an `ERR` trap that prints the failing command, its line and exit status;
  - all stderr sent to the screen and to `parm/error.log` (`exec 2> >(tee ...)`). The log starts fresh on each run (Javier's choice) and is deleted when the run reaches `Done!` (Javier's choice);
  - `check_tleap` prints tleap's error lines (`Error`/`FATAL` with context) and its `Errors = ` summary line, not only "see <file>".
- Existing model folders keep their old `run_parm.sh` until regenerated (`make_md.sh --force ...` or `parm/make_parm_<mode>.sh --force`).
- Not changed yet: the other run scripts (`run_prep.sh`, `run_min.sh`, ..., `run_prod.sh`) still exit silently; same pattern could move into a shared helper (to discuss).

### 2026-12-03: model folder defaults to `md/`
- Javier: the files `make_md.sh` creates go under a folder named `md`, not one named after the model (pdb) file. `make_filetree.sh` and `make_md.sh` default `model_dir` to `md` (was `pdb`, before that the pdb name); an explicit `model_dir` still names it. Header and usage comments updated, and the `parm_dir` comments of `parm/make_parm_{apo,ncov,cov}.sh` say the model directory is `md/` by default (no code change there: they write relative to the model directory).
- README: the Setup note and the output layout root (`md/`) updated.

### 2026-12-03: run scripts no longer close the terminal
- Javier: the terminal closed when a run script finished. Cause: the scripts were sourced (`. run_parm.sh`, `. run_prep.sh` in the shell history), so their `set -euo pipefail`, `exit`, `cd`, `ERR` trap and `exec 2> >(tee ...)` acted on the terminal's own shell: a failure closed it at once, and after a run the shell kept `set -e`/`-u`, so the next failing command closed it. Sourced, `$0` is also `bash`, so run_parm.sh's `cd "$(dirname "$0")"` did not reach `parm/`.
- Fix (Javier: the terminal must stay open however the scripts are started): `source_guard` in `lib/common.sh` writes, right after the shebang of every local run script (run_parm, run_prep, run_min/heat/equil, run_prod), an `if (return 0 2>/dev/null)` block that, when sourced, runs the file as `bash "${BASH_SOURCE[0]}" "$@"` and returns its exit status. Run with `./` or `bash`, nothing changes. Not in `run_prod.slurm` (sbatch) or `run_antechamber.sh` (called with bash by run_parm).
- Checked, with stub tleap/pmemd.cuda/cpptraj/ambpdb (nothing simulated), on a scratch generation of the apo test system: sourcing each run script leaves the calling shell alive, in its own directory, with errexit/nounset off and stderr not redirected; run_parm.sh writes `parm/error.log`; a copy without the guard kills the calling shell. Golden exit codes unchanged (guard lines documented as accepted in `run_golden.sh`); `check_configs.sh` passes.
- README notes: how to start the scripts, and tmux / nohup for long stages (no script change).
- Existing model folders (e.g. `projects/test_md_project/md`) keep the old run scripts until regenerated with `make_md.sh --force`.

### 2026-12-03: README Setup: one directory per model
- Pull of the GitHub README edit (af76308): rebased the 5 local commits onto it. Resolving the README conflict with `git checkout --ours` took GitHub's whole file and dropped the local README changes; restored in cef63d2 (pre-rebase README + the GitHub Setup example), checked by diff.
- Javier: each project consists of different models; each model has its own directory with the necessary files, and the scripts are run from it. Setup rewritten accordingly: `projects/my_project/<model>/{<model>.pdb, <model>.conf, ligand files, md/}`, `make_md.sh` run from each model directory (creates `md/`; `model_dir` optional). Removed the data/project symlink split and the stale `data/test_md_project` worked-example pointer (test systems: `projects/test_md_project/`). The GitHub example's mismatched names and cut-off `ln -s` line are gone with it.

### 2026-12-04: preparation on the workstation, production on the cluster
- Javier: run parametrization and preparation (min, heat, equil) on the workstation, where they can be monitored and tested (the full protocol, ~6 min on the RTX 6000 Ada; no shorter profile), and the production replicas on the supercomputer allocation (Delta): copy the whole model folder there, one SLURM job per replica, copy the results back with a generated rsync script.
- New config keys `CLUSTER_HOST` (ssh destination) and `CLUSTER_DIR` (directory that receives the model folder) in `config/defaults.conf` (empty) and `config/example.conf` (commented examples).
- New generator `make_cluster.sh`, called by `make_md.sh` after `prep/make_prod.sh`:
  - `md/sync_cluster.sh push|pull`: `push` makes `CLUSTER_DIR/<model folder name>` (ssh) and copies the whole model folder (`rsync -av`); `pull` copies `prep/prod/` and `processed/` back and plots them locally with `analyze_md.py` (`plot_line`, `LOCAL_ENV_SETUP`), since the cluster job doesn't plot. No `--delete` on either side. Stops with a message when the two keys are empty.
  - `md/prep/prod/submit_prod.sh [N ...]`: `sbatch -J <SCHED_JOB_NAME>_rep<N> run_prod.slurm` in every numbered replica folder (or the ones given).
  - Both start with `source_guard`; `make_cluster.sh` stops if `PROCESSED` is outside the model folder (it would not be copied).
- `run_prod.slurm` is unchanged: it already uses only relative paths.
- README: Workflow step 6 is the cluster path (keys, replicas, push, submit, pull); Repository Structure and Output layout list the new scripts.
- Checked on a scratch generation of the apo test system with stub `ssh`/`rsync`/`sbatch` (nothing copied or submitted): without the keys `push` stops (exit 2); with them, `push`/`pull` print the expected ssh/rsync commands and paths, `pull` plots the copied apo replica data (12 replica + 6 RMSD/RMSF plots), `submit_prod.sh` submits replicas 1-3 with distinct names (or only those given; a missing folder stops it), sourcing leaves the shell open. Golden exit codes unchanged; `check_configs.sh` passes.
- Javier set his Delta login and path in `config/defaults.conf`; moved (Javier's choice) into the system config (`projects/test_md_project/apo/7UU6.conf`), since `defaults.conf` is public on GitHub. `defaults.conf` keeps the keys empty, with a note to set them per system.
- Fix: every model folder is named `md`, so `CLUSTER_DIR/<model folder name>` sent every model to the same `<dir>/md`. The remote path now mirrors the local layout (Javier's choice): `<CLUSTER_DIR>/<project>/<model directory>/md`, e.g. `/scratch/.../data/test_md_project/apo/md`. README and `example.conf` updated.
- Javier: copy only what production needs, in both directions (the whole folder would take a while). `sync_cluster.sh`:
  - `push` sends only `parm/tleap/<system>_solvated.prmtop` (from `TOPOLOGY`), `prep/equil/<system>_equil.rst`, `prep/prod/submit_prod.sh` and, in every replica folder, `prod.mdin`, `run_prod.slurm`, `process_prod.cpptraj` (`rsync -avR`, relative paths kept). It stops if the prmtop or the restart is missing (prep not run yet). `make_cluster.sh` also stops if `TOPOLOGY` is outside the model folder.
  - `pull` (Javier: processed + logs) brings back `processed/` (dry prmtop, aligned solvated and dry trajectories, pdbs, RMSD/RMSF) and `prep/prod/` without the raw trajectories (`--exclude='*.nc'`: mdout, info, restart, dat/, job logs); the raw `.nc` stay on the cluster.
  - Checked with ssh/rsync stubs mapping the cluster path to a local folder (real rsync, nothing sent): `push` of a model with local test outputs in replicas 1-2 sent 9 files (no `.nc`, pdbs or prep files); `pull` of simulated cluster outputs brought mdout/info/rst/dat/job log and `processed/`, no raw `.nc`, and made the plots; `push` without the equilibration restart stops. Golden exit codes unchanged; `check_configs.sh` passes.
- README: Javier edited it in the meantime; the cluster workflow text listed above (step 6, structure, layout) is not in the current README.

### 2026-12-04: preferred plot ranges (Javier)
- Y ranges for the test systems: `TEMP=0:320`, `rmsf=0:10`, `Density=0:1.5` (a water box settles at ~1.0-1.03 g/cc). Not set in any config yet; to use them, set `PLOT_YLIM='TEMP=0:320 rmsf=0:10 Density=0:1.5'` in the system config (e.g. `projects/test_md_project/apo/7UU6.conf`, where the example line is still commented out).

### 2026-12-04: viz/view_processed.ipynb (generic notebook for processed trajectories)
- Goal (Javier): one notebook that shows a model's `processed/` outputs, for one model folder (`MODEL_DIR`) or every model of a project (`PROJECT_DIR`). Done = runs top to bottom on `projects/test_md_project/apo` in both modes.
- Decided (Javier): MDAnalysis + nglview (env `biochemcore-tutorial`); lives in `viz/`; read-only (writes nothing into the repo or the model folders); contents: summary table, RMSD/RMSF overlays from the existing `dat/` files, static pdbs, trajectory viewer.
- Wrote `viz/view_processed.ipynb` (Claude). Cells: parameters (`MODEL_DIR` or `PROJECT_DIR`, `MAX_DEPTH`, `STAGE`, `PDB_KIND`, `VIEW_MODEL`, `VIEW_REPLICA`) → model discovery → summary table → RMSD/RMSF overlays (one panel per model, one line per replica, from the existing `dat/` files, x in processed frames) → static pdb (nglview) → dry trajectory viewer (`nv.show_mdanalysis`). Protein as cartoon, non-protein as licorice. Helpers are inline (self-contained notebook).
- Found while testing: `Path.glob('**/...')` does not follow symlinks in Python 3.11, and `test_md_project/apo` is a symlink into `data/test-md/`, so project mode found no models. Fixed with explicit-depth globs (`*/`×0..`MAX_DEPTH`), which follow links.
- Checked (Claude, executed copies in the scratchpad with nbconvert, env `biochemcore-tutorial`; nothing written into the repo or model folders): project mode, model mode, and `STAGE='equil'` all run without errors on `test_md_project/apo`: 3 prod replicas (3 frames each, 4682 atoms, 306 residues, no ligand, all 4 pdbs and both dat files) and equil (25 frames). RMSD/RMSF overlays look right. The nglview widgets were created but not seen rendering in a browser (Javier to check in JupyterLab).
- Open (not decided by Javier): helpers inline vs a `viz/processed.py` module; x axis in frames vs ns (needs dt and stride from the config); mean ± std band across replicas. Not yet tested on a ligand system (licorice selection) or a project with several models.
- Committed and pushed (Javier ran, Claude verified): 118c7d0, origin/main = 118c7d0 (viz/view_processed.ipynb + this CHANGELOG).

### 2026-12-04: structure preparation from mmCIF and prebuilt covalent parameters (project mpro-nirm-resistance)
- Goal (Javier): fold the covalent-ligand preparation worked out for projects/mpro-nirm-resistance into amber_md for future systems; tleap must load the prepared systems without errors or close contacts.
- Decided (Javier): mmCIF in, PDB only at the tleap hand-off; Biopython + PDBFixer (gemmi only if those fail; not needed); altlocs: highest occupancy; pH 7.4 unless given; cosolvents (DMS) removed, crystal waters kept; reuse the published nirmatrelvir parameters (nrm_145) for consistency; the prepin's hydrogens replace the deposited ligand hydrogens; Schrödinger to build what PDBFixer builds badly.
- `LIGAND_PARAMS` (new key, `config/defaults.conf`: `antechamber`): `prebuilt` makes `parm/make_parm_cov.sh` copy `LIGAND_PREPIN` + `LIGAND_FRCMODS` from the model folder to `parm/tleap` and write `run_parm.sh` without the antechamber part; `make_md.sh` copies those files from next to the pdb instead of `LIGAND_PDB`/`LIGAND_MC`. `example.conf` documents it. (Already committed in a0133c0 together with the nmr/water_analysis READMEs.)
- New `structure/` (Python, Claude wrote):
  - `prepare_structure.py`: mmCIF -> tleap-ready pdb (see README "Structure preparation"). Found while building it: assembly files carry no `_struct_conn` (covalent bond read from the ASU file); assembly files repeat waters on the 2-fold axis (O-O 0.00 Å); author numbering can skip (9BO7: label 305 = auth 306, the missing residue is the C-terminal Gln306, not 305); OpenMM names the N-terminal H `H` (Amber `H1`); amber14/TIP3P polar H have no LJ, so the H relaxation gives them a small radius; tleap places the custom residue's H from the prepin's internal coordinates (another conformation: 9BO7 H34 1.2 Å from N6), so the script places them from the crystal geometry.
  - `build_missing_schrodinger.py`: grow missing terminal residues (`buildpeptide.grow_fragment`, fragment cap removed), Prime side chains (`prepwizard -fillsidechains -keepfarwat`), OPLS minimization of the grown residues (rest frozen). PDBFixer placed 9BO7 Gln306 and 8H5P Arg217 into the protein (tleap heavy-atom contacts that minimization did not resolve).
  - `extract_site.py`, `build_capped.py`, `compare_prepin.py` (+ `--map-out`): the capped-residue route and the comparison with an existing parameter set.
- Checked (Claude, scratchpad): for the four nirmatrelvir dimers (7VH8, 8H82, 9BO7, 8H5P) with the Schrödinger-built models and nrm_145: tleap `check` Errors = 0, no close contacts; `make_md.sh` + `parm/run_parm.sh` with `LIGAND_PARAMS=prebuilt`: test solvation 0 warnings, build Errors = 0 (4 warnings: savepdb terminal residue renames; 7 notes: the cyclopropane 'triangular' 1-4 terms of nirmatrelvir). `tests/check_configs.sh` passes; `tests/run_golden.sh parm_cov` and `build` output identical to HEAD.
- Open (Javier): thioimidate N-H: the crystal places the N in the oxyanion hole (3.0-3.2 Å from Gly143 N and Cys145 N); with the protonated N of nrm_145 its H ends 1.57-1.6 Å from one backbone H after relaxation (above tleap's 1.5 Å, still tight). *[2026-12-05: the protonation is settled, neutral =N-H, see the next entry; what stays open is the HIS tautomers.]* HIS tautomers set by hand to the published system's (Modeller picks all HID; Schrödinger prepwizard picks all HIE).

### 2026-12-05: tools folders merged into the repository (Javier)
- Decided (Javier): the workspace folders `tools/openmm-scripts`, `tools/gamd-files` and `tools/water-analysis` belong here (all AmberTools-based); new `nmr/` for small molecules with NOE restraints. POVME and SEEKR tools stay outside (other packages).
- Moved (Javier): `openmm-scripts/*` -> `openmm/` (7 files, committed as they were); `gamd-files/GaMD/{simulation,analysis}` -> `gamd/`. Outputs stayed out: the GaMD trajectories and `Phi_all.dat`, `Psi_all.dat`, `gamd-all.log` are in `data/gamd-test/` on GPFS, the Amber manual in `learning/tutorials/amber/`. `gamd/simulation/cmd.rst7` is not tracked (`*.rst7`).
- Stub READMEs (Claude): `water_analysis/` (GIST with cpptraj) and `nmr/` (NOE restraints): scope and plan only.
- `.gitignore`: removed the stale `gamd-files/amaro-gamd/` line. README: Repository Structure lists `gamd/`, the OpenMM scripts, `water_analysis/`, `nmr/`.
- Open: the GaMD analysis scripts hard-code `~/GaMD/analysis` (and `analysis.in` `~/gamd/GaMD/analysis`); the OpenMM and GaMD scripts are not yet refactored into the config-driven workflow.

### 2026-12-05: covalent ligand protonation check, imine N-H side, parmchk2 penalties (project mpro-nirm-resistance)
- Goal (Javier): make the covalent protocol handle the questions raised by the nirmatrelvir systems: the protonation of the residue's titratable groups (here the thioimidate N), the side of an imine-like N-H, and weak borrowed parameters.
- New `structure/check_protonation_schrodinger.py` (Claude wrote): LigPrep with Epik Classic and Epik 7 (pH 7.4 ± 2, input stereocentres kept) on the capped residue; checks every state keeps the heavy-atom connectivity (covalent bond included) and the stereocentres; reports charge, population/penalty, the atoms whose protonation differs from the input, Epik's aqueous pKa. Several input forms test input dependence. Nirmatrelvir (Claude verified): neutral thioimidate =N-H, as nrm_145, from all inputs with Epik Classic (N pKa for =NH2+ 3.3 ± 1.8); Epik 7: =N-H 94% / =NH2+ 6% (pKa 6.2 ± 1.3), =N-H -> =N- pKa 11.9 ± 2.1; from the anion input Epik 7 kept the anion (94%), against its own pKa: input dependence, so the script runs both methods.
- `structure/build_capped.py --sdf`: the same molecule as SDF (bond orders, charges, 3D, names) for the check.
- `structure/prepare_structure.py`:
  - imine-like N-H side: chosen by soft repulsion with the heavy atoms around + the residue's own H. Before, it used the closest atom including Modeller's hydrogens, which move from run to run (minimized), so the side could change between runs (8H82 chain B did) and protomers differed. Now reproducible; for the four nirmatrelvir systems every chain gets H1 trans to SG (the published nrm_145 start).
  - `--imine-h REF:cis|trans` sets the side in every chain; the report gives the side relative to each neighbour of the C.
  - the C-terminal OXT PDBFixer adds is listed with its closest heavy atom (8H82: 2.39 Å from Tyr154 O, no tleap contact).
- New `parm/frcmod_penalties.sh` (lists parmchk2 terms with penalty score > 50, `-t` to change), run by `run_parm.sh` after the frcmods reach parm/tleap, in both antechamber and prebuilt modes; reports only. nrm_145: 2 terms (S/CT-CM-N-H, from X-CN-NA-X, 736.5: the weak C=N torsion that lets the N-H flip in MD); our antechamber build of the same residue: 2 terms (from X-CA-N2-X, 420.5).
- Checked (Claude): `tests/check_configs.sh` passes; `tests/run_golden.sh build/parm_cov/parm_ncov` output identical to HEAD (build and parm_cov exit 1 at HEAD too: the documented legacy differences); prepare_structure.py on the four nirmatrelvir systems: same N-H side in two 8H82 runs, tleap `check` Errors = 0, no close contacts; make_md.sh + run_parm.sh (prebuilt, 7VH8) exit 0, penalty report printed, build Errors = 0; antechamber-mode run_parm.sh generated, `bash -n` OK.

### 2026-12-05: substitution mutations (project mpro-nirm-resistance)
- Goal (Javier): make in-silico substitution mutants of an already prepared system, with a flag so
  other mutants can be made the same way later. The repository had no mutation capability at all
  (only the README parameter list and a legacy TODO in `legacy/old_md_scripts/CLAUDE_NOTES.md`).
- Decided (Javier): mutate the **prepared pdb**, not the mmCIF, so a mutant and its wild type
  differ by nothing but the substitution and the wild-type run is untouched. Accepted consequence: a
  mutant inherits whatever the parent pdb was built with, and is reproducible from `mutate.sh` plus
  that parent rather than from the cif. (For the nirmatrelvir systems the parent was built with the
  earlier imine N-H rule, which for 7VH8 gave H1 trans to SG in both chains anyway, the same side
  the current rule gives.) Both protomers by default; crystal waters kept as they are.
- New `structure/mutate_residues.py` (Claude wrote): `<in.pdb> <out.pdb> --mutate [CHAIN:]RESNUM:NEWRES[,...]`.
  Without a chain the substitution is applied in every protein chain (the homodimer case), the same
  convention `--states` uses; with one it is not, so asymmetric mutants need no code change.
  A substitution is exact when the new residue's heavy atoms are already present in the parent
  (TYR->ALA, GLU->ALA, TYR->PHE, ILE->VAL, X->GLY, ...): the atoms the new residue does not have are
  removed, the residue renamed, every kept atom keeps its position, and tleap adds the hydrogens the
  new residue gains (ALA's HB1) from the template. Needing a new heavy atom (A->V, L->F, ...) is
  refused with those atoms named, rather than guessing a rotamer. `--expect 126:TYR` guards against
  a wrong residue number; PRO/HYP as the new residue are refused (ring closure, backbone amide H).
  Residue atom names are a table taken from `$AMBERHOME/dat/leap/lib/amino19.lib` (ff19SB), the
  variants `prepare_structure.py` writes included, so a prepared pdb round-trips. Only ATOM records
  count as protein, so the covalent residue and the waters (HETATM) are out of reach by
  construction. `--report` lists per chain the atoms removed, kept and left to tleap, and the
  formal-charge change; ion counts need no manual edit, `parm/run_parm.sh` recomputes them.
- Checked (Claude): `tests/check_configs.sh` passes. Error paths each exit 1 and write no output
  file: non-subset substitution (L50->PHE names CE1 CE2 CZ), `--expect` mismatch, the covalent
  residue 145, an absent residue number, PRO as the new residue. On the three mpro-nirm-resistance
  mutants (Y126A, E290A, both; 7VH8 wild-type parent): every atom kept is byte-identical to the
  parent pdb (0 coordinate changes), exactly the intended atoms removed in both chains
  (TYR126 12 of 21, GLU290 6 of 15), 306 residues per chain, NRM 156 atoms and 756 waters
  unchanged, closest atom to each new CB 2.80-3.01 A (tleap's limit is 1.5 A), formal-charge change
  +0 / +2 / +2.
- README: the script documented in the structure-preparation section; the "substitution mutations"
  line of the workflow parameter list now points at it.
- Not done: building a side chain for a non-subset substitution. The pieces exist
  (`build_missing_schrodinger.py` fills missing side-chain atoms with `prepwizard -fillsidechains`
  and relaxes them with OPLS), but it reads a heavy-atom selection, so the covalent residue and the
  hydrogens would have to be held aside and the result reprotonated.

## 2026-12-07 (session: VMD visualization files)
- Goal: generate basic `.vmd` files for amber_md systems, per model and stage (equil, prod: one molecule per replica) and per project (every replica of every model), in the style of Javier's sessions in `projects/vmd-visualization-files/`.
- Done = `viz/make_vmd.sh` and `viz/make_vmd_project.sh` exist, run_equil.sh / run_prod.sh / `sync_cluster.sh pull` call the model one after processing, README + CHANGELOG document it, and Javier has opened the files for `projects/test_md_project/apo` (equil + 3 replicas) in VMD and confirmed them.
- Decided (Javier): bash generator reading the system `.conf` (`load_config`); dry trajectories only; one molecule per replica; reps protein NewCartoon (material JSH), ligand Licorice (`resname LIGAND_NAME`), optional highlight residues (new key `VIZ_RESIDUES`); paths relative to the `.vmd` file; one ColorID per model (per replica in a single-model prod file); output `md/processed/vmd/<sys>_<stage>.vmd` and `<project>/vmd/<project>_<stage>.vmd`; also written at the end of the run scripts.
- Style source (read-only, not modified): `vmd-scripts-from-mpro-paper/vmd_clean.py` (JSH material, display block), `mpro-nirm-vmd/mpro_nirm_dry.vmd` (molecule + rep blocks).
- VMD-M1 (Claude wrote): `lib/vmd.sh` (vmd_header: JSH material + display block + Tcl proc `amber_md_reps {colorid ligand residues}`; vmd_model_blocks; vmd_relpath with `realpath -s`), `viz/make_vmd.sh <system.conf> <equil|prod> [md_dir=md]` -> `<md_dir>/processed/vmd/<system>_<stage>.vmd`; config keys `VIZ_RESIDUES` (default empty) and `VIZ_COLORS` (`23 6 3 15 24 22 11 21 10 7`, the most-used ColorIDs in the sessions) in `config/defaults.conf`, commented `VIZ_RESIDUES` in `config/example.conf`. Writes nothing if the stage has no trajectories yet.
- Checked (Claude, read-only; blocks written to the scratchpad, not the project): test_md_project/apo equil (1 molecule) and prod (rep1-3, ColorIDs 23/6/3); every relative path resolves from `processed/vmd`; text-mode VMD 1.9.4a57 loads all 3 replicas (3 frames, 4682 atoms each, 1 rep: apo), JSH defined. The 3 ERROR lines in that run come from `~/.vmdrc` in text mode (GLSL, `mol modstyle` before any molecule), not from the generated file. JSH values are the same as in `~/.vmdrc`.
- VMD-M1 confirmed (Javier reported): `make_vmd.sh` run on test_md_project/apo, equil and prod files opened in VMD; "everything looks good so far".
- VMD-M2 (Claude wrote): `viz/make_vmd_project.sh [--max-depth N=3] <project_dir> <equil|prod>` -> `<project>/vmd/<project name>_<stage>.vmd`. Finds `*.conf` under the project (`find -L`, links followed); each config is loaded in its own subshell (configs set the same globals); a model is a config with `<conf dir>/<model_dir>/processed/<SYSTEM_NAME>_dry.prmtop`; configs with nothing processed and models with no trajectories for the stage are reported and skipped; one VIZ_COLORS entry per model (its replicas share it); paths relative to `<project>/vmd`, kept through the project's `md/<model>` links (`realpath -s`). Reuses `lib/vmd.sh` (`vmd_model_blocks`) unchanged.
- Checked (Claude, read-only; scratch copy writing to the scratchpad, `<project>/vmd` not created): test_md_project equil + prod (apo found at depth 1; root `7UU6.conf` reported and skipped; `--max-depth 1` finds nothing, as expected); mpro-nirm-resistance prod: no model has prod trajectories (exits 2, nothing written); equil: wt found through the link (`../md/mpro_nirm_wt_7VH8_4WI/md/processed/...`), ligand rep `NRM`, the 6 mutants reported as not processed. Text-mode VMD loads both files (apo: 3 replicas, 1 rep each; nirm wt equil: 25 frames, 2 reps). Text-mode VMD has to be given the file on stdin (`vmd -dispdev text -eofexit < file`) in this shell; `-e` exited before running anything (also for the VMD-M1 file that loaded earlier).
- Seen, not changed: on nirm wt (dimer with the covalent NRM residue) VMD's Stride fails ("Call to Stride program failed", also with TMPDIR set), so the cartoon may show no helices/sheets for that system. VMD/Stride behaviour, not the generated file; apo has no Stride error. Open for Javier to check in the GUI.
- Decided (Javier): Claude does not run VMD (any mode, Claude runs over his remote SSH session); generated `.vmd` files are checked read-only (paths), and Javier opens them. The text-mode VMD checks in the VMD-M1/VMD-M2 entries above were run before this was said.
- **Correction (bug, Javier reported):** the VMD-M1/VMD-M2 files could not find their topology/trajectories. Cause: `vmd -e` (and File > Load Visualization State) runs a file line by line with `play`, where `[info script]` is empty, so `set here [file dirname [file normalize [info script]]]` gave the folder VMD was started from. Claude's earlier checks had replaced that line with an absolute path, so they never exercised it (the "paths resolve" lines above checked only the relative parts).
- Fix (decided by Javier: absolute `here`, relative rest): `vmd_header <writer> <vmd_dir>` writes `set here {<absolute vmd folder>}` (unresolved links, `realpath -s`); the `mol new/addfile` paths stay relative to it. After moving a folder: regenerate, or edit that one line. Both scripts pass `$vmd_dir`.
- Checked (Claude, read-only; scratch copies, no VMD): `tclsh` started in `/` evaluates every `[file join $here ...]` of the generated files and tests it: apo equil 2/2, apo prod 6/6, test_md_project prod 6/6, mpro-nirm-resistance equil 4/4 (now 2 models with equil processed). The same check on the earlier file shows every path missing.
- Decided (Javier) + done (Claude wrote): `make_vmd_project.sh` no longer reports a config at the project's top level (e.g. `test_md_project/7UU6.conf`, same SYSTEM_NAME as apo but no model folder next to it); configs deeper down with nothing processed are still reported. Checked (scratch copy): test_md_project prod prints only the VMD file line; mpro-nirm-resistance equil still reports its one unprocessed mutant (Y126A-E290A).
- VMD-M2b, covalent secondary-structure test (inserted before VMD-M3; Javier asked): nirm systems show no secondary structure in VMD (Stride fails). The NRM residue (resid 145, 451) holds Cys145's atoms (N H CA CB SG HB2 HB3 HA C O) + all nirmatrelvir atoms, 156 atoms per residue. Decided (Javier): rename NRM -> CYS in VMD at load (no new data files); test script in tests/, output in projects/test_md_project/.
- Claude wrote `tests/vmd_covalent_ss.sh <system.conf> <equil|prod> <md_dir> <out_dir>`: requires LIGAND_MODE=covalent; reuses lib/vmd.sh unchanged; adds Tcl proc `amber_md_cys_ss <ligand>` (rename to CYS, `mol ssrecalc top`, rename back so the ligand rep still selects it; prints `TEST` lines with the residues renamed and the CA counts in helix H/G/I, strand E/B, other), called before each molecule's `amber_md_reps`. Output `<out_dir>/<system>_<stage>_cys_ss.vmd`.
- Checked (Claude, read-only, out_dir in the scratchpad, no VMD): `bash -n`; nirm wt equil file has one `amber_md_cys_ss NRM` call before its `amber_md_reps`; both paths resolve (tclsh from `/`); apo config refused (exit 2, nothing written).
- Open: Javier runs it into projects/test_md_project/vmd_covalent_ss and opens it in VMD; the outcome decides the next step (rename into amber_md_reps for covalent systems, or a true-CYS stripped test if the atoms, not the name, break Stride).
- VMD-M2b result (Javier reported): with the rename, still no secondary structure; VMD prints "unable to read output file from Stride / Call to Stride program failed" (read_stride_record).
- Cause found (Claude, read-only: VMD's own Stride binary `lib/stride_LINUXAMD64` run standalone on copies of `mpro_nirm_wt_7VH8_4WI_equilibrated_dry.pdb` in the scratchpad, no VMD): Stride refuses residues with too many atoms ("too many atoms in residue NRM 145", 156 atoms; Stride's per-residue limit is 50 as I recall from its source, not verified here [wrong, corrected below: no fixed atom count found]). as-is: fails; renamed to CYS (atoms kept): fails the same way ("CYS 145"); NRM trimmed to its cysteine atoms (N H CA HA CB HB2 HB3 SG C O) and renamed CYS: all 612 residues assigned (158 helix H/G/I, 184 strand E/B). So the residue name is irrelevant; the atom count breaks Stride, and the rename test cannot work.
- **Correction to the VMD-M2b entries above:** NRM has 78 atoms per residue (156 is the total of the two, resid 145 and 451), not 156 per residue. The conclusion is unchanged (over Stride's per-residue limit).
- Decided (Javier): secondary structure from a trimmed copy inside VMD. Claude rewrote `tests/vmd_covalent_ss.sh`: Tcl proc `amber_md_covalent_ss <ligand>` (replaces the rename-only `amber_md_cys_ss`): frame 0 of the protein with each LIGAND_NAME residue cut to its cysteine atoms (N H CA HA CB HB2 HB3 SG C O) and named CYS -> temporary pdb ($TMPDIR or /tmp) -> temporary molecule, `mol ssrecalc` (Stride) -> its CA `structure` copied onto every atom of the full molecule by residue (same 612 residues, same order; checked, count mismatch prints an error and sets nothing) -> temporary molecule and pdb deleted; ligand rep unchanged. Output now `<system>_<stage>_covalent_ss.vmd`.
- Checked (Claude, read-only, scratchpad, no VMD): `bash -n`; generated file is a complete Tcl script (`info complete`); one `amber_md_covalent_ss NRM` call before `amber_md_reps`; paths resolve; nirm wt dry pdb: 612 residues, all amino acids (NRM the only non-standard name, one CA each). The atom-name set equals the standalone Stride test that assigned 612/612.
- VMD-M2b result (Javier reported): with the trimmed-copy test file, secondary structure loads in VMD for nirm wt. Decided (Javier): move it into lib/vmd.sh.
- Done (Claude wrote): `lib/vmd.sh` header now defines Tcl proc `amber_md_covalent_ss <ligand>` (same logic as the confirmed test; console line prefixed `amber_md:` with helix/strand counts; residue-count mismatch prints a message and leaves the molecule as it is); `_vmd_molecule` writes `amber_md_covalent_ss $LIGAND_NAME` before `amber_md_reps` when LIGAND_MODE=covalent, so make_vmd.sh and make_vmd_project.sh files get it. `tests/vmd_covalent_ss.sh` reduced to a wrapper: same blocks as make_vmd.sh into an out_dir, covalent only, fails if the call is missing (no proc of its own, nothing duplicated).
- Checked (Claude, read-only, scratchpad, no VMD): nirm wt equil file has `amber_md_covalent_ss NRM` before `amber_md_reps`; apo file has none; paths resolve; generated files are complete Tcl; diff of the lib proc against the confirmed test proc: only `$sel/$lig delete` moved earlier, early `return` instead of `else`, no "other" count.
- Stride limit measured (Claude, standalone Stride binary, scratch pdbs): real NRM 145 atoms in file order, first 74 pass, 75 fail; all 78 without its 37 hydrogens (41 atoms) pass; dummy atoms (copies of one H line) pass up to 84, fail at 85. So the cutoff depends on the atoms, not a plain count. **Correction:** the "limit 50" stated above is wrong.
- Existing .vmd files for covalent systems (e.g. projects/mpro-nirm-resistance/vmd/*) need regenerating to get the fix.
- Note to the VMD developers (Javier asked; Claude wrote): Claude Doc "Note to VMD developers: Stride fails on large covalent residues" (https://claude.ai/artifact/Mw6Cwf8ykVXNtigFaxm9J3, private until Javier shares it): summary, setup, console errors, standalone-Stride measurements, 4 suggestions, the workaround proc. No local paths or personal details in it. Javier sends it.
- Wrap-up (Claude wrote, 2026-12-07): README updated (tree: lib/ VMD files, viz/make_vmd.sh, viz/make_vmd_project.sh, tests/vmd_covalent_ss.sh; output layout `processed/vmd/`; new section "Visualization in VMD"); root README viz/ line and root LOG (session entry, Open line) updated; root CHANGELOG entry folded and removed. Still open: VMD-M3 (run_equil.sh / run_prod.sh / sync_cluster.sh pull call make_vmd.sh; golden check), and committing this session's files (Javier).
- Wrap-up review (read-only agent) found 9 issues; all applied (Javier approved): make_vmd.sh header no longer says the run scripts call it (VMD-M3 not built); both generator headers describe the `set here` paths; this file's Status rewritten (refactor done; VMD-M3 next) and this session's milestones renamed VMD-M1/VMD-M2/VMD-M2b/VMD-M3 (they clashed with the refactor's M numbers); the "limit 50" line marked as corrected; README project-script line gives `--max-depth` default 3 and both skip cases; root LOG: Repos line notes the uncommitted VMD files, the mpro-paper-connecting loader line marked as unrelated, the session entry says which files Javier confirmed in VMD; root CHANGELOG header notes this session's fold.
