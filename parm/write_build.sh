#!/bin/bash

# Write the tleap input that builds the solvated system (parm/tleap/tleap_build.in):
# force fields + ligand parameters (lib/tleap.sh) -> loadpdb -> solvateoct -> salt ions ->
# neutralizing ions -> save <system>_solvated.{lib,prmtop,inpcrd,pdb}.
#
# Ion counts:
#   - NA_SALT / CL_SALT / NA_NEUTRAL / CL_NEUTRAL from the system config, if set there
#     (legacy systems, manual overrides);
#   - otherwise the values passed with --salt / --na-neutral / --cl-neutral, which run_parm.sh
#     takes from parm/calc_ions.sh after the test solvation.
#
# Usage: parm/write_build.sh [-f|--force] [--salt N] [--na-neutral N] [--cl-neutral N]
#                            <system.conf> [out_dir]
#   out_dir   default: parm/tleap (relative to the current directory, i.e. the model directory)
#   --force   overwrite an existing tleap_build.in

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"
source "$(dirname "$0")/../lib/tleap.sh"

usage() {
    echo "Usage: $0 [-f|--force] [--salt N] [--na-neutral N] [--cl-neutral N] <system.conf> [out_dir]" >&2
    exit 2
}

force=0
arg_salt="" arg_na_neutral="" arg_cl_neutral=""
while [[ ${1:-} == -* ]]; do
    case "$1" in
        -f|--force)   force=1; shift ;;
        --salt)       arg_salt=${2:-}; shift 2 ;;
        --na-neutral) arg_na_neutral=${2:-}; shift 2 ;;
        --cl-neutral) arg_cl_neutral=${2:-}; shift 2 ;;
        *)            usage ;;
    esac
done
[[ $# -ge 1 && $# -le 2 ]] || usage

load_config "$1"
out=${2:-parm/tleap}

# Ion counts: config first, then the values passed in
: "${NA_SALT:=$arg_salt}"
: "${CL_SALT:=$arg_salt}"
: "${NA_NEUTRAL:=${arg_na_neutral:-0}}"
: "${CL_NEUTRAL:=${arg_cl_neutral:-0}}"
[[ -n $NA_SALT && -n $CL_SALT ]] ||
    die "no salt ion count: set NA_SALT/CL_SALT in the config or pass --salt (see parm/calc_ions.sh)"
require_int NA_SALT "$NA_SALT"
require_int CL_SALT "$CL_SALT"
require_int NA_NEUTRAL "$NA_NEUTRAL"
require_int CL_NEUTRAL "$CL_NEUTRAL"

mkdir -p "$out"
build=$out/tleap_build.in
if [[ -e $build && $force -ne 1 ]]; then
    echo "file already exists... ($build)"
    exit 0
fi

{
    tleap_sources
    echo
    tleap_ligand_loads
    echo
    tleap_load_solvate
    echo
    echo "addionsrand $LEAP_UNIT Na+ $NA_SALT Cl- $CL_SALT           #${SALT_CONC:-0.150}M salt conc."
    [[ $NA_NEUTRAL -gt 0 ]] && echo "addionsrand $LEAP_UNIT Na+ $NA_NEUTRAL           #neutralize"
    [[ $CL_NEUTRAL -gt 0 ]] && echo "addionsrand $LEAP_UNIT Cl- $CL_NEUTRAL           #neutralize"
    echo
    echo "saveoff $LEAP_UNIT ${SYSTEM_NAME}_solvated.lib                     #save off files"
    echo "saveamberparm $LEAP_UNIT ${SYSTEM_NAME}_solvated.prmtop ${SYSTEM_NAME}_solvated.inpcrd       #save parm"
    echo "savepdb $LEAP_UNIT ${SYSTEM_NAME}_solvated.pdb                           #save pdb"
    echo
    echo "quit"
} > "$build"

echo "tleap build input written to $build (Na+/Cl- $NA_SALT/$CL_SALT, neutralizing Na+ $NA_NEUTRAL, Cl- $CL_NEUTRAL)"
