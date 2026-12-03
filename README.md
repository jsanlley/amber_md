# AMBER MD workflow
Scripts in this directory prepare and run AMBER molecular dynamics simulations, including input and shell scripts for `pmemd.cuda`.
The scripts in this repository:
- organize a structure within a directory with the filetree described below;
- write simulation, run, and analysis scripts into the target data directory (outside the repository), from one configuration file per system (`config/example.conf`; protocol defaults in `config/defaults.conf`).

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
data/my_project/
├── mpro_apo_monomer.pdb       # apo protein
├── mpro_apo_monomer.conf      # SYSTEM_NAME=mpro_apo_monomer, NRES=306, LIGAND_MODE=none
├── mpro_lig_monomer.pdb       # protein + noncovalent ligand (residue LIG after the protein)
├── LIG.pdb                    # the ligand alone (no CONECT records)
├── mpro_lig_monomer.conf      # SYSTEM_NAME=mpro_lig_monomer, NRES=306, LIGAND_MODE=noncovalent, LIGAND_NAME=LIG
├── mpro_apo_monomer/          # model folders, created by make_md.sh (layout below)
└── mpro_lig_monomer/
projects/my_project/
├── README.md
├── mpro_apo_monomer -> ../../data/my_project/mpro_apo_monomer
└── mpro_lig_monomer -> ../../data/my_project/mpro_lig_monomer
```
Start each configuration from `config/example.conf`. The pdb file name must match `PDB` in the configuration (default `<SYSTEM_NAME>.pdb`). Then, from `data/my_project/`:
```bash
~/tools/amber_md/make_md.sh mpro_apo_monomer.pdb mpro_apo_monomer.conf   # creates data/my_project/mpro_apo_monomer/
~/tools/amber_md/make_md.sh mpro_lig_monomer.pdb mpro_lig_monomer.conf   # also copies LIG.pdb into the model folder
```
and link the model folders into the project, from `projects/my_project/`:
```bash
ln -s ../../data/my_project/mpro_apo_monomer .
ln -s ../../data/my_project/mpro_lig_monomer .
```
Each `make_md.sh` command creates a model folder next to the pdb (layout below) and writes the inputs and run scripts of every stage; nothing is run yet (see "Workflow"). The generated run scripts call the repository scripts by their absolute paths, so keep the repository where it was cloned (or run `make_md.sh --force` again after moving it).

A complete worked example (SARS-CoV-2 main protease monomer with covalently bound nirmatrelvir, run end to end) follows this layout, outside the repository: `data/test_md_project/` on the lab storage (`/net/gpfs-amarolab/jsanlleyhernandez`), linked from `projects/test_md_project/`; see `data/test_md_project/README.md`. New test systems go there too.

## Repository Structure
```
amber_md/ (this repository)
├── make_md.sh             # one command: filetree + the inputs and run scripts of every stage (generation only)
├── make_filetree.sh       # model folder tree + the pdb
├── analyze_md.py          # plots dat/**/*.dat -> plots/**/*.png for each stage and processed/ (called by the run scripts; --ylim)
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
│   └── run_gamd_test.sh   # GaMD test (separate workflow, later)
├── prod/
│   └── make_prod.sh       # makes only one replica first (1); additional replicas can be copied (cp -r 1 2)
├── tests/                 # golden comparisons against the legacy scripts (run_golden.sh, check_configs.sh)
└── legacy/                # the scripts this refactoring replaced (see legacy/README.md)
```
Planned: `clean_pdb.sh`, `extract_ligand.sh`, `prepare_pdb.sh`, `make_prep_openmm.sh` (input files for OpenMM).

## Output layout (for a given model file using these scripts)
```
model/ # the structure you are working on (in the data directory, linked from the project)
├── <structure>.pdb
├── parm/ # small-molecule parametrization and system build
│   ├── run_parm.sh        # ligand parameters -> test solvation -> ion counts -> build
│   ├── antechamber/       # if a ligand is present
│   └── tleap/             # topology files (<system>_solvated.prmtop, .inpcrd, .pdb)
├── prep/ # input scripts for the different stages of preparation
│   ├── run_prep.sh        # runs the stages of preparation at once; each can also be run from its directory
│   ├── min/               # min1-5, <system>_minimized.pdb, dat/, plots/
│   ├── heat/              # rheat + heat, <system>_heated.pdb, aligned trajectory, dat/, plots/
│   └── equil/             # requil + equil, dat/, plots/ (trajectory products in processed/)
├── prod/ # MD replicas
│   └── 1/                 # run_prod.sh (local), run_prod.slurm (HPC), dat/, plots/ (trajectory products in processed/)
│                          # more replicas: cp -r 1 2
├── processed/ # processed trajectories of equil and of every replica (written by process_equil/process_prod)
│   ├── <system>_dry.prmtop          # topology of the dry files (water and ions removed, ligand kept)
│   ├── trajectories/      # <system>_equil_aligned{,_dry}.nc, <system>_rep<N>_prod_aligned{,_dry}.nc
│   │                      # autoimaged and fitted to the first frame; every EQUIL_PROCESS_STRIDE-th (2) /
│   │                      # PROD_PROCESS_STRIDE-th (10) frame
│   ├── pdb/               # <system>_equilibrated{,_dry}.pdb; <system>_rep<N>_prod_{first,last,average}_dry.pdb,
│   │                      # <system>_rep<N>_prod_every100_dry.pdb (multi-model, PDB_FRAME_STRIDE)
│   ├── dat/               # rmsd/ (heavy-atom RMSD, equil and prod), rmsf/ (backbone RMSF by residue, prod)
│   ├── plots/             # rmsd/, rmsf/
│   └── clustered/         # MDANCE output: clustering of the trajectories into the conformations that best represent the ensemble
│       ├── kmeans/        # conventional
│       └── mdance-nani/
└── network/ # network analysis using WISP (project dependent)
    ├── distmat/           # distance coefficient matrix
    ├── covarmat/          # covariance coefficient matrix
    ├── mimat/             # mutual information matrix
    └── wisp/              # WISP inputs and outputs
        ├── node-usage.csv
        ├── edge-usage.csv
        ├── critical-edges.csv
        ├── hub-nodes.csv
        ├── output.txt
        └── input.py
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
3. Create the filetree and the inputs of every stage: `make_md.sh <structure.pdb> <system.conf> [model_dir]` (or the stage generators one by one: `make_filetree.sh`, `parm/make_parm_<apo|ncov|cov>.sh`, `prep/make_prep.sh`, `prod/make_prod.sh`).
4. Run the parametrization and build the solvated system: `parm/run_parm.sh`. This defines the parametrization scheme, the solvation box and the ion counts (0.150 M NaCl plus neutralizing ions, calculated from a test solvation).
   Check the ligand `.prepin`/`.frcmod` files (covalent: atoms that antechamber leaves as `DU` need `LIGAND_DU_TYPE`), the ion counts printed by the script, and `Errors = 0` in `parm/tleap/tleap_build.out`.
5. Prepare the model for simulation: `prep/run_prep.sh` (minimization -> heating -> equilibration).
   Evaluate the simulation outputs and ensure physical validity (`prep/*/plots/*.png`: energy going down, temperature at 310 K, density and pressure settling, RMSD), and obtain starting measurements from the equilibrated structure (the starting point for collective variables and replica comparison).
6. Run the production simulations, locally (`prod/1/run_prod.sh`) or on an HPC cluster (`sbatch run_prod.slurm`), and obtain benchmark values. When copying to the cluster, keep the model folder layout: production reads `parm/tleap/<system>_solvated.prmtop` and `prep/equil/<system>_equil.rst` by relative path.

Notes:
- GPU selection: the run scripts number GPUs as `nvidia-smi` does (`CUDA_DEVICE_ORDER=PCI_BUS_ID`), e.g. `CUDA_VISIBLE_DEVICES=1 ./run_prod.sh`. On our workstation, `pmemd.cuda` runs NPT production of the 68,000-atom MPro monomer at about 286 ns/day on the RTX 6000 Ada.
- Plots: `analyze_md.py` picks the y ranges automatically. Fix them per quantity with `PLOT_YLIM` in the configuration (e.g. `PLOT_YLIM='TEMP=300:320 rmsf=0:4'`, used by the run scripts), or re-plot by hand: `analyze_md.py --ylim TEMP=300:320 --ylim rmsf=0:4 . ../../processed`.
- To do (after the refactoring): re-evaluate how the outputs are organized, especially the processed trajectories and the data written by each stage (min, heat, equil, prod).

### Part 2: Trajectory analysis and post-processing
Each stage already checks its own outputs (`process_<stage>.cpptraj`, plotted by `analyze_md.py`).
1. Process the production simulations (`process_prod.sh`).
2. Analyze the trajectories: calculate networks, run clustering, and calculate pocket volumes (`run_wisp.py`).
