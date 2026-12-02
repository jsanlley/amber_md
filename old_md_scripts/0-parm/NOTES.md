### `0-parm`: ligand and custom-residue parameterization

This stage uses Antechamber-family tools to process ligand information or another non-canonical small molecule. It supports both non-covalently bound small-molecule inhibitors and capped modified amino-acid residues used to model covalently bound inhibitors. It is only required when the system contains a ligand or modified residue that AMBER does not already parameterize.

- `run_antechamber.sh`: converts a ligand to Antechamber `.ac`, Prepgen `.prepin`, and Parmchk2 `.frcmod` files. Arguments are ligand basename, residue name, atom-type/force-field name, and input format.

- `run_parm_dimer.sh`: creates ligand parameters and a solvated dimer TLeap input. It uses fixed dimer ion counts and currently mixes parameter generation with system preparation.
- `run_parm_monomer.sh`: monomer counterpart of `run_parm_dimer.sh`; uses monomer ion counts. Its generated Antechamber helper is currently not executed.

- `run_parmchk2_gaff.sh`: fixed-name Parmchk2 wrapper using GAFF defaults.
- `run_parmchk2_parm10.sh`: fixed-name Parmchk2 wrapper using `parm10.dat`.
- `run_parmchk2_parm19.sh`: fixed-name Parmchk2 wrapper using `parm19.dat`.
- `run_prepgen.sh`: converts a fixed `.ac` file into a `.prepin` file using a fixed Prepgen model.
- `run_tleap_parm.sh`: loads protein, GAFF, and custom parameter files, checks a PDB, and writes an OFF library plus unsolvated topology and coordinates.

For covalent parameterization, this directory is missing a generator for the residue-specific `.mc` file used by `prepgen`. That file should be generated from the capped modified-residue model and kept with the other parameterization inputs. The future parameterization workflow should make this step explicit rather than relying on a manually supplied `.mc` file.

make_parm_cov.sh
make_parm_ncov.sh # non covalent parametrizart

missing:
1. extract ligand from pdb file (if not done yet)
- identify residue name and number for processing with antechamber
-if covalent:
    - cap the amino acid residue with ACE and NME residues at the N and C termini, respectively
    - generate .mc file from saved capped residue
    - parametrize capped amino acid/covalent complex (AM1-BCC/RESP)/ reparametrize with QMMRebind if needed
-if noncovalent:
