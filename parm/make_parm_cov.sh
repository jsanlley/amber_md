#!/bin/bash
# $1 protein_ligand_state
# $2 ligand_capped

$salt=calculate-salt.sh  # number obtained from running this script will be used as the tleap input.
$charge=calculate-charge.sh

cat > run_antechamber.sh << EOF
#!/bin/bash

echo "Generating .mc file from capped amino acid..."
# missing (this is currently done manually)

echo 'Running antechamber on capped amino acid...'
antechamber -i $2.pdb -fi pdb -o $2.ac -fo ac -c bcc -s 0 -nc 0
wait

echo 'Generating prepin files using parmchk2...'
prepgen -i $2.ac -o $2.prepin -m nrm_145.mc -rn NRM
wait

echo 'Generating .frcmod files to assemble system...'
parmchk2 -i $2.prepin -f prepi -o $2_gaff.frcmod -a Y # in case gaff does not work try parm10/parm19
#parmchk2 -i $2.prepin -f prepi -o $2_parm10.frcmod -a Y -p $AMBERHOME/dat/leap/parm/parm10.dat
#parmchk2 -i $2.prepin -f prepi -o $2_parm19.frcmod -a Y -p $AMBERHOME/dat/leap/parm/parm19.dat
wait
EOF

#name = mpro_nrm_capped_gaff_pdb
cat > tleap_lib.in << EOF
source leaprc.protein.ff14SB
source leaprc.gaff
loadamberprep $2.prepin
loadamberparams $2.frcmod

MPRO = $1.pdb

saveoff MPRO $1.lib
saveamberparm MPRO $1.prmtop $1.rst7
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

module load amber
. run_antechamber.sh
tleap -f tleap_lib.in
tleap -f tleap_build.in