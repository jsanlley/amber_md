#!/bin/bash

# Write the AMBER equilibration inputs, processing input and run script for a system (prep/equil).
#
# Two rounds of constant-pressure equilibration (NPT, Langevin + Berendsen barostat, 1 atm;
# README "Equilibration"):
#   requil  restrained (EQUIL_RESTRAINT_MASK, 5 kcal/mol), continues heat (read from prep/heat)
#   equil   unrestrained, continues requil
#   (irest=1, ntx=5: coordinates, velocities and clock from the previous run)
# Lengths and output frequencies come from EQUIL_PS / REQUIL_WRITE_PS / EQUIL_WRITE_PS.
#
# process_equil.cpptraj (run at the end of run_equil.sh) produces, for every system:
#   dat/<system>_{requil,equil}_{temp,press,dens,energy}.dat   thermo series (stage folder)
#   and in model/processed/equil (PROCESSED/equil), from every EQUIL_PROCESS_STRIDE-th frame of
#   equil, autoimaged and fitted on FIT_MASK to the first frame:
#   rmsd/dat/<system>_equil_rmsd.dat                   heavy-atom RMSD vs the first frame
#   rmsf/dat/<system>_equil_rmsf.dat                   backbone RMSF by residue (RMSF_MASK)
#   trajectories/<system>_equil_aligned{,_dry}.nc      solvated and dry (STRIP_MASK removed)
#   pdb/<system>_equilibrated{,_dry}.pdb               last frame (picked by cpptraj)
#   and model/processed/<system>_dry.prmtop (DRY_PRMTOP), the topology of the dry files
#
# Generates only; run_equil.sh is executed separately.
#
# Usage: prep/make_equil.sh [-f|--force] <system.conf> [out_dir]
#   out_dir   default: prep/equil (relative to the current directory, i.e. the model directory)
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
out=${2:-prep/equil}
make_stage_dir "$out" "$force" || exit 0

s=$SYSTEM_NAME
nstlim=$(steps_from_ps "$EQUIL_PS")
nwrite_requil=$(steps_from_ps "$REQUIL_WRITE_PS")
nwrite_equil=$(steps_from_ps "$EQUIL_WRITE_PS")

# Restrained equilibration
cat > "$out/requil.mdin" << EOF
#Run restrained NPT equilibration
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
  nstlim=$nstlim, ! ${EQUIL_PS}ps number of MD steps to be performed (p.344)
  ntpr=$nwrite_requil, ! ${REQUIL_WRITE_PS}ps write to mdout and mdinfo files (p.342)
  nscm=1000, ! removal of transaltional and rotational center of mass (p. 344)
  ntwx=$nwrite_requil, ! ${REQUIL_WRITE_PS}ps write coordinates to nc file (p.342)
  ntwr=$nwrite_requil, ! ${REQUIL_WRITE_PS}ps write to rst file
  ntr=1, ! flag for applying potential harmonic restraints (for restrained systems) (p.343)
  restraint_wt=5.0, ! restraint weight (p.344)
  restraintmask='$EQUIL_RESTRAINT_MASK', ! specifies restrained atoms in system (p.344)
/
EOF

# Unrestrained equilibration
cat > "$out/equil.mdin" << EOF
#Run unrestrained equilibration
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
  nstlim=$nstlim, ! ${EQUIL_PS}ps number of MD steps to be performed (p.344)
  ntpr=$nwrite_equil, ! ${EQUIL_WRITE_PS}ps write to mdout and mdinfo files (p.342)
  nscm=1000, ! removal of transaltional and rotational center of mass (p. 344)
  ntwx=$nwrite_equil, ! ${EQUIL_WRITE_PS}ps write coordinates to nc file (p.342)
  ntwr=$nwrite_equil, ! ${EQUIL_WRITE_PS}ps write to rst file
/
EOF

# cpptraj script: temperature, pressure, density and energies of requil and equil; autoimaged,
# aligned equilibration trajectory (solvated and dry) with the heavy-atom RMSD and backbone RMSF;
# last frame as pdbs
p=$PROCESSED/equil
{
    echo "# 1. temperature, pressure, density and energies over the equilibration runs"
    for stage in requil equil; do
        cpptraj_readdata "$stage"
        cpptraj_writedata "dat/${s}_${stage}_temp.dat" "$stage" TEMP
        cpptraj_writedata "dat/${s}_${stage}_press.dat" "$stage" PRESS
        cpptraj_writedata "dat/${s}_${stage}_dens.dat" "$stage" Density
        cpptraj_writedata "dat/${s}_${stage}_energy.dat" "$stage" Etot EPtot
    done
    echo
    echo "# 2. autoimage and align the equilibration trajectory to its first frame (every"
    echo "#    ${EQUIL_PROCESS_STRIDE}th frame; heavy-atom RMSD, backbone RMSF), solvated and dry"
    cpptraj_process "$p/trajectories/${s}_equil_aligned.nc" "$p/trajectories/${s}_equil_aligned_dry.nc" \
        "$p/rmsd/dat/${s}_equil_rmsd.dat" "$p/rmsf/dat/${s}_equil_rmsf.dat" - \
        "trajin ${s}_equil.nc 1 last $EQUIL_PROCESS_STRIDE"
    echo
    echo "# 3. last frame of the aligned trajectory as the representative structure (solvated and dry)"
    cpptraj_lastframe "$p/trajectories/${s}_equil_aligned.nc" "$p/pdb/${s}_equilibrated.pdb"
    cpptraj_dry_parm
    cpptraj_dry_frames "$p/trajectories/${s}_equil_aligned_dry.nc" "$p/pdb/${s}_equilibrated_dry.pdb" lastframe
} > "$out/process_equil.cpptraj"

# Run script: requil starts from the end of heating, then process the trajectory
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "set -euo pipefail"
    echo "$LOCAL_ENV_SETUP"
    echo
    echo "echo 'Running requil'"
    pmemd_line requil.mdin requil ../heat/heat 1
    echo
    echo "echo 'Running equil'"
    pmemd_line equil.mdin equil requil 1
    echo
    echo "# Run analysis script to check equilibration"
    echo "mkdir -p dat"
    processed_dirs equil
    echo "cpptraj -i process_equil.cpptraj"
    echo
    echo "# Plot the data files (dat/*.dat -> plots/*.png, here and in processed/equil/{rmsd,rmsf})"
    plot_line . "$PROCESSED/equil/rmsd" "$PROCESSED/equil/rmsf"
} > "$out/run_equil.sh"
chmod +x "$out/run_equil.sh"

echo "equilibration inputs written to $out (requil equil process_equil)"
