# AMBER MD workflow
Scripts in this directory prepare and run AMBER molecular dynamics simulations, including input and shell scripts for `pmemd.cuda`.
The scripts in this repository:
-organize a structure within a directory with the filetree described below
-write simulation, run, and analysis scripts into the target project directory.
The preparation process follows a modular approach, where users check the outputs at each stage of the preparation process by running dedicated scripts for each stage


## Repository Structure
tools/ (this repository)
        md/
        make_filetree.sh
        clean_pdb.sh
        extract_ligand.sh
        prepare_pdb.sh
        make_parm.sh
        make_prep.sh # includes parameters for min, equil, heat, prod input files scripts (include analysis cpptraj input script currently missing)
                make_min.sh
                make_equil.sh
                make_prod.sh # makes only one replica first (1), additional replicas can be copied out.
        make_prep_openmm.sh # make input file for openmm
        test_protocol_apo_pmemd.sh
                #includes input scripts to generate parm/prep input and run files for a given apo system
        test_protocol_noncovalent_pmemd.sh
## Output layout (for a given model file using these scripts)
```
model/ # the structure you are working on (also found within the data directory)
├── <structure>.pdb
├── parm/ # small molecule parametrization
│   ├── run_parm.sh # runs the parametrization protocol
│   ├── antechamber/       # If a ligand is present
│   └── tleap/             # Topology files
├── prep/ # input scripts for different stages in MD
│   ├── run_prep.sh # run scripts to run the different stages of preparation at once, can also be run from each directory (currently missing analysis portion using cpptraj)
│   ├── min/
│   ├── heat/
│   └── equil/
├── prod/ # md replicas
│   ├── run_prod.sh
│   └── replicas/
├── processed/ # processed replica/trajectory files (key md files are copied/linked here too)
│   ├── <system>.prmtop    # Solvated and/or dry topology
│   ├── <trajectory>.nc   # Solvated/dry, resolution (1ns/frame, etc), and frame variants
│   ├── <structure>.pdb   # First, last, and average structures
│   └── clustered/         # MDance output, clustering of trajectores that best represent the conf ensemble (how its moving)
        -kmeans (conventional)
        -mdance-nani 
***
└── network/ # network analysis using wisp (projec)
    ├── distmat/           # Distance coefficient matrix
    ├── covarmat/          # Covariance coefficient matrix
    ├── mimat/             # Mutual information matrix
    └── wisp/              # WISP inputs and outputs
        ├── node-usage.csv
        ├── edge-usage.csv
        ├── critical-edges.csv
        ├── hub-nodes.csv
        ├── output.txt
        └── input.py
```
**analysis of trajectories are project dependent and may be reused as needed for different projects
** main analysis of the notebooks with the plots will be here (plots )

## Workflow
For a given biological structure the parameters include:
- Oligomerization state (if any)
- Presence and amount of small molecules, if any and wether or not these are covalently attached to a given residue/site (ligand)
- Substitution mutation/missing or additional residues
- pH at which protonation states are calculated for titratable residues

### Part 1: Preparation of an equilibrated structure (starting point)
1. Prepare PDB file/manually inspect using preparation script (pending, current separate protocol)
        Notes on "prepared" structure criteria for biomolecular modeling:
        A prepared PDB should have:
        - Hydrogens modeled.
        - No unintended caps or truncated residues.
        - Heteroatoms identified so the intended ligand can be selected, if present.
        - Waters retained or removed as seen necessary.
2. Create filetree. (filetree.sh)
3. Make/run parametrization files, if needed (make_parm.sh -> run_parm.sh) # defines parametrization scheme

4. Prepare model for simulation. (make_prep.sh -> run_prep.sh) # defines solvation box parameters/choice of forcefield/etc
5. Evaluate simulation outputs, ensure physical validity, obtain starting measurememnts from equilibrated structure (starting point for collective variables and replica comparison).
6. Copy overt to HPC, run production simulations and obtain benchmark values. (make_prod.sh -> run_prod.py)

### Part 2: Trajectory analysis and post processing
Process production simulation (process_prod.sh)
Analyze trajectories/calculate networks/run clustering/calculate pocket volume (run_wisp.py)

