#!/bin/bash

# Write the AMBER heating inputs and run script for a system (prep/heat).
#
# Two rounds of constant-volume heating (NVT) with the Langevin thermostat (README "Heating"):
#   rheat  restrained (HEAT_RESTRAINT_MASK, 5 kcal/mol), 0 K -> TEMP, starts from min5
#   heat   unrestrained, at TEMP, continues rheat (irest=1, ntx=5: coordinates and velocities)
# Lengths and output frequency come from HEAT_PS / HEAT_WRITE_PS (config/defaults.conf).
#
# Generates only; run_heat.sh is executed separately.
#
# Usage: prep/make_heat.sh [-f|--force] <system.conf> [out_dir]
#   out_dir   default: prep/heat (relative to the current directory, i.e. the model directory)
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
out=${2:-prep/heat}
make_stage_dir "$out" "$force" || exit 0

nstlim=$(steps_from_ps "$HEAT_PS")
nwrite=$(steps_from_ps "$HEAT_WRITE_PS")

# Restrained heating
cat > "$out/rheat.mdin" << EOF
#Run ${HEAT_PS}ps of restrained heating (NVT)
 &cntrl
  imin=0,  ! flag to run md or minimization (p.340)
  ntx=1, ! option to read initial coordinates (p.341)
  ntpr=$nwrite, ! write to mdout and mdinfo files (p.342)
  ntwr=$nwrite, ! write to restrt file, alt. to nsltlim (p.342)
  ntwx=$nwrite, ! write to mdcrd file for trajectory (p.342)
  ntf=2, ! force evaluation if SHAKE is not used (p. 360)
  ntc=2, ! apply bond constraints using SHAKE (p. 349)
  ntp=0, ! no constant pressure dynamics with isotropic position scaling Berendsen barostat (p.348)
  nscm=1000, ! removal of transaltional and rotational center of mass (p. 344)
  ntb=1, ! apply periodic boundary conditions to non-bonded int (p.360)
  nstlim=$nstlim, ! ${HEAT_PS}ps number of MD steps to be performed (p.344)
  dt=$DT, ! timestep in picoseconds (p.344)
  cut=10.0, ! nonbonded cutoff in Å (p.360)
  iwrap=1, ! re-center atoms (p. 369 amber 22)
  tempi=0, ! initial temperature
  temp0=$TEMP, ! reference temperature at which the system is kept (p.346)
  ntt=3, ! temperature regulation method in thermostat scheme (Langevin) (p.345)
  gamma_ln=5.0, ! collision frequency (pg. 347)
  ntr=1, ! flag for applying potential harmonic restraints (for restrained systems) (p.343)
  restraint_wt=5.0, ! restraint weight (p.344)
  restraintmask='$HEAT_RESTRAINT_MASK', ! specifies restrained atoms in system (p.344)
/
EOF

# Unrestrained heating
cat > "$out/heat.mdin" << EOF
#Run ${HEAT_PS}ps of unrestrained heating
 &cntrl
  imin=0,  ! flag to run md or minimization (p.340)
  irest=1, ! restart: continue from the rheat velocities (p.341)
  ntx=5, ! option to read initial coordinates and velocities (p.341)
  ntpr=$nwrite, ! write to mdout and mdinfo files (p.342)
  ntwr=$nwrite, ! write to restrt file, alt. to nsltlim (p.342)
  ntwx=$nwrite, ! write to mdcrd file for trajectory (p.342)
  ntf=2, ! force evaluation if SHAKE is not used (p. 360)
  ntc=2, ! apply bond constraints using SHAKE (p. 349)
  ntp=0, ! no constant pressure dynamics with isotropic position scaling Berendsen barostat (p.348)
  nscm=1000, ! removal of transaltional and rotational center of mass (p. 344)
  ntb=1, ! apply periodic boundary conditions to non-bonded int (p.360)
  nstlim=$nstlim, ! ${HEAT_PS}ps number of MD steps to be performed (p.344)
  dt=$DT, ! timestep in picoseconds (p.344)
  cut=10.0, ! nonbonded cutoff in Å (p.360)
  iwrap=1, ! re-center atoms (p. 369 amber 22)
  tempi=$TEMP, ! initial temperature (ignored with irest=1: velocities come from rheat)
  temp0=$TEMP, ! reference temperature at which the system is kept (p.346)
  ntt=3, ! temperature regulation method in thermostat scheme (Langevin) (p.345)
  gamma_ln=5.0, ! collision frequency (pg. 347)
/
EOF

# cpptraj script: temperature and energies of rheat and heat (NVT: no pressure/density), then
# the autoimaged, aligned heat trajectory and its last frame as the heated structure
s=$SYSTEM_NAME
{
    echo "# 1. temperature and energies over the heating runs"
    for stage in rheat heat; do
        cpptraj_readdata "$stage"
        cpptraj_writedata "dat/${s}_${stage}_temp.dat" "$stage" TEMP
        cpptraj_writedata "dat/${s}_${stage}_energy.dat" "$stage" Etot EPtot EKtot
    done
    echo
    echo "# 2. autoimage and align the heating trajectory"
    cpptraj_align "${s}_heat_aligned.nc" - "trajin ${s}_heat.nc"
    echo
    echo "# 3. last frame of the aligned trajectory as the heated structure"
    cpptraj_lastframe "${s}_heat_aligned.nc" "${s}_heated.pdb"
} > "$out/process_heat.cpptraj"

# Run script: rheat starts from the last minimization round (read from prep/min), then the
# processing
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "set -euo pipefail"
    echo "$LOCAL_ENV_SETUP"
    echo
    echo "echo 'Running rheat'"
    pmemd_line rheat.mdin rheat ../min/min5 1
    echo
    echo "echo 'Running heat'"
    pmemd_line heat.mdin heat rheat 1
    echo
    echo "# Run analysis script to check heating parameters"
    echo "mkdir -p dat"
    echo "cpptraj -i process_heat.cpptraj"
    echo
    echo "# Plot the data files (dat/*.dat -> plots/*.png)"
    plot_line
} > "$out/run_heat.sh"
chmod +x "$out/run_heat.sh"

echo "heating inputs written to $out (rheat heat)"
