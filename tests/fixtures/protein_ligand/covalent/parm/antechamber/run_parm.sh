#!/bin/bash

# Run antechamber on capped ligand pdb file
module load amber

# Remove conect records from ligand file
grep -v "CONECT" LIG_capped.pdb > LIG_capped_clean.pdb
mv LIG_capped_clean.pdb LIG_capped.pdb

echo 'Running antechamber...'
antechamber -fi pdb -fo ac -i LIG_capped.pdb -o LIG_capped.ac -at amber -rn LIG -nc 0 -c bcc
wait

# Check for DU atoms in .ac file (must be renamed with appropriate .ac file)
echo 'Checking for DU atoms in .ac file'
grep 'DU' LIG_capped.ac

# Command to replace DU atoms with appropriate atom type (if necessary)
# sed 's/DU/N2/g' LIG_capped.ac > LIG_capped_N2.ac

# Create .prepin file using .mc file
prepgen -i LIG_capped.ac -o LIG_capped.prepin -m LIG_capped.mc -rn LIG

# Create .frcmod files (gaff and ff19SB)
parmchk2 -i LIG_capped.ac -f ac -o LIG_capped_gaff.frcmod
parmchk2 -i LIG_capped.ac -f ac -o LIG_capped_ff19SB.frcmod -a Y -p $AMBERHOME/dat/leap/parm/parm10.dat

# Copy frcmod and prepin files to tleap directory
cp *frcmod* ../tleap
cp *prepin ../tleap

