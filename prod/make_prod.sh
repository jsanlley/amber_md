#!/bin/bash

# Write the AMBER production input and run scripts for the first replica (prod/1).
#
# Production is NPT (Langevin + Berendsen barostat), run in PROD_SEGMENTS segments of PROD_NS
# each; segment 1 continues the end of equilibration (read in place from prep/equil), segment i
# continues segment i-1 (irest=1, ntx=5: coordinates, velocities and clock). The topology is read from parm/tleap (TOPOLOGY). Only the
# first PROD_ACTIVE_SEGMENTS segments are enabled; the rest are written commented out, to be
# enabled when the simulation is extended (README "Production").
#
#   prod.mdin        production input, shared by all segments
#   run_prod.sh      local run
#   run_prod.slurm   SLURM run (Delta; header from the SCHED_* config values)
#
# Replicas: only prod/1 is written. Copy it for more replicas, e.g. from prod/:
#   cp -r 1 2
#   cp -r 1 3
#
# Generates only; the run scripts are executed (or submitted) separately.
#
# Usage: prod/make_prod.sh [-f|--force] <system.conf> [out_dir]
#   out_dir   default: prod/1 (relative to the current directory, i.e. the model directory)
#   --force   overwrite files in an out_dir that was already generated

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"
source "$(dirname "$0")/../lib/process.sh"

usage() {
    echo "Usage: $0 [-f|--force] <system.conf> [out_dir]" >&2
    exit 2
}

force=0
if [[ ${1:-} == -f || ${1:-} == --force ]]; then
    force=1
    shift
fi
[[ $# -ge 1 && $# -le 2 ]] || usage

load_config "$1"
require_int PROD_SEGMENTS "$PROD_SEGMENTS"
require_int PROD_ACTIVE_SEGMENTS "$PROD_ACTIVE_SEGMENTS"
require_int PROD_PROCESS_STRIDE "$PROD_PROCESS_STRIDE"
[[ $PROD_SEGMENTS -ge 1 ]] || die "PROD_SEGMENTS must be at least 1"
[[ $PROD_ACTIVE_SEGMENTS -le $PROD_SEGMENTS ]] ||
    die "PROD_ACTIVE_SEGMENTS ($PROD_ACTIVE_SEGMENTS) cannot exceed PROD_SEGMENTS ($PROD_SEGMENTS)"

out=${2:-prod/1}
make_stage_dir "$out" "$force" || exit 0

nstlim=$(steps_from_ps "$((PROD_NS * 1000))")
nprint=$(steps_from_ps "$PROD_PRINT_PS")
nwrite=$(steps_from_ps "$PROD_WRITE_PS")
nframes=$((nstlim / nwrite))

# Production input
cat > "$out/prod.mdin" << EOF
#Run ${PROD_NS}ns of NPT production
 &cntrl
  imin=0, ! flag to run md or minimization (p.340)
  ntx=5,   ! option to read initial coordinates (p.341),
  irest=1,! flag to restart a simulation anew or from a previous run (p.341): continue the previous run's velocities and clock
  ntt=3, ! temperature regulation method in thermostat scheme (Langevin) (p.345)
  temp0=$TEMP,! reference temperature at which the system is kept (p.346)
  gamma_ln=5.0, ! collision frequency (pg. 347)
  dt=$DT, ! timestep in picoseconds (p.344)
  ntc=2, ! apply bond constraints using SHAKE (p. 349)
  ntf=2, ! force evaluation if SHAKE is not used (p. 360)
  ntb=2,  ! apply periodic boundary conditions to non-bonded int (p.360)
  ntp=1,  ! constant pressure dynamics (p.348)
  iwrap = 1, ! re-center atoms (p. 369 amber 22)
  barostat=1, ! Berendsen barostat (p.348)
  cut=10.0, ! nonbonded cutoff in Å (p.360)
  nstlim=$nstlim, ! ${PROD_NS}ns number of MD steps to be performed (p.344)
  ntpr=$nprint, ! ${PROD_PRINT_PS}ps write to mdout and mdinfo files (p.342)
  nscm=1000, ! removal of transaltional and rotational center of mass (p. 344)
  ntwx=$nwrite, ! ${PROD_WRITE_PS}ps write $nframes frames coordinates to nc file (p.342)
  ntwr=$nwrite, ! ${PROD_WRITE_PS}ps write rst file
/
EOF

# prod_lines: the chained pmemd.cuda commands for all segments; segments after
# PROD_ACTIVE_SEGMENTS are commented out
prod_lines() {
    local i prev=../../prep/equil/equil prefix
    for ((i = 1; i <= PROD_SEGMENTS; i++)); do
        prefix=""
        [[ $i -gt $PROD_ACTIVE_SEGMENTS ]] && prefix="#"
        echo "$prefix$(pmemd_line prod.mdin "prod$i" "$prev" 1)"
        prev=prod$i
    done
}

# cpptraj script, over the active segments: temperature, pressure, density and energies of each
# segment; autoimaged trajectory (every PROD_PROCESS_STRIDE-th frame) aligned on FIT_MASK, with
# the heavy-atom RMSD. When more segments are enabled, regenerate with PROD_ACTIVE_SEGMENTS raised.
s=$SYSTEM_NAME
{
    echo "# 1. temperature, pressure, density and energies over the production segments"
    trajins=()
    for ((i = 1; i <= PROD_ACTIVE_SEGMENTS; i++)); do
        cpptraj_readdata "prod$i"
        cpptraj_writedata "dat/${s}_prod${i}_temp.dat" "prod$i" TEMP
        cpptraj_writedata "dat/${s}_prod${i}_press.dat" "prod$i" PRESS
        cpptraj_writedata "dat/${s}_prod${i}_dens.dat" "prod$i" Density
        cpptraj_writedata "dat/${s}_prod${i}_energy.dat" "prod$i" Etot EPtot
        trajins+=("trajin ${s}_prod$i.nc 1 last $PROD_PROCESS_STRIDE")
    done
    echo
    echo "# 2. autoimage and align the production trajectory (heavy-atom RMSD vs the first frame)"
    cpptraj_align "${s}_prod_aligned.nc" "dat/${s}_rmsd_prod.dat" "${trajins[@]}"
} > "$out/process_prod.cpptraj"

# process_lines: run the processing at the end of a run script
process_lines() {
    echo
    echo "# Run analysis script to process the production trajectory"
    echo "mkdir -p dat"
    echo "cpptraj -i process_prod.cpptraj"
}

# Local run script
{
    echo "#!/bin/bash"
    echo
    echo "set -euo pipefail"
    echo "$LOCAL_ENV_SETUP"
    echo
    prod_lines
    process_lines
    echo
    echo "# Plot the data files (dat/*.dat -> plots/*.png)"
    plot_line
} > "$out/run_prod.sh"
chmod +x "$out/run_prod.sh"

# SLURM run script. The environment is loaded before 'set -euo pipefail', because
# ~/.bashrc and 'conda activate' can reference unset variables.
{
    cat << EOF
#!/bin/bash
#SBATCH --job-name=$SCHED_JOB_NAME
#SBATCH --output=$SCHED_OUTPUT
#SBATCH --partition=$SCHED_PARTITION
#SBATCH --mem=$SCHED_MEM
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=$SCHED_CPUS
#SBATCH --constraint="scratch"
#SBATCH --gpus-per-node=1
#SBATCH --gpu-bind=closest
#SBATCH --account=$SCHED_ACCOUNT
#SBATCH --no-requeue
#SBATCH -t $SCHED_WALLTIME

set -xv
$SLURM_ENV_SETUP

set -euo pipefail

EOF
    prod_lines
    process_lines
} > "$out/run_prod.slurm"

echo "production inputs written to $out (segments 1-$PROD_SEGMENTS, $PROD_ACTIVE_SEGMENTS enabled)"
echo "for more replicas, copy it: cp -r $out <replica dir>"
