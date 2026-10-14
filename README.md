Working with PDB files to simulate biological structures using AMBER22:
Starting with a prepared pdb file a given directory
The following scripts will work from a given Input pdb file system will work from the following filetree.
Prepared PDB is defined as:
- Model in hydrogens
- No caps/truncated residues
  number of residues per chain (should be modeled and length based on published data)
  number of heteroatoms (from which ligand will be selected if any)
  number of waters (if any)

parm/
LIGAND PARAMETRIZATION
  if not ligand:
    skip parm
  else:
    -Covalent parametrization (antechamber + mc file + custom aa): extract ligand and residue from structure. Model in caps. Create MC file. Does not change the residue index.
    -Non-covalent parametrization (antechamber). Custom molecule increases residue index by 1 (added at the end as length+1).

MUTATIONAL MASKS
    mutations (insertions, substitutions, and deletions and how that is addressed in downstream analysis). Substitutions do not alter the nature of the residue index.
    From the mutation site (nexus):
    In order to get the original residue index for efficient analysis of mutations
    if mutation == substitution:
    continue
    elif mutation == deletion:
    # compensate for mutation by reindexing every residue from the nexus (+1)
    elif mutation == insertion:
    # compensate for mutation by reindexing every residue from the nexus (-1) 

  For insertions/truncations at the termini of the amino acids:
  if the insertion is at the n-temrinus
  every residue index in the system needs to be readjsuted by the length of the insertions at the n-termini so that:
  new_index = index@ntermini - n_residues for every residue after n-termini insertion

  Deletions shift the index from a residue by 1. In analysis the residue index starting from the deletion need to be redefined by adding +1 to all residues starting from the deletion point in order to match back to the original numbers.

SOLVATION/SALT IONS
  - from the solvation geometry and size:
  - calculate volume of box (cpptraj output)
  - calculate charge on protein (cpptraj output)
  - calculate # salt ions on system

prep/
SIMULATION PARAMETERS
- Default parameters:
- Periodic boundary conditions 
- SHAKE algorithm
- Langevin thermostat for heating to target temperature (NVT)
- Berendsen barostat for constant pressure simulations (NPT)

Simulation parameters defined for each of these will be specified in different input scripts.
Vary by restraint masks depend on: number/index of protein residues, number/index of ligands.
Do not change these because these are the settings you used for your simulations.
Have input scripts for each stage as standalone files.

Current protocol works for one thing that you did, but could be changed if needed (you just need a way to track how)
Two ways in which you have done this: stagewise and oneshot, here is a summary of the protocols (so far)
  min/
  
  Five rounds of minimization with varying Steepest descent + Gradient algorithm (until LINMIN) restraints in the:
    1. All heavy atoms (everything but hydrogen) '!@H=' with a strong restraint (100kcal/mol)
    2. Protein heavy atoms '$restraint & !@H=' with a moderate restraint (50kcal/mol)
    3. Backbone protein atoms '$restraint@CA,N,C,O' (10kcal/mol)
    4. Ligand heavy atoms '$ligand & !@H=' (10kcal/mol)
    5. Unrestrained
  
  heat/
  Two rounds of heating at constant volume (250ps)
  Define target temperature (Langevin thermostat)
  Analysis script should look at the potential energy of the system

  equil/
  Two rounds of equilibration at constant pressure (250ps,varies)
  Define target pressure (1atm)

  prod/
  Three production replicas starting from the same equilibration point
  replicas/


data/
  processed/ (includes processed and dry trajectories for analysis)

  