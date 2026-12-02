    #!/bin/bash
    module load amber

    echo 'Running rheat'
    pmemd.cuda -O -i rheat.mdin -o dimer_rheat.mdout -p dimer_solvated.prmtop -c dimer_min5.rst -r dimer_rheat.rst -ref dimer_min5.rst -inf dimer_rheat.info -x dimer_rheat.nc

    echo 'Running heat'
    pmemd.cuda -O -i heat.mdin -o dimer_heat.mdout -p dimer_solvated.prmtop -c dimer_rheat.rst -r dimer_heat.rst -ref dimer_rheat.rst -inf dimer_heat.info -x dimer_heat.nc
