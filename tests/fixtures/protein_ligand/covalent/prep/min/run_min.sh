#!/bin/bash
module load amber

echo 'Running minimization 1/5'
pmemd.cuda -O -i min1.mdin -o sys_min1.mdout -p sys_solvated.prmtop -c sys_solvated.inpcrd -r sys_min1.rst -ref sys_solvated.inpcrd -inf sys_min1.info

echo 'Running minimization 2/5'
pmemd.cuda -O -i min2.mdin -o sys_min2.mdout -p sys_solvated.prmtop -c sys_min1.rst -r sys_min2.rst -ref sys_min1.rst -inf sys_min2.info

echo 'Running minimization 3/5'
pmemd.cuda -O -i min3.mdin -o sys_min3.mdout -p sys_solvated.prmtop -c sys_min2.rst -r sys_min3.rst -ref sys_min2.rst -inf sys_min3.info

echo 'Running minimization 4/5'
pmemd.cuda -O -i min4.mdin -o sys_min4.mdout -p sys_solvated.prmtop -c sys_min3.rst -r sys_min4.rst -ref sys_min3.rst -inf sys_min4.info

echo 'Running minimization 5/5'
pmemd.cuda -O -i min5.mdin -o sys_min5.mdout -p sys_solvated.prmtop -c sys_min4.rst -r sys_min5.rst -ref sys_min4.rst -inf sys_min5.info
wait

# Copy necessary files to heating directory
cp *solvated.prmtop ../heat 
cp *min5.rst ../heat

# Create a representative pdb file of minimized strucure
ambpdb -p sys_solvated.prmtop -c sys_min5.rst > sys_minimized.pdb

# Run analysis script to visualize extent of minimization
# TBD
