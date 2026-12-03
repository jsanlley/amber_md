# AMBER MD workflow
Scripts in this directory prepare and run AMBER molecular dynamics simulations, including input and shell scripts for `pmemd.cuda`.
The scripts in this repository:
- organize a structure within a directory with the filetree described below;
- write simulation, run, and analysis scripts into the target data directory (outside the repository), from one configuration file per system (`config/example.conf`; protocol defaults in `config/defaults.conf`).

The goal is to prepare, simulate and process simulations for subsequent analysis; the analyses themselves (clustering, networks, pocket volumes) are separate workflows (`ANALYSIS_README.md`).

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

The repository holds code only, and the scripts never write into it. Code and data are kept apart:
- **data directory:** the structures to simulate (one prepared pdb and one configuration file per system) and the model folders the scripts create, with every simulation's outputs;
- **project directory:** the analysis of a project; it links only the model folders it uses (symbolic links), so the simulation data are never copied.

For example:
```
data/model/
├── protein.pdb       # apo protein
├── protein.conf      # SYSTEM_NAME=mpro_apo_monomer, NRES=306, LIGAND_MODE=none
├── aa_ligand.pdb       # protein + noncovalent ligand (residue LIG after the protein)
├── LIG.pdb                    # the ligand alone (no CONECT records)
├── ligand.conf      # SYSTEM_NAME=mpro_lig_monomer, NRES=306, LIGAND_MODE=noncovalent, LIGAND_NAME=LIG
├── protein_model/          # model folders, created by make_md.sh (layout below)
└── protein_ligand_model/
```
Start each configuration from `config/example.conf`. The pdb file name must match `PDB` in the configuration (default `<SYSTEM_NAME>.pdb`). Then, from `data/my_project/`:
```bash
~/tools/amber_md/make_md.sh protein.pdb apo_protein.conf   # creates data/project/protein_model/
~/tools/amber_md/make_md.sh protein.pdb protein_ligand.conf   # also copies LIG.pdb into the model folder
```
and link the model folders into the project, from `projects/my_project/`:
```bash
ln -s ../../data/my_project/protein.
```
Each `make_md.sh` command creates a model folder next to the pdb (layout below; without `model_dir` the folder is named `md/`, not after the pdb, so give a `model_dir` per system when several share a data directory) and writes the inputs and run scripts of every stage; nothing is run yet (see "Workflow"). The generated run scripts call the repository scripts by their absolute paths, so keep the repository where it was cloned (or run `make_md.sh --force` again after moving it).

A complete worked example (SARS-CoV-2 main protease monomer with covalently bound nirmatrelvir, run end to end) follows this layout, outside the repository: `data/test_md_project/` on the lab storage (`/net/gpfs-amarolab/jsanlleyhernandez`), linked from `projects/test_md_project/`; see `data/test_md_project/README.md`. New test systems go there too.

## Repository Structure
```
amber_md/ (this repository)
├── make_md.sh             # one command: filetree + the inputs and run scripts of every stage (generation only)
├── make_filetree.sh       # model folder tree + the pdb
├── ANALYSIS_README.md     # planned downstream analyses (clustering, networks, pocket volumes), separate workflows
├── analyze_md.py          # plots dat/**/*.dat -> plots/**/*.png for each stage and processed/<stage>/{rmsd,rmsf} (called by the run scripts; --ylim)
├── config/
│   ├── defaults.conf      # protocol defaults (force fields, lengths, masks, run environment)
│   └── example.conf       # documented per-system configuration template
├── lib/                   # shared bash helpers (configuration loading, tleap pieces, cpptraj processing)
├── parm/
│   ├── make_parm_apo.sh   # no ligand
│   ├── make_parm_ncov.sh  # noncovalent ligand (antechamber -> .lib)
│   ├── make_parm_cov.sh   # covalent ligand as a custom amino acid (antechamber -> prepgen with .mc -> .prepin)
│   ├── calc_ions.sh       # salt and neutralizing ions from the test solvation (box volume, net charge)
│   └── write_build.sh     # tleap build input
├── prep/
│   ├── make_prep.sh       # min + heat + equil, and prep/run_prep.sh
│   ├── make_min.sh
│   ├── make_heat.sh
│   ├── make_equil.sh
│   ├── make_prod.sh       # production: makes only one replica first (prod/1); additional replicas can be copied (cp -r 1 2)
│   └── run_gamd_test.sh   # GaMD test (separate workflow, later)
├── tests/                 # golden comparisons against the legacy scripts (run_golden.sh, check_configs.sh)
└── legacy/                # the scripts this refactoring replaced (see legacy/README.md)
```
Planned: `clean_pdb.sh`, `extract_ligand.sh`, `prepare_pdb.sh`, `make_prep_openmm.sh` (input files for OpenMM).

## Output layout (for a given model file using these scripts)
```
md/ # model folder (default name; or model_dir): the structure you are working on (in the data directory, linked from the project)
├── <structure>.pdb
├── parm/ # small-molecule parametrization and system build
│   ├── run_parm.sh        # ligand parameters -> test solvation -> ion counts -> build
│   ├── antechamber/       # if a ligand is present
│   └── tleap/             # topology files (<system>_solvated.prmtop, .inpcrd, .pdb)
├── prep/ # the simulation stages: preparation and production
│   ├── run_prep.sh        # runs the stages of preparation at once; each can also be run from its directory
│   ├── min/               # min1-5, <system>_minimized.pdb, dat/, plots/
│   ├── heat/              # rheat + heat, <system>_heated.pdb, aligned trajectory, dat/, plots/
│   ├── equil/             # requil + equil, dat/, plots/ (trajectory products in processed/equil/)
│   └── prod/ # MD replicas
│       └── 1/             # run_prod.sh (local), run_prod.slurm (HPC), dat/, plots/ (trajectory products in processed/prod/)
│                          # more replicas: cp -r 1 2
└── processed/ # processed trajectories, one folder per stage (written by process_equil/process_prod)
    ├── <system>_dry.prmtop          # topology of the dry files (water and ions removed, ligand kept), shared by equil/ and prod/
    ├── equil/             # equilibration, for visualization and a quick inspection
    │   ├── trajectories/  # <system>_equil_aligned{,_dry}.nc: autoimaged, fitted to the first frame,
    │   │                  # every EQUIL_PROCESS_STRIDE-th (2) frame
    │   ├── pdb/           # <system>_equilibrated{,_dry}.pdb (last frame)
    │   ├── rmsd/          # dat/<system>_equil_rmsd.dat (heavy-atom RMSD), plots/
    │   └── rmsf/          # dat/<system>_equil_rmsf.dat (backbone RMSF by residue), plots/
    └── prod/              # production replicas, for visualization and subsequent analysis
        ├── trajectories/  # <system>_rep<N>_prod_aligned{,_dry}.nc: autoimaged, fitted to the first frame,
        │                  # every PROD_PROCESS_STRIDE-th (10) frame
        ├── pdb/           # <system>_rep<N>_prod_{first,last,average}_dry.pdb,
        │                  # <system>_rep<N>_prod_every100_dry.pdb (multi-model, PDB_FRAME_STRIDE)
        ├── rmsd/          # dat/<system>_rep<N>_prod_rmsd.dat (heavy-atom RMSD), plots/
        └── rmsf/          # dat/<system>_rep<N>_prod_rmsf.dat (backbone RMSF by residue), plots/
```
Each stage reads the files it needs in place, by relative path (the topology from `parm/tleap`, the starting structure from the previous stage); nothing is copied between stages.

- The analysis of trajectories is project dependent and may be reused as needed for different projects.
- The main analysis notebooks, with their plots, will be here.

## Workflow
For a given biological structure, the parameters include:
- the oligomerization state (if any);
- the presence and number of small molecules (ligands), if any, and whether or not they are covalently attached to a given residue/site;
- substitution mutations, and missing or additional residues;
- the pH at which the protonation states of titratable residues are calculated.

### Part 1: Preparation of an equilibrated structure (starting point)
1. Prepare the PDB file and inspect it manually (preparation script pending; currently a separate protocol).

   Notes on the criteria for a "prepared" structure for biomolecular modeling. A prepared PDB should have:
   - hydrogens modeled;
   - no unintended caps or truncated residues;
   - heteroatoms identified, so the intended ligand can be selected, if present;
   - waters retained or removed as necessary.

   Ligand systems also need, next to the pdb:
   - noncovalent: the ligand pdb (no CONECT records), named as `LIGAND_PDB` (default `<LIGAND_NAME>.pdb`);
   - covalent: the capped custom residue pdb (ACE/NME caps) and its prepgen `.mc` file (`LIGAND_PDB`, `LIGAND_MC`).
2. Write the system configuration: copy `config/example.conf` and set at least `SYSTEM_NAME`, `NRES` and `LIGAND_MODE` (plus the ligand keys for ligand systems).
3. Create the filetree and the inputs of every stage: `make_md.sh <structure.pdb> <system.conf> [model_dir]` (or the stage generators one by one: `make_filetree.sh`, `parm/make_parm_<apo|ncov|cov>.sh`, `prep/make_prep.sh`, `prep/make_prod.sh`).
4. Run the parametrization and build the solvated system: `parm/run_parm.sh`. This defines the parametrization scheme, the solvation box and the ion counts (0.150 M NaCl plus neutralizing ions, calculated from a test solvation).
   Check the ligand `.prepin`/`.frcmod` files (covalent: atoms that antechamber leaves as `DU` need `LIGAND_DU_TYPE`), the ion counts printed by the script, and `Errors = 0` in `parm/tleap/tleap_build.out`.
5. Prepare the model for simulation: `prep/run_prep.sh` (minimization -> heating -> equilibration).
   Evaluate the simulation outputs and ensure physical validity (`prep/*/plots/*.png`: energy going down, temperature at 310 K, density and pressure settling, RMSD), and obtain starting measurements from the equilibrated structure (the starting point for collective variables and replica comparison).
6. Run the production simulations, locally (`prep/prod/1/run_prod.sh`) or on an HPC cluster (`sbatch run_prod.slurm`), and obtain benchmark values. When copying to the cluster, keep the model folder layout: production (`prep/prod/<N>`) reads `parm/tleap/<system>_solvated.prmtop` and `prep/equil/<system>_equil.rst` by relative path, and writes to `processed/prod/`.
7. Check the processed trajectories. Each run script ends with its processing (`process_<stage>.cpptraj`) and plots (`analyze_md.py`): equilibration into `processed/equil/` (visualization, quick inspection), each production replica into `processed/prod/` (visualization and subsequent analysis), with the RMSD and RMSF in `rmsd/` and `rmsf/` (layout above).

Clustering (MDANCE), network analysis (WISP) and pocket volumes are separate analyses of the processed trajectories, planned in `ANALYSIS_README.md`.

Notes:
- Running the scripts: start them with `./run_<stage>.sh`, `bash run_<stage>.sh` or `. run_<stage>.sh`. A sourced script runs itself as its own bash process, so its error handling (`set -e`, `exit`) never closes your terminal.
- Long stages (prep, production) run in the foreground and stop if the terminal closes or the SSH connection drops. Run them in `tmux` (detach with `Ctrl-b d`, reattach with `tmux attach`), or in the background with a log: `nohup ./run_prep.sh > run_prep.log 2>&1 &`, then `tail -f run_prep.log`.
- GPU selection: the run scripts number GPUs as `nvidia-smi` does (`CUDA_DEVICE_ORDER=PCI_BUS_ID`), e.g. `CUDA_VISIBLE_DEVICES=1 ./run_prod.sh`. On our workstation, `pmemd.cuda` runs NPT production of the 68,000-atom MPro monomer at about 286 ns/day on the RTX 6000 Ada.
- Plots: `analyze_md.py` picks the y ranges automatically. Fix them per quantity with `PLOT_YLIM` in the configuration (e.g. `PLOT_YLIM='TEMP=300:320 rmsf=0:4'`, used by the run scripts), or re-plot by hand: `analyze_md.py --ylim TEMP=300:320 --ylim rmsf=0:4 . ../../../processed/prod/rmsd ../../../processed/prod/rmsf` (from `prep/prod/1`).
