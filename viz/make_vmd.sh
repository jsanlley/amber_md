#!/bin/bash

# Write a VMD file that loads one model's processed trajectories for a stage.
#
#   equil   one molecule: processed/<system>_dry.prmtop + processed/equil/trajectories/
#           <system>_equil_aligned_dry.nc
#   prod    one molecule per replica (<system>_rep<N>): the dry prmtop +
#           processed/prod/trajectories/<system>_rep<N>_prod_aligned_dry.nc, every replica found,
#           one VIZ_COLORS entry per replica
#
# Representations (lib/vmd.sh): protein as NewCartoon (material JSH), the ligand (resname
# LIGAND_NAME) as licorice, and the residues in VIZ_RESIDUES as licorice (heavy atoms).
# Output: <md_dir>/processed/vmd/<system>_<stage>.vmd, loading its files by paths relative to
# 'here', the file's own folder, written in full on its 'set here' line; an existing file is
# overwritten (it is generated). Run by hand for now (VMD-M3, not built yet: to be called at the
# end of run_equil.sh, run_prod.sh and 'sync_cluster.sh pull').
#
# Usage: viz/make_vmd.sh <system.conf> <equil|prod> [md_dir]
#   md_dir   the model folder made by make_md.sh (default: md, relative to the current directory,
#            i.e. run from the model directory as make_md.sh is)
# Then:      vmd -e <md_dir>/processed/vmd/<system>_<stage>.vmd

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"
source "$(dirname "$0")/../lib/vmd.sh"

usage() {
    echo "Usage: $0 <system.conf> <equil|prod> [md_dir]" >&2
    exit 2
}

[[ $# -ge 2 && $# -le 3 ]] || usage
load_config "$1"
stage=$2
md_dir=${3:-md}
[[ $stage == equil || $stage == prod ]] || usage
[[ -d $md_dir ]] || die "model folder not found: $md_dir"

vmd_dir=$(vmd_processed_dir "$md_dir")/vmd
out=$vmd_dir/${SYSTEM_NAME}_${stage}.vmd

# Molecule blocks first, so nothing is written when the stage has no trajectories yet
blocks=$(vmd_model_blocks "$md_dir" "$stage" "$vmd_dir" cycle) || exit 1

mkdir -p "$vmd_dir"
{
    vmd_header viz/make_vmd.sh "$vmd_dir"
    echo "# --- $SYSTEM_NAME, $stage -------------------------------------------------------"
    echo "$blocks"
    echo
    echo "animate goto 0"
} > "$out"
echo "VMD file: $out"
