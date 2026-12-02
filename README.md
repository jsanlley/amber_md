# AMBER MD workflow
Scripts in this directory prepare and run AMBER molecular dynamics simulations, including input and shell scripts for `pmemd.cuda`.
The scripts in this repository:
-organize a structure within a directory with the filetree described below
-write simulation, run, and analysis scripts into the target project directory.

## Output layout (for a given model file using these scripts)
```
model/
├── <structure>.pdb
├── parm/
│   ├── run_parm.sh
│   ├── antechamber/       # If a ligand is present
│   └── tleap/             # Topology files
├── prep/
│   ├── run_prep.sh
│   ├── min/
│   ├── heat/
│   └── equil/
├── prod/
│   ├── run_prod.sh
│   └── replicas/
├── processed/
│   ├── <system>.prmtop    # Solvated and/or dry topology
│   ├── <trajectory>.nc   # Solvated/dry, resolution, and frame variants
│   ├── <structure>.pdb   # First, last, and average structures
│   └── clustered/         # MDance output
└── network/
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

## Workflow
Prepare PDB file manually or using preparation script
Create filetree. (filetree.sh)

Generate model.
Parametrizate small molecule/model amino acids if necessary (run_parm.sh)
Prepare model for simulation. (run_prep.sh)
Process prepared model (process_prep.sh)
Run production simulations. (run_prod.sh)
Process production simulation (process_prod.sh)
Analyze trajectories/calculate networks/run clustering/calculate pocket volume (run_wisp.py)


## Input structure
A prepared PDB should have:
- Hydrogens modeled.
- No unintended caps or truncated residues.
- Heteroatoms identified so the intended ligand can be selected, if present.
- Waters retained or removed as seen necessary.

## System parameterization

### Apo and holo systems
- **Apo:** no small molecule is present; skip ligand parameterization.
- **Holo:** parameterize the covalent or non-covalent ligand as appropriate.

For covalent parameterization, the current workflow notes describe extracting the ligand and residue from the structure, modeling the ligand in caps, and creating an MC file with antechamber and a custom amino acid. The notes state that this does not change the residue index.

For non-covalent parameterization, antechamber creates a custom molecule that is added at the end of the system, increasing the residue index by one.

### Covalent and non-covalent parametrization
For covalent parameterization, the current workflow extracts the ligand and corresponding residue from the structure, modeling the caps at the N and C termini of the amino acid, and creating an MC file with antechamber as a custom amino acid. The noncanonical amino acid will have the name of the ligand and will be incorporated into the structure.

For non-covalent parameterization, antechamber creates a custom molecule.

### Mutations and residue indices (notes)
Residue-index adjustments are needed to map mutated-system indices back to the original structure for downstream analysis. The current workflow notes specify:

- Substitutions do not change residue indices.
- For an internal deletion, compensate from the mutation site by shifting indices by `+1`.
- For an internal insertion, compensate from the mutation site by shifting indices by `-1`.
- For an N-terminal insertion, adjust the indices of residues after the insertion by the number of inserted residues.
- For deletions, restore original numbering in analysis by adding `+1` from the deletion point onward.

These rules are retained from the existing notes and should be checked against the scripts before being treated as authoritative.

### Solvation and salt ions
Use the solvation volume included in the tleap output script to determine the box volume, protein charge, and number of salt ions required to match the system requirements. The existing notes identify cpptraj output as the source for the box volume and protein charge.

## Simulation protocol

Simulation parameters are defined in separate input files for each stage. The current defaults and protocol notes are:
- Periodic boundary conditions and SHAKE.
- Langevin thermostat for constant-volume heating (NVT).
- Berendsen barostat for constant-pressure equilibration (NPT), targeting 1 atm.
- Restraint masks depend on the protein residue and ligand indices. Preserve the settings used for a simulation when reproducing it; track any changes.

### Minimization
Five rounds use steepest-descent and conjugate-gradient minimization (until LINMIN), with these restraint masks and force constants:
1. All heavy atoms (`!@H=`): 100 kcal/mol.
2. Protein heavy atoms (`$restraint & !@H=`): 50 kcal/mol.
3. Protein backbone atoms (`$restraint@CA,N,C,O`): 10 kcal/mol.
4. Ligand heavy atoms (`$ligand & !@H=`): 10 kcal/mol.
5. Unrestrained.

### Heating
Two rounds of constant-volume heating, 250 ps each, use the Langevin thermostat to reach the target temperature.

### Equilibration
Two rounds of constant-pressure equilibration, 250 ps each (duration may vary), target 1 atm.

### Production
Run production separately from preparation.


Keep copies of the input and run scripts with each simulation for reproducibility, along with the output scripts and plots needed to recreate the analysis.

## Known gaps
- RNA/nucleic-acid preparation is not documented for the Zika virus protease/helicase and SARS helicase systems.
- The distinction between stagewise and one-shot protocols needs to be documented.
- The residue-index rules and the relationship between `model/processed/` and `data/processed/` need verification against the scripts and actual project layout.
