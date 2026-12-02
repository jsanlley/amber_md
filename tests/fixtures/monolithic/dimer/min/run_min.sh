    #!/bin/bash
    module load amber

    pmemd.cuda -O -i min1.mdin -o dimer_min1.mdout -p dimer_solvated.prmtop -c dimer_solvated.inpcrd -r dimer_min1.rst -ref dimer_solvated.inpcrd -inf dimer_min1.info
    pmemd.cuda -O -i min2.mdin -o dimer_min2.mdout -p dimer_solvated.prmtop -c dimer_min1.rst -r dimer_min2.rst -ref dimer_min1.rst -inf dimer_min2.info 
    pmemd.cuda -O -i min3.mdin -o dimer_min3.mdout -p dimer_solvated.prmtop -c dimer_min2.rst -r dimer_min3.rst -ref dimer_min2.rst -inf dimer_min3.info
    pmemd.cuda -O -i min4.mdin -o dimer_min4.mdout -p dimer_solvated.prmtop -c dimer_min3.rst -r dimer_min4.rst -ref dimer_min3.rst -inf dimer_min4.info
    pmemd.cuda -O -i min5.mdin -o dimer_min5.mdout -p dimer_solvated.prmtop -c dimer_min4.rst -r dimer_min5.rst -ref dimer_min4.rst -inf dimer_min5.info
