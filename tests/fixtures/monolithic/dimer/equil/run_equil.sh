    #!/bin/bash
    module load amber

    echo 'Running requil'
    pmemd.cuda -O -i requil.mdin -o dimer_requil.mdout -p dimer_solvated.prmtop -c dimer_heat.rst -r dimer_requil.rst -ref dimer_heat.rst -inf dimer_requil.info -x dimer_requil.nc

    echo 'Running equil'
    pmemd.cuda -O -i equil.mdin -o dimer_equil.mdout -p dimer_solvated.prmtop -c dimer_requil.rst -r dimer_equil.rst -ref dimer_requil.rst -inf dimer_equil.info -x dimer_equil.nc
