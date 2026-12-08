# AMBER MD workflow
Scripts in this directory prepare and run AMBER molecular dynamics simulations, including input and shell scripts for `pmemd.cuda`.
The scripts in this repository:
- organize a structure within a directory with the filetree described below;
- write simulation, run, and analysis scripts into a model directory (outside the repository), from one configuration file per system (`config/example.conf`; protocol defaults in `config/defaults.conf`).

The scripts generate the files needed to run MD simulations of a protein system, apo or bound to a small molecule (covalently or noncovalently). Different approaches have been replicated for the different systems.

The goal is to prepare, simulate and process simulations for subsequent analysis, starting from the defaults/example config files and going gradually through every step of the simulation process; the analyses themselves (clustering, networks, pocket volumes) are separate workflows (`ANALYSIS_README.md`).

The preparation process follows a modular approach, where users check the outputs at each stage of the preparation process by running dedicated scripts for each stage. Every stage processes its own outputs with cpptraj and plots them (data in `<stage>/dat/`, plots in `<stage>/plots/`).

## Setup
Requirements:
- Bash and AMBER 22 (`module load amber/22`: tleap, antechamber, prepgen, parmchk2, pmemd.cuda, cpptraj, ambpdb).
- An NVIDIA GPU for `pmemd.cuda` (production can also run on an HPC cluster through SLURM).
- Python with NumPy and Matplotlib for the plots (the Python of AMBER 22 has both; see `PLOT_PYTHON` in `config/defaults.conf`).

Clone the repository once, anywhere:
```bash
git clone https://github.com/jsanlley/amber_md.git ~/tools/amber_md
```

The repository holds code only, and the scripts never write into it. Each project is a separate directory (e.g. on the lab storage) with one directory per model; a model directory holds that system's input files, and the scripts are run from it:
```
projects/my_project/
├── protein/                    # model directory: an apo protein
│   ├── protein.pdb             # prepared structure
│   ├── protein.conf            # SYSTEM_NAME=protein, NRES=306, LIGAND_MODE=none
│   └── md/                     # created by make_md.sh (layout below)
└── protein_ligand/             # model directory: protein + noncovalent ligand
    ├── protein_ligand.pdb      # protein + ligand (residue LIG after the protein)
    ├── LIG.pdb                 # the ligand alone (no CONECT records)
    ├── protein_ligand.conf     # SYSTEM_NAME=protein_ligand, NRES=306, LIGAND_MODE=noncovalent, LIGAND_NAME=LIG
    └── md/
```
Start each configuration from `config/example.conf`. The pdb file name must match `PDB` in the configuration (default `<SYSTEM_NAME>.pdb`). Then, from each model directory:
```bash
cd projects/my_project/protein
~/tools/amber_md/make_md.sh protein.pdb protein.conf                 # creates protein/md/
cd ../protein_ligand
~/tools/amber_md/make_md.sh protein_ligand.pdb protein_ligand.conf   # creates protein_ligand/md/ and copies LIG.pdb into it
```
Each `make_md.sh` command creates `md/` in the model directory (layout below; another name can be given as a third argument, `model_dir`) and writes the inputs and run scripts of every stage; nothing is run yet (see "Workflow"). The generated run scripts call the repository scripts by their absolute paths, so keep the repository where it was cloned (or run `make_md.sh --force` again after moving it).

Test systems for this pipeline are kept the same way, outside the repository, in `projects/test_project/amber_md/` (a sandbox shared by all tools) on the lab storage (`/net/gpfs-amarolab/jsanlleyhernandez`).

## Repository Structure
```
amber_md/ (this repository)
├── make_md.sh             # one command: filetree + the inputs and run scripts of every stage (generation only)
├── make_filetree.sh       # model folder tree + the pdb
├── make_cluster.sh        # sync_cluster.sh (push/pull to the cluster) + prep/prod/submit_prod.sh (called by make_md.sh)
├── calculate_salt.py      # ions for a box volume (Å^3) and concentration (mM); needs scipy
├── ANALYSIS_README.md     # planned downstream analyses (clustering, networks, pocket volumes), separate workflows
├── analyze_md.py          # plots dat/**/*.dat -> plots/**/*.png for each stage and processed/<stage>/{rmsd,rmsf} (called by the run scripts; --ylim)
├── config/
│   ├── defaults.conf      # protocol defaults (force fields, lengths, masks, run environment)
│   └── example.conf       # documented per-system configuration template
├── lib/                   # shared bash helpers (configuration loading, tleap pieces, cpptraj processing, VMD files)
├── parm/
│   ├── make_parm_apo.sh   # no ligand
│   ├── make_parm_ncov.sh  # noncovalent ligand (antechamber -> .lib)
│   ├── make_parm_cov.sh   # covalent ligand as a custom amino acid (antechamber -> prepgen with .mc -> .prepin,
│   │                      #   or prebuilt parameters: LIGAND_PARAMS=prebuilt)
│   ├── frcmod_penalties.sh  # lists parmchk2 terms with a high penalty score (run by run_parm.sh)
│   ├── calc_ions.sh       # salt and neutralizing ions from the test solvation (box volume, net charge)
│   └── write_build.sh     # tleap build input
├── prep/
│   ├── make_prep.sh       # min + heat + equil, and prep/run_prep.sh
│   ├── make_min.sh
│   ├── make_heat.sh
│   ├── make_equil.sh
│   ├── make_prod.sh       # production: makes only one replica first (prod/1); additional replicas can be copied (cp -r 1 2).
│   │                      #   Local run script: all active segments chained. SLURM script: one segment per job
│   │                      #   (see "Replicas and segments")
│   └── run_gamd_test.sh   # GaMD test (separate workflow, later; see gamd/)
├── structure/             # step 1: mmCIF -> prepared pdb, and the covalent custom residue (Python)
│   ├── prepare_structure.py          # mmCIF -> pdb: altlocs, selection, missing atoms, protonation (PROPKA),
│   │                                 #   hydrogens, covalent residue renamed to its prepin, tleap-ready
│   ├── build_missing_schrodinger.py  # missing residues/side chains with Schrödinger (grow + Prime), for --model
│   ├── extract_site.py               # covalent site from mmCIF: bonded residue + ligand + cap atoms
│   ├── build_capped.py               # ACE/NME-capped custom residue with hydrogens (RDKit), for make_parm_cov.sh
│   │                                 #   (--sdf: the same molecule for the protonation check)
│   ├── check_protonation_schrodinger.py  # LigPrep/Epik protonation states of the capped residue at the pH
│   ├── compare_prepin.py             # compare two prepins (types, charges); writes the mmCIF -> prepin name map
│   └── mutate_residues.py            # substitution mutations on a prepared pdb (see Structure preparation)
├── openmm/
│   ├── run_md_openmm.py   # the same protocol (min -> heat -> equil -> prod) with OpenMM instead of pmemd.cuda
│   └── ...                # earlier OpenMM scripts: metadynamics (metadynamics*.py, openmm_metad.py, run_mtd.py),
│                          #   5N84_md_min_equil.py, OpenMM_Protein+Ligand.ipynb (not yet refactored)
├── gamd/                  # Gaussian accelerated MD (alanine dipeptide example; separate workflow, not yet refactored)
│   ├── simulation/        # md.in, gamd-restart.in, run-{equil,prod}.{sh,pbs}, Ala.parm7
│   └── analysis/          # PyReweighting-1D/2D.py and the 1D/2D PMF and anharmonicity scripts (paths hard-coded to ~/GaMD)
├── water_analysis/        # planned: GIST with cpptraj (README)
├── nmr/                   # planned: small molecules with NOE restraints (README)
├── viz/
│   ├── view_processed.ipynb  # generic notebook: views and plots of processed/ trajectory outputs
│   ├── make_vmd.sh        # VMD file for one model and stage (equil, prod: one molecule per replica)
│   └── make_vmd_project.sh  # VMD file for every model of a project (one color per model)
├── tests/                 # golden comparisons against the legacy scripts (run_golden.sh, check_configs.sh);
│                          #   vmd_covalent_ss.sh (VMD file of a covalent system into a test folder)
└── legacy/                # the scripts this refactoring replaced (see legacy/README.md)
```
Planned: `make_prep_openmm.sh` (input files for OpenMM).

## Output layout (for a given model file using these scripts)
```
md/ # model folder (default name; or model_dir): the structure you are working on (in the data directory, linked from the project)
├── <structure>.pdb
├── sync_cluster.sh        # push the production inputs to the cluster / pull the results back (CLUSTER_HOST, CLUSTER_DIR)
├── parm/ # small-molecule parametrization and system build
│   ├── run_parm.sh        # ligand parameters -> test solvation -> ion counts -> build
│   ├── antechamber/       # if a ligand is present
│   └── tleap/             # topology files (<system>_solvated.prmtop, .inpcrd, .pdb)
├── prep/ # the simulation stages: preparation and production
│   ├── run_prep.sh        # runs the stages of preparation at once; each can also be run from its directory
│   ├── min/               # min1-5, <system>_minimized.pdb, dat/, plots/
│   ├── heat/              # rheat + heat, <system>_heated.pdb, aligned trajectory, dat/, plots/
│   ├── equil/             # requil + equil, dat/, plots/ (trajectory products in processed/equil/)
│   └── prod/ # MD replicas (independent, parallel), each a chain of segments (sequential)
│       ├── submit_prod.sh # on the cluster: one SLURM job per segment, chained per replica with
│       │                  # --dependency=afterok (./submit_prod.sh 2 3, --from 3 1 to resume)
│       └── 1/             # run_prod.sh (local, all segments in one script), run_prod.slurm (HPC,
│                          # one segment per job), dat/, plots/ (trajectory products in processed/prod/)
│                          # more replicas: cp -r 1 2
└── processed/ # processed trajectories, one folder per stage (written by process_equil/process_prod)
    ├── <system>_dry.prmtop          # topology of the dry files (water and ions removed, ligand kept), shared by equil/ and prod/
    ├── equil/             # equilibration, for visualization and a quick inspection
    │   ├── trajectories/  # <system>_equil_aligned{,_dry}.nc: autoimaged, fitted to the first frame,
    │   │                  # every EQUIL_PROCESS_STRIDE-th (2) frame
    │   ├── pdb/           # <system>_equilibrated{,_dry}.pdb (last frame)
    │   ├── rmsd/          # dat/<system>_equil_rmsd.dat (heavy-atom RMSD), plots/
    │   └── rmsf/          # dat/<system>_equil_rmsf.dat (backbone RMSF by residue), plots/
    ├── prod/              # production replicas, for visualization and subsequent analysis
    │   ├── trajectories/  # <system>_rep<N>_prod_aligned{,_dry}.nc: autoimaged, fitted to the first frame,
    │   │                  # every PROD_PROCESS_STRIDE-th (10) frame
    │   ├── pdb/           # <system>_rep<N>_prod_{first,last,average}_dry.pdb,
    │   │                  # <system>_rep<N>_prod_every100_dry.pdb (multi-model, PDB_FRAME_STRIDE)
    │   ├── rmsd/          # dat/<system>_rep<N>_prod_rmsd.dat (heavy-atom RMSD), plots/
    │   └── rmsf/          # dat/<system>_rep<N>_prod_rmsf.dat (backbone RMSF by residue), plots/
    └── vmd/               # <system>_{equil,prod}.vmd: VMD files (viz/make_vmd.sh; see "Visualization in VMD")
```
Each stage reads the files it needs in place, by relative path (the topology from `parm/tleap`, the starting structure from the previous stage); nothing is copied between stages.

- The analysis of trajectories is project dependent and may be reused as needed for different projects.
- The main analysis notebooks, with their plots, will be here.

## Workflow
For a given biological structure, the parameters include:
- the oligomerization state (if any);
- the presence and number of small molecules (ligands), if any, and whether or not they are covalently attached to a given residue/site;
- substitution mutations (`structure/mutate_residues.py`), and missing or additional residues;
- the pH at which the protonation states of titratable residues are calculated.

### Part 1: Preparation of an equilibrated structure (starting point)
1. Prepare the PDB file and inspect it manually. From an mmCIF file (e.g. an RCSB assembly), `structure/prepare_structure.py` does it (see "Structure preparation (step 1, from mmCIF)" below); otherwise prepare it by hand.

   Notes on the criteria for a "prepared" structure for biomolecular modeling. A prepared PDB should have:
   - hydrogens modeled;
   - no unintended caps or truncated residues;
   - heteroatoms identified, so the intended ligand can be selected, if present;
   - waters retained or removed as necessary.

   Ligand systems also need, next to the pdb:
   - noncovalent: the ligand pdb (no CONECT records), named as `LIGAND_PDB` (default `<LIGAND_NAME>.pdb`);
   - covalent: the capped custom residue pdb (ACE/NME caps) and its prepgen `.mc` file (`LIGAND_PDB`, `LIGAND_MC`), or, to reuse existing parameters, the prepin and frcmods (`LIGAND_PARAMS=prebuilt`, `LIGAND_PREPIN`, `LIGAND_FRCMODS`).

2. Write the system configuration: copy `config/example.conf` and set at least `SYSTEM_NAME`, `NRES` and `LIGAND_MODE` (plus the ligand keys for ligand systems).

3. Create the filetree and the inputs of every stage: `make_md.sh <structure.pdb> <system.conf> [model_dir]` (or the stage generators one by one: `make_filetree.sh`, `parm/make_parm_<apo|ncov|cov>.sh`, `prep/make_prep.sh`, `prep/make_prod.sh`).

4. Run the parametrization and build the solvated system: `parm/run_parm.sh`. This defines the parametrization scheme, the solvation box and the ion counts (0.150 M NaCl plus neutralizing ions, calculated from a test solvation).
   Check the ligand `.prepin`/`.frcmod` files (covalent: atoms that antechamber leaves as `DU` need `LIGAND_DU_TYPE`; the parmchk2 terms with a high penalty score, which run_parm.sh lists), the ion counts printed by the script, and `Errors = 0` in `parm/tleap/tleap_build.out`.

5. Prepare the model for simulation: `prep/run_prep.sh` (minimization -> heating -> equilibration).
   Evaluate the simulation outputs and ensure physical validity (`prep/*/plots/*.png`: energy going down, temperature at 310 K, density and pressure settling, RMSD), and obtain starting measurements from the equilibrated structure (the starting point for collective variables and replica comparison).

6. Run the production simulations, locally (`prep/prod/1/run_prod.sh`) or on an HPC cluster with SLURM (e.g. Delta), and obtain benchmark values. Make more replicas first by copying the first one (`cp -r 1 2` in `prep/prod`). On a cluster:
   - set `CLUSTER_HOST` (ssh destination) and `CLUSTER_DIR` (base directory there) in the system config, not in `config/defaults.conf` (it is public), then regenerate with `make_md.sh --force`;
   - `./sync_cluster.sh push` (model folder) copies only what production needs (solvated prmtop, equilibration restart, the replica inputs) to `<CLUSTER_DIR>/<project>/<model directory>/md`;
   - on the cluster: `cd` there, then `cd prep/prod && ./submit_prod.sh` (one job per segment, the segments of each replica chained; see "Replicas and segments" below);
   - back on the workstation: `./sync_cluster.sh pull` brings back `processed/` and the production logs (the raw `.nc` stay on the cluster) and plots them.

7. Check the processed trajectories. Each run script ends with its processing (`process_<stage>.cpptraj`) and plots (`analyze_md.py`): equilibration into `processed/equil/` (visualization, quick inspection), each production replica into `processed/prod/` (visualization and subsequent analysis), with the RMSD and RMSF in `rmsd/` and `rmsf/` (layout above).

### Replicas and segments

Two different things, and they are not interchangeable:

- **Replicas** (`prep/prod/1`, `2`, `3`, ...) are **independent and parallel**. They all start from
  the same `prep/equil/<system>_equil.rst`, coordinates and velocities alike, and diverge only
  because `prod.mdin` leaves `ig` unset: AMBER's default is `ig = -1`, so every job seeds its
  Langevin thermostat from the wallclock (`Note: ig = -1. Setting random seed to ...` in the mdout)
  and the trajectories decorrelate within picoseconds. Replicas are what widens conformational
  sampling at a given timescale, and what gives a variance estimate across runs. Make them by
  copying the first one: `cp -r 1 2`.
- **Segments** (`prod1`, `prod2`, ... of `PROD_NS` ns each) are **sequential within one replica**.
  Segment 1 continues equilibration; segment i continues segment i-1 with `irest=1, ntx=5`
  (coordinates, velocities *and* clock), so the segments of a replica are one continuous
  trajectory, not separate runs. Segmentation exists to fit a cluster wallclock and to extend a
  replica to longer timescales; it is a bookkeeping device, not a sampling choice.

So `PROD_SEGMENTS=4`, `PROD_ACTIVE_SEGMENTS=4`, `PROD_NS=250` with three replicas means 1 µs per
replica and 3 µs per system, as 12 jobs.

How each run path handles it:

| | local `run_prod.sh` | cluster `run_prod.slurm` |
|---|---|---|
| segments | all active ones chained in one script (no wallclock) | **one segment per job**, chosen by the script's first argument |
| submission | `./run_prod.sh` | `submit_prod.sh` chains segments 1..`PROD_ACTIVE_SEGMENTS` per replica with `--dependency=afterok` |
| processing | `process_prod.cpptraj` at the end | each segment writes its own thermo series to `dat/`; the last segment of the chain also runs `process_prod.cpptraj` over the whole trajectory |

`--dependency=afterok` means segment S+1 is queued immediately but starts only once S has finished
successfully. A segment that fails stops its own chain and leaves the other replicas running, which
is the intended behaviour: continuing from a failed segment's restart would be worse than stopping.
To resume a chain that stopped, `./submit_prod.sh --from <segment> <replica>`.

Segments past `PROD_ACTIVE_SEGMENTS` are written but not run: in the local script they are
commented out, and `submit_prod.sh` does not submit them. To extend a replica, raise
`PROD_ACTIVE_SEGMENTS`, regenerate with `make_md.sh --force`, and submit the new segments with
`--from`. Raising it also widens the span of `process_prod.cpptraj`, so the full-trajectory
products cover every segment.

Before committing a full matrix of jobs, benchmark one: submit the largest system's replica 1
segment 1 alone and read `ns/day` from its `.info` file (rewritten every `ntpr`; the mdout reports
timing only at the end). Required wallclock is `PROD_NS / (ns/day) * 24` h, set by `SCHED_WALLTIME`.

### Visualization in VMD
`viz/make_vmd.sh <system.conf> <equil|prod> [md_dir]` (from the model directory) writes `md/processed/vmd/<system>_<stage>.vmd`; `viz/make_vmd_project.sh [--max-depth N] <project_dir> <equil|prod>` writes `<project>/vmd/<project>_<stage>.vmd` with every model of the project (configs found under the project down to `--max-depth`, default 3, links followed; configs at the project's top level are skipped quietly; models with nothing processed, or no trajectories for the stage, are listed and skipped). Open them with `vmd -e <file>` (`module load vmd/1.9.4a57`).
- Loaded: the dry topology and the dry aligned trajectories, one molecule per replica (prod) or per model (equil).
- Drawn (style of the earlier saved sessions): protein as NewCartoon in material JSH, one color per replica (single model) or per model (project; `VIZ_COLORS`); the ligand (`resname LIGAND_NAME`) as licorice; the residues in `VIZ_RESIDUES` (e.g. `'41 145 166'`, resids as in the dry prmtop) as licorice.
- Paths: each file sets `here` to its own folder (full path) and loads its files relative to it. `vmd -e` runs the file line by line, so the file cannot find its own location. After moving a folder, regenerate the file or edit its `set here` line.
- Covalent systems: VMD's Stride fails on a residue with too many atoms (e.g. NRM, cysteine + nirmatrelvir, 78 atoms), and the whole molecule then has no secondary structure. Each molecule's secondary structure is therefore computed on a temporary copy with the covalent residue cut to its cysteine atoms (`amber_md_covalent_ss` in `lib/vmd.sh`; frame 0, not recalculated per frame).

Clustering (MDANCE), network analysis (WISP) and pocket volumes are separate analyses of the processed trajectories, planned in `ANALYSIS_README.md`.

Notes:
- Running the scripts: start them with `./run_<stage>.sh`, `bash run_<stage>.sh` or `. run_<stage>.sh`. A sourced script runs itself as its own bash process, so its error handling (`set -e`, `exit`) never closes your terminal.
- Long stages (prep, production) run in the foreground and stop if the terminal closes or the SSH connection drops. Run them in `tmux` (detach with `Ctrl-b d`, reattach with `tmux attach`), or in the background with a log: `nohup ./run_prep.sh > run_prep.log 2>&1 &`, then `tail -f run_prep.log`.
- GPU selection: the run scripts number GPUs as `nvidia-smi` does (`CUDA_DEVICE_ORDER=PCI_BUS_ID`), e.g. `CUDA_VISIBLE_DEVICES=1 ./run_prod.sh`. On our workstation, `pmemd.cuda` runs NPT production of the 68,000-atom MPro monomer at about 286 ns/day on the RTX 6000 Ada.
- Plots: `analyze_md.py` picks the y ranges automatically. Fix them per quantity with `PLOT_YLIM` in the configuration (e.g. `PLOT_YLIM='TEMP=300:320 rmsf=0:4'`, used by the run scripts), or re-plot by hand: `analyze_md.py --ylim TEMP=300:320 --ylim rmsf=0:4 . ../../../processed/prod/rmsd ../../../processed/prod/rmsf` (from `prep/prod/1`).
- OpenMM: `openmm/run_md_openmm.py` runs the same protocol (min -> heat -> equil -> prod) with OpenMM ≥ 8 and NumPy instead of `pmemd.cuda`. Copy it into the model folder, set `SYSTEM_NAME`, `NRES` and `LIGAND_MASK` in its PARAMETERS block, and run `python run_md_openmm.py [min heat equil prod]`; outputs go to `openmm_md/`, laid out like `prep/`. The step-by-step guide is in the script header.
- `calculate_salt.py -v <volume Å^3> -c <concentration mM>` prints the number of ion pairs for a box. `parm/run_parm.sh` already computes the ion counts itself (`parm/calc_ions.sh`); this is a stand-alone check.

### Structure preparation (step 1, from mmCIF)
`structure/prepare_structure.py <assembly.cif> <out.pdb>` (base `~/miniconda3` Python: Biopython, PDBFixer/OpenMM; `propka3` on PATH) writes a pdb that tleap loads without errors or close contacts (`check`):
- per residue, the alternate location with the highest occupancy; protein, crystal waters and the covalent ligand kept, everything else (cosolvents, ions) dropped; protein renumbered by sequence position, so author numbering gaps are not mistaken for missing residues;
- missing residues and atoms built by PDBFixer, or read from `--model`. PDBFixer builds without clash checks: when the tleap check shows contacts around built atoms (e.g. a missing C-terminal residue), build them with Schrödinger instead: `--write-selection sel.pdb`, then `$SCHRODINGER/run structure/build_missing_schrodinger.py sel.pdb model.pdb [--grow A:305:GLN,...]` (grow + Prime side chains + OPLS minimization of the grown residues; `module load schrodinger/2025u2`), then `--model model.pdb`;
- symmetry-duplicate waters and waters overlapping the solute removed;
- protonation at `--ph` (default 7.4) from PROPKA; neutral HIS tautomers from OpenMM Modeller's hydrogen-bond check (crude: `--states 41:HID,163:HIE,...` sets states by hand, e.g. to match a published system); hydrogens added, then relaxed with the heavy atoms fixed;
- the report (`--report`) lists every choice: altlocs, dropped molecules, built atoms, PROPKA pKa values near the pH, protonation states, hydrogen placement.

Covalent ligands (`--covalent RESNUM:LIGCOMP:NEWNAME:name_map.csv:custom.prepin` and `--asu <asu.cif>`, the source of the covalent bond: assembly files have no `_struct_conn`): the bonded residue and the ligand become one custom residue named as in the prepin. Deposited ligand hydrogens are dropped; the custom residue's hydrogens are placed from the crystal heavy atoms with the prepin's topology and names (tleap would place them from the prepin's internal coordinates, which come from another conformation). An N-H with one heavy neighbour (e.g. a thioimidate) has two in-plane positions: by default the less crowded one (soft repulsion with the heavy atoms around and the residue's own hydrogens; reproducible, since Modeller's added hydrogens move from run to run), or the side set with `--imine-h REF:cis|trans` (e.g. `SG:trans`, H anti to the Cys S) in every chain. The report gives the side relative to each neighbour of the C, and lists the C-terminal OXT atoms PDBFixer adds (placed from the crystal C=O, fixed) with their closest heavy atom.

Substitution mutations (`structure/mutate_residues.py <in.pdb> <out.pdb> --mutate 126:ALA,290:ALA`) are applied to a prepared pdb, not to the mmCIF, so a mutant and its wild type differ by nothing but the substitution. `[CHAIN:]RESNUM:NEWRES`, comma separated; without a chain the substitution is applied in every protein chain (the homodimer case), as `--states` does. A substitution is exact when the new residue's heavy atoms are already present in the parent (TYR->ALA, GLU->ALA, TYR->PHE, ILE->VAL, X->GLY, ...): the atoms the new residue does not have are removed and the residue renamed, so every kept atom holds its crystal-derived position, and tleap adds the hydrogens the new residue gains (ALA's HB1) from the force-field template. A substitution needing new heavy atoms (A->V, L->F, ...) is refused with the atoms named: its side chain has to be built, which the script does not do. `--expect 126:TYR` fails unless the parent residue is the one named; the report lists, per chain, the atoms removed, kept and left for tleap, and the formal-charge change (`parm/run_parm.sh` recomputes the ion counts from a test solvation, so a charge change needs no manual edit). Only ATOM records count as protein, so the covalent residue and the waters, written as HETATM, are never touched.

To parametrize a new covalent ligand: `structure/extract_site.py` (bonded residue + ligand + cap atoms from the mmCIF) -> `structure/build_capped.py` (ACE/NME-capped residue with hydrogens; cap atoms named as in the `.mc` template, so it works unedited; `--sdf capped.sdf`) -> `$SCHRODINGER/run structure/check_protonation_schrodinger.py capped.sdf [other_forms.sdf ...]` (LigPrep with Epik Classic and Epik 7 at pH 7.4 ± 2: the states, their populations and Epik's aqueous pKa, checked to keep the covalent bond and the stereocentres; Epik gives the state in water, a binding site can shift it) -> `make_parm_cov.sh` (antechamber, prepgen, parmchk2). The same check applies before reusing a parameter set. To reuse a parameter set (`LIGAND_PARAMS=prebuilt`), `structure/compare_prepin.py old.pdb old.prepin new_capped.pdb new.prepin --map-out map.csv` compares the two sets and writes the mmCIF -> prepin atom-name map that `--covalent` needs.
