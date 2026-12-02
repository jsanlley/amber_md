    #!/bin/bash
    module load amber

    pmemd.cuda -O -i min1.mdin -o dimer_asym_min1.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_solvated.inpcrd -r dimer_asym_min1.rst -ref dimer_asym_solvated.inpcrd -inf dimer_asym_min1.info
    pmemd.cuda -O -i min2.mdin -o dimer_asym_min2.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_min1.rst -r dimer_asym_min2.rst -ref dimer_asym_min1.rst -inf dimer_asym_min2.info 
    pmemd.cuda -O -i min3.mdin -o dimer_asym_min3.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_min2.rst -r dimer_asym_min3.rst -ref dimer_asym_min2.rst -inf dimer_asym_min3.info
    pmemd.cuda -O -i min4.mdin -o dimer_asym_min4.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_min3.rst -r dimer_asym_min4.rst -ref dimer_asym_min3.rst -inf dimer_asym_min4.info
    pmemd.cuda -O -i min5.mdin -o dimer_asym_min5.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_min4.rst -r dimer_asym_min5.rst -ref dimer_asym_min4.rst -inf dimer_asym_min5.info
