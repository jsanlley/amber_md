#!/bin/bash

# Write the parm stage for a system without a ligand (LIGAND_MODE=none): no parametrization,
# only the solvated system build.
#
#   parm/tleap/<PDB>                   copy of the model structure loaded by tleap
#   parm/tleap/tleap_solvate_test.in   test solvation (no ions): box volume + net charge
#   parm/run_parm.sh                   runs, in parm/tleap:
#       PART 1  tleap test solvation -> parm/calc_ions.sh (salt from box volume, neutralizing
#               ions from net charge)
#       PART 4  parm/write_build.sh with those counts (or the config's NA_SALT/... if set)
#               -> tleap build -> <system>_solvated.{lib,prmtop,inpcrd,pdb}
#
# Generates only; run parm/run_parm.sh separately. run_parm.sh calls the amber_md scripts and
# the system config by their absolute paths, as they are at generation time.
#
# Usage: parm/make_parm_apo.sh [-f|--force] <system.conf> [parm_dir]
#   parm_dir  default: parm (relative to the current directory, i.e. the model directory,
#             which holds the PDB, see make_filetree.sh)
#   --force   overwrite files in a parm_dir that was already generated

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"
source "$(dirname "$0")/../lib/tleap.sh"

usage() {
    echo "Usage: $0 [-f|--force] <system.conf> [parm_dir]" >&2
    exit 2
}

force=0
if [[ ${1:-} == -f || ${1:-} == --force ]]; then
    force=1
    shift
fi
[[ $# -ge 1 && $# -le 2 ]] || usage

load_config "$1"
conf=$(realpath "$1")
parm=${2:-parm}

[[ $LIGAND_MODE == none ]] ||
    die "LIGAND_MODE=$LIGAND_MODE: use parm/make_parm_ncov.sh or parm/make_parm_cov.sh"
[[ $PDB != */* ]] || die "PDB must be a file name in the model directory: $PDB"
[[ -f $PDB ]] || die "structure not found in the current (model) directory: $PDB"

make_stage_dir "$parm/tleap" "$force" || exit 0

cp "$PDB" "$parm/tleap/$PDB"
tleap_solvate_test > "$parm/tleap/tleap_solvate_test.in"

cat > "$parm/run_parm.sh" << EOF
#!/bin/bash

set -euo pipefail
$LOCAL_ENV_SETUP

amber_md=$AMBER_MD_ROOT
conf=$conf
cd "\$(dirname "\$0")/tleap"

# tleap exits 0 even when the input has errors: check its summary line
check_tleap() {
    grep -q "Errors = 0;" "\$1" || { echo "tleap reported errors, see \$1" >&2; exit 1; }
}

# PART 1: test solvation -> box volume and net charge -> ion counts
echo 'Running test solvation...'
tleap -f tleap_solvate_test.in > tleap_solvate_test.out
check_tleap tleap_solvate_test.out
ions=\$(bash "\$amber_md/parm/calc_ions.sh" "\$conf" tleap_solvate_test.out)

# PART 4: build the solvated system
echo 'Building solvated system...'
bash "\$amber_md/parm/write_build.sh" --force \$ions "\$conf" .
tleap -f tleap_build.in > tleap_build.out
check_tleap tleap_build.out
echo 'Done!'
EOF
chmod +x "$parm/run_parm.sh"

echo "parm stage written to $parm (apo: test solvation + build); run: $parm/run_parm.sh"
