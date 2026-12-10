#!/bin/bash

# Write the parm stage for a protein with a noncovalent ligand (LIGAND_MODE=noncovalent):
# ligand parametrization, then the solvated system build.
#
#   parm/antechamber/<LIGAND_PDB>          copy of the ligand structure (with hydrogens)
#   parm/antechamber/run_antechamber.sh    antechamber (AM1-BCC charges, GAFF types) -> mol2,
#                                          parmchk2 -> frcmod
#   parm/antechamber/tleap_lib.in          ligand library (.lib) from the mol2 + frcmod
#   parm/tleap/<PDB>                       copy of the model structure (protein + ligand)
#   parm/tleap/tleap_solvate_test.in       test solvation (no ions): box volume + net charge
#   parm/run_parm.sh                       runs, in order:
#       PART 2  PARAMETRIZE LIGAND         run_antechamber.sh
#       PART 3  GENERATE LIGAND FILES      tleap_lib.in; frcmod + lib copied to parm/tleap
#       PART 1  test solvation -> parm/calc_ions.sh (salt from box volume, neutralizing ions
#               from the net charge, ligand included)
#       PART 4  parm/write_build.sh -> tleap build -> <system>_solvated.{lib,prmtop,inpcrd,pdb}
#
# The ligand PDB and the model PDB come from structure/extract_ligand.py and
# structure/prepare_structure.py --ligand (README Tutorial, test case 2b), or are prepared by hand:
# the ligand residue in the model PDB must be named LIGAND_NAME, with the same atom names as LIGAND_PDB.
#
# Generates only; run parm/run_parm.sh separately. run_parm.sh calls the amber_md scripts and
# the system config by their absolute paths, as they are at generation time.
#
# Usage: parm/make_parm_ncov.sh [-f|--force] <system.conf> [parm_dir]
#   parm_dir  default: parm (relative to the current directory, i.e. the model directory, md/ by default,
#             which holds the PDB files, see make_filetree.sh)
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

[[ $LIGAND_MODE == noncovalent ]] ||
    die "LIGAND_MODE=$LIGAND_MODE: use parm/make_parm_apo.sh (none) or parm/make_parm_cov.sh (covalent)"
require_int LIGAND_CHARGE "${LIGAND_CHARGE#-}"
parm_check_file PDB "$PDB"
parm_check_file LIGAND_PDB "$LIGAND_PDB"

make_stage_dir "$parm/tleap" "$force" || exit 0
make_stage_dir "$parm/antechamber" "$force" || exit 0

lig=$LIGAND_NAME
ante=$parm/antechamber
cp "$LIGAND_PDB" "$ante/$LIGAND_PDB"

#PART 2: PARAMETRIZE LIGAND
cat > "$ante/run_antechamber.sh" << EOF
#!/bin/bash

echo 'Running antechamber...'
antechamber -i $LIGAND_PDB -fi pdb -o $lig.mol2 -fo mol2 -c bcc -s 0 -nc $LIGAND_CHARGE -rn $lig -at $FF_LIGAND

echo 'Running parmchk2...'
parmchk2 -i $lig.mol2 -f mol2 -o $LIGAND_FRCMOD
echo 'Done!'
EOF

#PART 3: GENERATE LIGAND FILES (.lib)
cat > "$ante/tleap_lib.in" << EOF
source leaprc.protein.$FF_PROTEIN
source leaprc.$FF_LIGAND

loadamberparams $LIGAND_FRCMOD
$lig = loadmol2 $lig.mol2
check
saveoff $lig $LIGAND_LIB
saveamberparm $lig $lig.prmtop $lig.inpcrd
quit
EOF

#PART 1 + 4: test solvation and build inputs (lib/tleap.sh)
parm_write_tleap "$parm"

{
    run_parm_header "$conf"
    cat << EOF

# PART 2: PARAMETRIZE LIGAND
cd antechamber
bash run_antechamber.sh

# PART 3: GENERATE LIGAND FILES (.lib)
echo 'Generating ligand library...'
tleap -f tleap_lib.in > tleap_lib.out
check_tleap tleap_lib.out
cp $LIGAND_FRCMOD $LIGAND_LIB ../tleap/
cd ..
EOF
    run_parm_build
} > "$parm/run_parm.sh"
chmod +x "$parm/run_parm.sh"

echo "parm stage written to $parm (noncovalent $lig: parametrization + test solvation + build); run: $parm/run_parm.sh"
