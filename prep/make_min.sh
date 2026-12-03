#!/bin/bash

# Write the AMBER minimization inputs and run script for a system (prep/min).
#
# Five rounds of steepest-descent + conjugate-gradient minimization (README "Minimization"):
#   min1  all heavy atoms        (!@H=)               100 kcal/mol
#   min2  protein heavy atoms    (MIN_PROTEIN_MASK)    50 kcal/mol
#   min3  protein backbone       (MIN_BACKBONE_MASK)   10 kcal/mol
#   min4  ligand heavy atoms     (MIN_LIGAND_MASK)     10 kcal/mol   skipped for apo systems
#   min5  unrestrained
# Each round starts from the restart of the previous one (min1 from <system>_solvated.inpcrd).
# Masks come from the system config (see config/example.conf, lib/common.sh derive_defaults).
#
# Generates only; run_min.sh is executed separately.
#
# Usage: prep/make_min.sh [-f|--force] <system.conf> [out_dir]
#   out_dir   default: prep/min (relative to the current directory, i.e. the model directory)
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
out=${2:-prep/min}
make_stage_dir "$out" "$force" || exit 0

# write_restrained_min <file> <title> <restraint_wt> <restraintmask> <mask comment>
# Restrained minimization round: 500 cycles, switching from steepest descent to
# conjugate gradient after ncyc cycles.
write_restrained_min() {
    cat > "$1" << EOF
#$2
 &cntrl
  imin=1, ! flag to run md or minimization (p.340)
  ntx=1,  ! option to read initial coordinates (p.341)
  irest=0, ! flag to restart a simulation anew or from a previous run (p.341)
  ntpr=50, ! write to mdout and mdinfo files (p.342)
  ntr=1, ! flag for applying potential harmonic restraints (for restrained systems) (p.343)
  restraint_wt=$3, ! kcal/mol restraint weight (p.344)
  restraintmask='$4', ! $5 (p.344)
  maxcyc=500, ! minimum number of minimizaion cycles (p.344)
  ntmin=1, ! flag for the method of minimization (p.344)
  ncyc=500, ! switching from steepest descent to conjugate gradient (p.344)
/
EOF
}

# Restrained rounds (min4 only when there is a ligand)
stages=(min1 min2 min3)
write_restrained_min "$out/min1.mdin" "strong minimization on non hydrogen atoms" \
    100.0 '!@H=' "strong restraint on all non-hydrogen atoms"
write_restrained_min "$out/min2.mdin" "moderate minimization on protein atoms" \
    50.0 "$MIN_PROTEIN_MASK" "moderate restraint on protein non-hydrogen atoms"
write_restrained_min "$out/min3.mdin" "soft minimization on backbone heavy atoms" \
    10.0 "$MIN_BACKBONE_MASK" "soft restraint on protein backbone atoms"
if [[ -n $MIN_LIGAND_MASK ]]; then
    write_restrained_min "$out/min4.mdin" "soft minimization on ligand heavy atoms" \
        10.0 "$MIN_LIGAND_MASK" "soft restraint on ligand non-hydrogen atoms"
    stages+=(min4)
fi

# Unrestrained round
cat > "$out/min5.mdin" << EOF
#Run unrestrained minimization
 &cntrl
  imin=1, ! flag to run md or minimization (p.340)
  ntx=1, ! option to read initial coordinates (p.341)
  irest=0, ! flag to restart a simulation anew or from a previous run (p.341)
  ntpr=50, ! write to mdout and mdinfo files (p.342)
  maxcyc=40000, ! minimum number of minimizaion cycles (p.344)
  ntmin=1, ! flag for the method of minimization (p.344)
  ! ncyc=2000, switching from steepest descent to conjugate gradient (p.344)
/
EOF
stages+=(min5)

# cpptraj script: energy (EPtot), max gradient (GMAX) and RMS gradient (RMS) over the steps of
# each round, from its mdout (no trajectory is written during minimization)
{
    for stage in "${stages[@]}"; do
        cpptraj_readdata "$stage"
        cpptraj_writedata "dat/${stage}_energy.dat" "$stage" EPtot GMAX RMS
    done
} > "$out/process_min.cpptraj"

# Run script: each round restarts from the previous one, then the processing
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "set -euo pipefail"
    echo "$LOCAL_ENV_SETUP"
    echo
    prev=solvated
    for stage in "${stages[@]}"; do
        pmemd_line "$stage.mdin" "$stage" "$prev"
        prev=$stage
    done
    echo
    echo "# Create a representative pdb file of minimized strucure"
    echo "ambpdb -p $TOPOLOGY.prmtop -c ${SYSTEM_NAME}_min5.rst > ${SYSTEM_NAME}_minimized.pdb"
    echo
    echo "# Run analysis script to visualize extent of minimization"
    echo "mkdir -p dat"
    echo "cpptraj -i process_min.cpptraj"
    echo
    echo "# Plot the data files (dat/*.dat -> plots/*.png)"
    plot_line
} > "$out/run_min.sh"
chmod +x "$out/run_min.sh"

echo "minimization inputs written to $out (${stages[*]})"
