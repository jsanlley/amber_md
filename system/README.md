# Test system: MPro + nirmatrelvir (covalent)

A real system for running the whole amber_md pipeline end to end: SARS-CoV-2 main protease
monomer (PDB 7VH8, 306 residues) with nirmatrelvir covalently bound to Cys145. The inhibitor and
Cys145 are parametrized together as one custom amino acid, NRM. Stage lengths are shortened
(`mpro_nirm_monomer.conf`), so every stage runs in minutes and its processing can be checked.

## Files
| file | what it is |
|---|---|
| `mpro_nirm_monomer.pdb` | starting structure (HID/HIE assigned, NRM at residue 145) |
| `nrm_145.pdb` | NRM capped with ACE/NME (CONECT records kept; stripped before antechamber) |
| `nrm_145.mc` | prepgen main-chain file: head N, tail C, main chain CA, the 12 cap atoms omitted (ACE C27 O6 C28 H39-41, NME N7 H38 C29 H42-44, from the CONECT records) |
| `mpro_nirm_monomer.conf` | system config + short test lengths |
| `reference/nrm_145/` | the original parametrization (`.prepin`, `.frcmod`, `.frcmod1` AMBER types, `.frcmod2` gaff), to compare the regenerated files against |

The inputs were copied from
`data/mpro/mpro-trajectories/mpro_nirm/mpro_nirm_monomer` (`mpro_nirm_monomer.pdb` and `nrm_145/`).
`nrm_145.mc` was not on disk; it was reconstructed and is checked by regenerating the prepin.

## Run
From this folder:
```bash
../make_md.sh mpro_nirm_monomer.pdb mpro_nirm_monomer.conf   # model folder + every stage's inputs
cd mpro_nirm_monomer
./parm/run_parm.sh            # antechamber/prepgen/parmchk2, test solvation -> ions, build (~7 min)
./prep/run_prep.sh            # min -> heat -> equil, each followed by its processing (GPU)
cd prod/1 && ./run_prod.sh    # 1 ns production + processing (GPU)
```
The model folder `mpro_nirm_monomer/` is generated and not committed (`.gitignore`). To start
over, remove it and run `make_md.sh` again.

## What to check
- **parm**: `parm/antechamber/nrm_145.prepin` vs `reference/nrm_145/nrm_145.prepin`; the
  frcmods vs the reference ones; the ion counts printed by `run_parm.sh`; `Errors = 0` in the build.
- **prep**: `prep/min/dat` (energy going down), `prep/heat/dat` (temperature reaching 310 K),
  `prep/equil/dat` (density, pressure, heavy-atom RMSD), and the `minimized`, `heated`,
  `equilibrated` pdbs.
- **prod**: `prod/1/dat` (thermo, RMSD) and `prod/1/mpro_nirm_monomer_prod_aligned.nc`.
