    #!/bin/bash
    #SBATCH --job-name=job_0_0
    #SBATCH --output=dimer_asym_prod_rep_run_abv_%j.out
    #SBATCH --partition=gpuA100x4
    #SBATCH --mem=16g
    #SBATCH --nodes=1
    #SBATCH --ntasks-per-node=1
    #SBATCH --cpus-per-task=4
    #SBATCH --constraint="scratch"
    #SBATCH --gpus-per-node=1
    #SBATCH --gpu-bind=closest
    #SBATCH --account=kif-delta-gpu
    #SBATCH --no-requeue
    #SBATCH -t 42:00:00

    set -xv
    source $HOME/.bashrc
    conda activate amber

    pmemd.cuda -O -i prod.mdin -o dimer_asym_prod1.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_equil.rst -r dimer_asym_prod1.rst -ref dimer_asym_equil.rst -inf dimer_asym_prod1.info -x dimer_asym_prod1.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_asym_prod2.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_prod1.rst -r dimer_asym_prod2.rst -ref dimer_asym_prod1.rst -inf dimer_asym_prod2.info -x dimer_asym_prod2.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_asym_prod3.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_prod2.rst -r dimer_asym_prod3.rst -ref dimer_asym_prod2.rst -inf dimer_asym_prod3.info -x dimer_asym_prod3.nc
    #pmemd.cuda -O -i prod.mdin -o dimer_asym_prod4.mdout -p dimer_asym_solvated.prmtop -c dimer_asym_prod3.rst -r dimer_asym_prod4.rst -ref dimer_asym_prod3.rst -inf dimer_asym_prod4.info -x dimer_asym_prod4.nc
