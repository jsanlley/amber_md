#!/bin/bash
module load amber

pmemd.cuda -O -i prod.mdin -o sys_prod1.mdout -p sys_solvated.prmtop -c sys_equil.rst -r sys_prod1.rst -ref sys_equil.rst -inf sys_prod1.info -x sys_prod1.nc
#pmemd.cuda -O -i prod.mdin -o sys_prod2.mdout -p sys_solvated.prmtop -c sys_prod1.rst -r sys_prod2.rst -ref sys_prod1.rst -inf sys_prod2.info -x sys_prod2.nc
#pmemd.cuda -O -i prod.mdin -o sys_prod3.mdout -p sys_solvated.prmtop -c sys_prod2.rst -r sys_prod3.rst -ref sys_prod2.rst -inf sys_prod3.info -x sys_prod3.nc
#pmemd.cuda -O -i prod.mdin -o sys_prod4.mdout -p sys_solvated.prmtop -c sys_prod3.rst -r sys_prod4.rst -ref sys_prod3.rst -inf sys_prod4.info -x sys_prod4.nc
