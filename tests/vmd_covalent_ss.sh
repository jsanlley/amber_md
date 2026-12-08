#!/bin/bash

# Test: secondary structure in VMD for a covalent-ligand system.
#
# In VMD the covalent systems (e.g. mpro-nirm-resistance, custom residue NRM at 145 and 451) showed
# no secondary structure: Stride fails ("Call to Stride program failed"). The custom residue holds
# Cys145's own atoms (N H CA HA CB HB2 HB3 SG C O) plus every ligand atom, in one residue (78
# atoms), and Stride refuses residues with that many atoms ("too many atoms in residue NRM 145",
# checked with VMD's Stride binary run on its own; renaming the residue to CYS fails the same way).
# The fix is the Tcl proc amber_md_covalent_ss in lib/vmd.sh, which every VMD file written by
# viz/make_vmd.sh and viz/make_vmd_project.sh calls for a covalent system: the secondary structure
# is computed on a copy with the covalent residue cut to its cysteine atoms, then copied onto the
# full molecule. The VMD console prints one 'amber_md:' line per molecule (helix and strand counts).
#
# This script writes the same file as viz/make_vmd.sh, for a covalent system only, into a folder of
# your choice (e.g. a test project), loading the model's files in place (read-only, nothing copied).
# Check in VMD: helices/sheets drawn, and the 'amber_md:' line in the console.
#
# Usage (from the model directory, as make_md.sh):
#   tests/vmd_covalent_ss.sh <system.conf> <equil|prod> <md_dir> <out_dir>
# e.g.
#   cd projects/mpro-nirm-resistance/md/mpro_nirm_wt_7VH8_4WI
#   ~/tools/amber_md/tests/vmd_covalent_ss.sh mpro_nirm_wt_7VH8_4WI.conf equil md \
#       /data/users/jsanlleyhernandez/projects/test_project/amber_md/vmd_covalent_ss
# Then: vmd -e <out_dir>/<system>_<stage>_covalent_ss.vmd

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"
source "$(dirname "$0")/../lib/vmd.sh"

usage() {
    echo "Usage: $0 <system.conf> <equil|prod> <md_dir> <out_dir>" >&2
    exit 2
}

[[ $# -eq 4 ]] || usage
load_config "$1"
stage=$2
md_dir=$3
[[ $stage == equil || $stage == prod ]] || usage
[[ -d $md_dir ]] || die "model folder not found: $md_dir"
[[ $LIGAND_MODE == covalent ]] || die "$1: LIGAND_MODE=$LIGAND_MODE; this test is for covalent systems"
vmd_dir=$(realpath -s -m "$4")
out=$vmd_dir/${SYSTEM_NAME}_${stage}_covalent_ss.vmd

blocks=$(vmd_model_blocks "$md_dir" "$stage" "$vmd_dir" cycle) || exit 1
grep -q "^amber_md_covalent_ss $LIGAND_NAME$" <<< "$blocks" ||
    die "the molecule blocks have no 'amber_md_covalent_ss $LIGAND_NAME' line (lib/vmd.sh)"

mkdir -p "$vmd_dir"
{
    vmd_header tests/vmd_covalent_ss.sh "$vmd_dir"
    echo "# --- $SYSTEM_NAME, $stage (covalent: secondary structure from amber_md_covalent_ss) ---"
    echo "$blocks"
    echo
    echo "animate goto 0"
} > "$out"
echo "VMD file: $out"
