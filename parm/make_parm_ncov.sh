#!/bin/bash

# PART 1: OBTAIN VARIABLES
$salt=calculate-salt.sh  # number obtained from running this script will be used as the tleap input.
$charge=calculate-charge.sh

#PART 2: PARAMETRIZE LIGAND
cat > run_antechamber.sh << EOF
#!/bin/bash

echo 'Running antechamber...'
antechamber -i $2.pdb -fi pdb -o $2.mol2 -fo mol2 -c bcc -s 0 -nc 0
wait

echo 'Generating prepin files using parmchk2...'
parmchk2 -i $2.mol2 -f mol2 -o $2.frcmod
echo 'Done!'
wait
EOF

#PART 3: GENERATE LIGAND FILES (.lib)
cat > tleap_lib.in << EOF
source leaprc.protein.ff19SB
source leaprc.gaff

loadamberparams $2.frcmod
$2 = loadmol2 $2.mol2

saveoff $2 $2.lib
saveamberparm $2 $2.prmtop $2.rst7
quit
EOF

#PART 4: Prepare ligand-bound model
cat > tleap_build.in << EOF
source leaprc.gaff
source leaprc.water.opc
source leaprc.protein.ff19SB

loadamberparams $2.frcmod
loadoff $2.lib

MPRO = loadpdb $1.pdb
solvateoct MPRO OPCBOX 10 iso

addionsrand MPRO Na+ $salt Cl- $salt           #0.150M salt conc, default for this protein
addionsrand MPRO Na+ $charge

saveoff MPRO $1_solvated.lib                     #save off files
saveamberparm MPRO $1_solvated.prmtop $1_solvated.inpcrd       #save parm
savepdb MPRO $1_solvated.pdb                           #save pdb

quit
EOF

#load amber
module load amber
. run_antechamber.sh
tleap -f tleap_lib.in
tleap -f tleap_build.in

