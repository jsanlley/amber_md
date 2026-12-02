    #!/bin/bash
    module load amber

    pmemd.cuda -O -i prod.mdin -o dimer_prod1.mdout -p dimer_solvated.prmtop -c dimer_equil.rst -r dimer_prod1.rst -ref dimer_equil.rst -inf dimer_prod1.info -x dimer_prod1.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_prod2.mdout -p dimer_solvated.prmtop -c dimer_prod1.rst -r dimer_prod2.rst -ref dimer_prod1.rst -inf dimer_prod2.info -x dimer_prod2.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_prod3.mdout -p dimer_solvated.prmtop -c dimer_prod2.rst -r dimer_prod3.rst -ref dimer_prod2.rst -inf dimer_prod3.info -x dimer_prod3.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_prod4.mdout -p dimer_solvated.prmtop -c dimer_prod3.rst -r dimer_prod4.rst -ref dimer_prod3.rst -inf dimer_prod4.info -x dimer_prod4.nc
