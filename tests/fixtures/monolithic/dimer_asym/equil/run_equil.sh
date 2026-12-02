    #!/bin/bash
    module load amber

    echo 'Running requil'
    pmemd.cuda -O -i requil.mdin -o dimer_asym_requil.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_heat.rst -r dimer_asym_requil.rst -ref dimer_asym_heat.rst -inf dimer_asym_requil.info -x dimer_asym_requil.nc

    echo 'Running equil'
    pmemd.cuda -O -i equil.mdin -o dimer_asym_equil.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_requil.rst -r dimer_asym_equil.rst -ref dimer_asym_requil.rst -inf dimer_asym_equil.info -x dimer_asym_equil.nc
