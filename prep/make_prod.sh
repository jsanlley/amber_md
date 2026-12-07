#!/bin/bash

# Write the AMBER production input and run scripts for the first replica (prep/prod/1).
#
# Production is NPT (Langevin + Berendsen barostat), run in PROD_SEGMENTS segments of PROD_NS
# each; segment 1 continues the end of equilibration (read in place from prep/equil), segment i
# continues segment i-1 (irest=1, ntx=5: coordinates, velocities and clock). The topology is read from parm/tleap (TOPOLOGY). Only the
# first PROD_ACTIVE_SEGMENTS segments are enabled; the rest are written commented out, to be
# enabled when the simulation is extended (README "Production").
#
#   prod.mdin        production input, shared by all segments
#   run_prod.sh      local run: the chained lines of all segments in one script (no wallclock)
#   run_prod.slurm   SLURM run (Delta; header from the SCHED_* config values): ONE segment per
#                    job, chosen by the job's first argument, because a chain of PROD_NS segments
#                    does not fit a cluster wallclock in one job. submit_prod.sh chains segments
#                    1..PROD_ACTIVE_SEGMENTS of a replica with --dependency=afterok. Replicas are
#                    independent (parallel, different Langevin seeds: ig = -1); the segments of
#                    one replica are sequential and form a single continuous trajectory.
#   process_prod.cpptraj   run at the end of the local run script, and on the cluster after the
#       last segment of the chain (each cluster segment writes its own thermo series first):
#       dat/<system>_prodN_{temp,press,dens,energy}.dat   thermo series per segment (replica folder)
#       and in model/processed/prod (PROCESSED/prod), from every PROD_PROCESS_STRIDE-th frame of
#       the active segments, autoimaged and fitted on FIT_MASK to the first frame, per replica
#       (rep<N>):
#       rmsd/dat/<system>_rep<N>_prod_rmsd.dat        heavy-atom RMSD vs the first frame
#       rmsf/dat/<system>_rep<N>_prod_rmsf.dat        backbone RMSF by residue (RMSF_MASK)
#       trajectories/<system>_rep<N>_prod_aligned{,_dry}.nc   solvated and dry (STRIP_MASK removed)
#       pdb/<system>_rep<N>_prod_{first,last,average}_dry.pdb, and
#       pdb/<system>_rep<N>_prod_every<PDB_FRAME_STRIDE>_dry.pdb   (multi-model)
#       and model/processed/<system>_dry.prmtop (DRY_PRMTOP), the topology of the dry files
#
# Paths: TOPOLOGY, PROCESSED and DRY_PRMTOP are written relative to a prep stage folder
# (prep/min, prep/heat, prep/equil; lib/common.sh). A replica folder (prep/prod/<rep>) is one
# level deeper, so this script prefixes the relative ones with '../'.
#
# Replicas: only prep/prod/1 is written. Copy it for more replicas, e.g. from prep/prod/:
#   cp -r 1 2
#   cp -r 1 3
# The replica number N is the folder name, read when the run script runs and passed to cpptraj
# as the variable REP ('set REP = N' in front of process_prod.cpptraj), so copies need no edits.
#
# Generates only; the run scripts are executed (or submitted) separately.
#
# Usage: prep/make_prod.sh [-f|--force] <system.conf> [out_dir]
#   out_dir   default: prep/prod/1 (relative to the current directory, i.e. the model directory)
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

# one level deeper than a prep stage folder (see 'Paths' above); absolute paths are kept
deeper() {
    if [[ $1 == /* ]]; then echo "$1"; else echo "../$1"; fi
}
TOPOLOGY=$(deeper "$TOPOLOGY")
PROCESSED=$(deeper "$PROCESSED")
DRY_PRMTOP=$(deeper "$DRY_PRMTOP")

out=${2:-prep/prod/1}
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
    local i prev=../../equil/equil prefix
    for ((i = 1; i <= PROD_SEGMENTS; i++)); do
        prefix=""
        [[ $i -gt $PROD_ACTIVE_SEGMENTS ]] && prefix="#"
        echo "$prefix$(pmemd_line prod.mdin "prod$i" "$prev" 1)"
        prev=prod$i
    done
}

# cpptraj script, over the active segments: temperature, pressure, density and energies of each
# segment; autoimaged trajectory (every PROD_PROCESS_STRIDE-th frame) aligned on FIT_MASK, with
# the heavy-atom RMSD, RMSF, solvated and dry trajectories and dry pdbs. When more segments are
# enabled, regenerate with PROD_ACTIVE_SEGMENTS raised. '$REP' is a cpptraj variable (replica).
s=$SYSTEM_NAME
p=$PROCESSED/prod
r="${s}_rep\$REP"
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
    echo "# 2. autoimage and align the production trajectory to its first frame (heavy-atom RMSD,"
    echo "#    backbone RMSF), solvated and dry, with the dry average structure"
    cpptraj_process "$p/trajectories/${r}_prod_aligned.nc" "$p/trajectories/${r}_prod_aligned_dry.nc" \
        "$p/rmsd/dat/${r}_prod_rmsd.dat" "$p/rmsf/dat/${r}_prod_rmsf.dat" \
        "$p/pdb/${r}_prod_average_dry.pdb" "${trajins[@]}"
    echo
    echo "# 3. dry pdbs: first and last frame, and every ${PDB_FRAME_STRIDE}th frame (multi-model)"
    cpptraj_dry_parm
    cpptraj_dry_frames "$p/trajectories/${r}_prod_aligned_dry.nc" "$p/pdb/${r}_prod_first_dry.pdb" "1 1"
    cpptraj_dry_frames "$p/trajectories/${r}_prod_aligned_dry.nc" "$p/pdb/${r}_prod_last_dry.pdb" lastframe
    cpptraj_dry_frames "$p/trajectories/${r}_prod_aligned_dry.nc" \
        "$p/pdb/${r}_prod_every${PDB_FRAME_STRIDE}_dry.pdb" "1 last $PDB_FRAME_STRIDE" model
} > "$out/process_prod.cpptraj"

# process_lines: run the processing at the end of a run script
process_lines() {
    echo
    echo "# Run analysis script to process the production trajectory (replica number = folder name)"
    echo "mkdir -p dat"
    processed_dirs prod
    echo "rep=\$(basename \"\$PWD\")"
    echo "{ echo \"set REP = \$rep\"; cat process_prod.cpptraj; } | cpptraj"
}

# prod_slurm_segments: the SLURM script runs ONE segment per job, chosen by the job's first
# argument, because a chain of PROD_NS segments does not fit a cluster wallclock in one job.
# submit_prod.sh chains segments 1..PROD_ACTIVE_SEGMENTS of a replica with --dependency=afterok,
# so each job continues the previous segment's coordinates, velocities and clock (irest=1) and the
# segments of one replica form a single continuous trajectory. The local run_prod.sh keeps the
# chained lines of all segments in one script instead, where there is no wallclock.
prod_slurm_segments() {
    local i prev=../../equil/equil
    echo "# One production segment per job: the segment number is the first argument (default 1)."
    echo "# Segment 1 continues equilibration; segment i continues segment i-1 (irest=1, ntx=5:"
    echo "# coordinates, velocities and clock), so the segments of a replica are one trajectory."
    echo "seg=\${1:-1}"
    echo
    echo "case \$seg in"
    for ((i = 1; i <= PROD_SEGMENTS; i++)); do
        echo "    $i) $(pmemd_line prod.mdin "prod$i" "$prev" 1) ;;"
        prev=prod$i
    done
    echo "    *) echo \"segment \$seg is not in 1-$PROD_SEGMENTS: regenerate with a larger PROD_SEGMENTS\" >&2; exit 2 ;;"
    echo "esac"
}

# prod_slurm_process: after every segment, that segment's thermodynamic series, so a chain can be
# checked after its first segment instead of only after the last; after the final segment of the
# chain, the full-trajectory pass of process_prod.cpptraj (concatenation, RMSD, RMSF, dry pdbs)
# over the PROD_ACTIVE_SEGMENTS segments it is written for.
prod_slurm_process() {
    local s=$SYSTEM_NAME
    echo
    echo "# This segment's temperature, pressure, density and energies (mdout -> dat/)"
    echo "mkdir -p dat"
    echo "cpptraj << CPPTRAJ"
    echo "readdata ${s}_prod\${seg}.mdout name prod\$seg"
    echo "writedata dat/${s}_prod\${seg}_temp.dat prod\$seg[TEMP]"
    echo "writedata dat/${s}_prod\${seg}_press.dat prod\$seg[PRESS]"
    echo "writedata dat/${s}_prod\${seg}_dens.dat prod\$seg[Density]"
    echo "writedata dat/${s}_prod\${seg}_energy.dat prod\$seg[Etot] prod\$seg[EPtot]"
    echo "CPPTRAJ"
    echo
    echo "# The last segment of the chain also processes the whole trajectory (replica number ="
    echo "# folder name), over the $PROD_ACTIVE_SEGMENTS segments process_prod.cpptraj was written for"
    echo "if [[ \$seg -eq $PROD_ACTIVE_SEGMENTS ]]; then"
    processed_dirs prod | sed 's/^/    /'
    echo "    rep=\$(basename \"\$PWD\")"
    echo "    { echo \"set REP = \$rep\"; cat process_prod.cpptraj; } | cpptraj"
    echo "fi"
}

# Local run script
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "set -euo pipefail"
    echo "$LOCAL_ENV_SETUP"
    echo
    prod_lines
    process_lines
    echo
    echo "# Plot the data files (dat/*.dat -> plots/*.png, here and in processed/prod/{rmsd,rmsf})"
    plot_line . "$PROCESSED/prod/rmsd" "$PROCESSED/prod/rmsf"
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
    prod_slurm_segments
    prod_slurm_process
} > "$out/run_prod.slurm"

echo "production inputs written to $out (segments 1-$PROD_SEGMENTS, $PROD_ACTIVE_SEGMENTS enabled)"
echo "  run_prod.slurm runs one segment per job; submit_prod.sh chains 1-$PROD_ACTIVE_SEGMENTS per replica"
echo "for more replicas, copy it: cp -r $out <replica dir>"
