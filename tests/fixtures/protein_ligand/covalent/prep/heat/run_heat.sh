#!/bin/bash
module load amber

echo 'Running rheat'
pmemd.cuda -O -i rheat.mdin -o sys_rheat.mdout -p sys_solvated.prmtop -c sys_min5.rst -r sys_rheat.rst -ref sys_min5.rst -inf sys_rheat.info -x sys_rheat.nc

echo 'Running heat'
pmemd.cuda -O -i heat.mdin -o sys_heat.mdout -p sys_solvated.prmtop -c sys_rheat.rst -r sys_heat.rst -ref sys_rheat.rst -inf sys_heat.info -x sys_heat.nc
wait

# Copy necessary files to the equilibration directory
cp *solvated.prmtop ../equil
cp *_heat.rst ../equil

# Create pdb file of the representative strucutre
ambpdb -p sys_solvated.prmtop -c sys_heat.rst > sys_heated.pdb

# Run analysis script to check heating parameters
# TBD
