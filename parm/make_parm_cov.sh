#!/bin/bash

# Write the parm stage for a protein with a covalent ligand (LIGAND_MODE=covalent): the ligand
# and the residue it is bonded to are parametrized together as one custom amino acid, then the
# solvated system is built.
#
# Two ways to get the custom amino acid parameters (LIGAND_PARAMS):
#   antechamber (default)  parametrize it here, from LIGAND_PDB + LIGAND_MC (below)
#   prebuilt               load LIGAND_PREPIN + LIGAND_FRCMODS, already in the model directory, as
#                          they are (e.g. the parameters of a published system); no antechamber
#                          stage, and the names are not checked against LIGAND_PDB. The PDB must
#                          name the custom residue and its atoms as the prepin does
#                          (structure/prepare_structure.py --covalent writes it so).
#
# Inputs, prepared by hand in the model directory (README "Input structure"):
#   PDB          the model structure, with the custom residue (LIGAND_NAME) in place of the
#                original one (e.g. Cys145)
#   LIGAND_PDB   the custom amino acid capped with ACE/NME (default <LIG>_capped.pdb); its name
#                without .pdb is the prefix of the files below
#   LIGAND_MC    prepgen main-chain file (default <prefix>.mc): HEAD_NAME/TAIL_NAME/MAIN_CHAIN
#                and the cap atoms as OMIT_NAME. If it is missing, a template is written to the
#                model directory and nothing else is generated: edit the OMIT_NAME atoms to match
#                the caps in LIGAND_PDB, then run this script again.
#
# Generated:
#   parm/antechamber/run_antechamber.sh   CONECT records removed -> antechamber (AM1-BCC charges,
#                                         AMBER types) -> <prefix>.ac -> DU atom check
#                                         -> prepgen (.mc) -> <prefix>.prepin
#                                         -> parmchk2: <prefix>_gaff.frcmod and
#                                            <prefix>_ff19SB.frcmod (-a Y, LIGAND_PARMCHK_PARM;
#                                            'ATTN, need revision' zero terms removed, so the
#                                            gaff values are used for them)
#   parm/tleap/<PDB>, parm/tleap/tleap_solvate_test.in
#   parm/run_parm.sh                      runs, in order:
#       PART 2  PARAMETRIZE CUSTOM AMINO ACID   run_antechamber.sh
#       PART 3  prepin + frcmods copied to parm/tleap; parm/frcmod_penalties.sh lists the parmchk2
#               terms with a high penalty score (borrowed from a different group; also for prebuilt)
#       PART 1  test solvation -> parm/calc_ions.sh
#       PART 4  parm/write_build.sh -> tleap build -> <system>_solvated.{lib,prmtop,inpcrd,pdb}
#
# DU atoms: antechamber leaves atoms it cannot type with the AMBER types as DU, which prepgen and
# parmchk2 cannot use. With LIGAND_DU_TYPE set (e.g. N2), the DU types are replaced with it in
# <prefix>_<LIGAND_DU_TYPE>.ac; without it, run_antechamber.sh stops and lists the DU atoms.
#
# Generates only; run parm/run_parm.sh separately. run_parm.sh calls the amber_md scripts and
# the system config by their absolute paths, as they are at generation time.
#
# Usage: parm/make_parm_cov.sh [-f|--force] <system.conf> [parm_dir]
#   parm_dir  default: parm (relative to the current directory, i.e. the model directory, md/ by default)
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

[[ $LIGAND_MODE == covalent ]] ||
    die "LIGAND_MODE=$LIGAND_MODE: use parm/make_parm_apo.sh (none) or parm/make_parm_ncov.sh (noncovalent)"
require_int LIGAND_CHARGE "${LIGAND_CHARGE#-}"
parm_check_file PDB "$PDB"

# Prebuilt parameters: copy them to parm/tleap and write run_parm.sh without the antechamber part
case "$LIGAND_PARAMS" in
    antechamber) ;;
    prebuilt)
        for f in $LIGAND_PREPIN $LIGAND_FRCMODS; do
            parm_check_file "LIGAND_PREPIN/LIGAND_FRCMODS" "$f"
        done
        make_stage_dir "$parm/tleap" "$force" || exit 0
        cp $LIGAND_PREPIN $LIGAND_FRCMODS "$parm/tleap/"
        parm_write_tleap "$parm"
        {
            run_parm_header "$conf"
            echo
            echo "# PART 2-3: prebuilt custom amino acid parameters (LIGAND_PARAMS=prebuilt), copied to"
            echo "# parm/tleap by make_parm_cov.sh: $LIGAND_PREPIN $LIGAND_FRCMODS"
            echo "# parmchk2 terms borrowed from a different group (high penalty score): listed, not fixed"
            echo "(cd tleap && \"\$amber_md/parm/frcmod_penalties.sh\" $LIGAND_FRCMODS)"
            run_parm_build
        } > "$parm/run_parm.sh"
        chmod +x "$parm/run_parm.sh"
        echo "parm stage written to $parm (covalent $LIGAND_NAME, prebuilt $LIGAND_PREPIN + $LIGAND_FRCMODS: test solvation + build); run: $parm/run_parm.sh"
        exit 0
        ;;
    *)
        die "LIGAND_PARAMS must be antechamber or prebuilt: $LIGAND_PARAMS"
        ;;
esac
parm_check_file LIGAND_PDB "$LIGAND_PDB"

lig=$LIGAND_NAME
prefix=${LIGAND_PDB%.pdb}
gaff_frcmod=${prefix}_gaff.frcmod
parm_frcmod=${prefix}_ff19SB.frcmod

# The build loads LIGAND_PREPIN and LIGAND_FRCMODS: they must be the files generated here
[[ $LIGAND_PREPIN == "$prefix.prepin" ]] ||
    die "LIGAND_PREPIN=$LIGAND_PREPIN, but prepgen writes $prefix.prepin (named from LIGAND_PDB)"
for frcmod in $LIGAND_FRCMODS; do
    [[ $frcmod == "$gaff_frcmod" || $frcmod == "$parm_frcmod" ]] ||
        die "LIGAND_FRCMODS: $frcmod is not generated here ($gaff_frcmod, $parm_frcmod)"
done

# Make template .mc file (only if there is none), then stop: the cap atoms must be edited in
if [[ ! -e $LIGAND_MC ]]; then
    [[ $LIGAND_MC != */* ]] || die "LIGAND_MC must be a file name in the model directory: $LIGAND_MC"
    cat > "$LIGAND_MC" << EOF
HEAD_NAME N
TAIL_NAME C
MAIN_CHAIN CA

OMIT_NAME C81
OMIT_NAME C82
OMIT_NAME O83
OMIT_NAME H84
OMIT_NAME H85
OMIT_NAME H86

OMIT_NAME N91
OMIT_NAME C92
OMIT_NAME H93
OMIT_NAME H94
OMIT_NAME H95
OMIT_NAME H96

PRE_HEAD_TYPE C
POST_TAIL_TYPE N
CHARGE $(printf '%.1f' "$LIGAND_CHARGE")
EOF
    die "no $LIGAND_MC: template written; set its OMIT_NAME atoms to the ACE/NME cap atoms of $LIGAND_PDB, then run again"
fi
parm_check_file LIGAND_MC "$LIGAND_MC"

make_stage_dir "$parm/tleap" "$force" || exit 0
make_stage_dir "$parm/antechamber" "$force" || exit 0

ante=$parm/antechamber
cp "$LIGAND_PDB" "$ante/$LIGAND_PDB"
cp "$LIGAND_MC" "$ante/$LIGAND_MC"

ac=$prefix.ac
[[ -n $LIGAND_DU_TYPE ]] && ac_fixed=${prefix}_$LIGAND_DU_TYPE.ac || ac_fixed=$ac

#PART 2: PARAMETRIZE CUSTOM AMINO ACID
cat > "$ante/run_antechamber.sh" << EOF
#!/bin/bash

set -euo pipefail

# Run antechamber on capped ligand pdb file

# Remove conect records from ligand file
grep -v "CONECT" $LIGAND_PDB > ${prefix}_clean.pdb
mv ${prefix}_clean.pdb $LIGAND_PDB

echo 'Running antechamber...'
antechamber -fi pdb -fo ac -i $LIGAND_PDB -o $ac -at amber -rn $lig -nc $LIGAND_CHARGE -c bcc

# Check for DU atoms in .ac file (must be renamed with appropriate .ac file)
echo 'Checking for DU atoms in .ac file'
du_atoms=\$(awk '/^ATOM/ && \$NF == "DU" {printf " %s", \$3}' $ac)
du_type=$LIGAND_DU_TYPE
if [[ -n \$du_atoms ]]; then
    if [[ -z \$du_type ]]; then
        echo "DU atoms in $ac:\$du_atoms; set LIGAND_DU_TYPE in the config (e.g. N2) and regenerate" >&2
        exit 1
    fi
    echo "DU atoms:\$du_atoms -> \$du_type"
fi
EOF
if [[ -n $LIGAND_DU_TYPE ]]; then
    cat >> "$ante/run_antechamber.sh" << EOF

# Command to replace DU atoms with appropriate atom type (LIGAND_DU_TYPE; atom type column only)
awk '/^ATOM/ && \$NF == "DU" {sub(/DU[ \\t]*\$/, "$LIGAND_DU_TYPE")} {print}' $ac > $ac_fixed
EOF
fi
cat >> "$ante/run_antechamber.sh" << EOF

# Create .prepin file using .mc file
echo 'Running prepgen...'
prepgen -i $ac_fixed -o $LIGAND_PREPIN -m $LIGAND_MC -rn $lig

# Create .frcmod files (gaff and ff19SB)
echo 'Running parmchk2...'
parmchk2 -i $ac_fixed -f ac -o $gaff_frcmod
parmchk2 -i $ac_fixed -f ac -o $parm_frcmod -a Y -p \$AMBERHOME/dat/leap/parm/$LIGAND_PARMCHK_PARM

# Drop the terms parmchk2 could not find in $LIGAND_PARMCHK_PARM (zeros marked 'ATTN, need revision'):
# loaded after the gaff frcmod, they would replace its values with 0 (e.g. the CM-S bond)
sed -i '/ATTN, need revision/d' $parm_frcmod
echo 'Done!'
EOF

#PART 1 + 4: test solvation and build inputs (lib/tleap.sh)
parm_write_tleap "$parm"

{
    run_parm_header "$conf"
    cat << EOF

# PART 2: PARAMETRIZE CUSTOM AMINO ACID
cd antechamber
bash run_antechamber.sh

# PART 3: copy the custom amino acid files to tleap
cp $LIGAND_PREPIN $LIGAND_FRCMODS ../tleap/
cd ..
# parmchk2 terms borrowed from a different group (high penalty score): listed, not fixed
(cd tleap && "\$amber_md/parm/frcmod_penalties.sh" $LIGAND_FRCMODS)
EOF
    run_parm_build
} > "$parm/run_parm.sh"
chmod +x "$parm/run_parm.sh"

echo "parm stage written to $parm (covalent $lig from $LIGAND_PDB: parametrization + test solvation + build); run: $parm/run_parm.sh"
