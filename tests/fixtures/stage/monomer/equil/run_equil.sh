#!/bin/bash
module load amber

echo 'Running requil'
pmemd.cuda -O -i requil.mdin -o sys_requil.mdout -p sys_solvated.prmtop -c sys_heat.rst -r sys_requil.rst -ref sys_heat.rst -inf sys_requil.info -x sys_requil.nc

echo 'Running equil'
pmemd.cuda -O -i equil.mdin -o sys_equil.mdout -p sys_solvated.prmtop -c sys_requil.rst -r sys_equil.rst -ref sys_requil.rst -inf sys_equil.info -x sys_equil.nc

wait
cpptraj -i combine_equil.cpptraj
