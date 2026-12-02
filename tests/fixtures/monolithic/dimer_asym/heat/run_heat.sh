    #!/bin/bash
    module load amber

    echo 'Running rheat'
    pmemd.cuda -O -i rheat.mdin -o dimer_asym_rheat.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_min5.rst -r dimer_asym_rheat.rst -ref dimer_asym_min5.rst -inf dimer_asym_rheat.info -x dimer_asym_rheat.nc

    echo 'Running heat'
    pmemd.cuda -O -i heat.mdin -o dimer_asym_heat.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_rheat.rst -r dimer_asym_heat.rst -ref dimer_asym_rheat.rst -inf dimer_asym_heat.info -x dimer_asym_heat.nc
