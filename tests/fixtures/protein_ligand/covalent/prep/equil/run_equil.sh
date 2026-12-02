#!/bin/bash
module load amber

echo 'Running requil'
pmemd.cuda -O -i requil.mdin -o sys_requil.mdout -p sys_solvated.prmtop -c sys_heat.rst -r sys_requil.rst -ref sys_heat.rst -inf sys_requil.info -x sys_requil.nc

echo 'Running equil'
pmemd.cuda -O -i equil.mdin -o sys_equil.mdout -p sys_solvated.prmtop -c sys_requil.rst -r sys_equil.rst -ref sys_requil.rst -inf sys_equil.info -x sys_equil.nc

wait

# Copy restart file from equilibration to production directory
cp *_equil.rst ../../prod/1
cp *solvated.prmtop ../../prod/1

# Create pdb file of the representative strucutre
ambpdb -p sys_solvated.prmtop -c sys_equil.rst > sys_equilibrated.pdb

# Run analysis script to check equilibration
cpptraj -i process_equil.cpptraj
# TBD

