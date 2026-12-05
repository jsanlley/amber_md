#!/bin/bash

# Set up a model folder for a system in one command: create the filetree from the prepared pdb,
# then write the inputs and run scripts of every stage (README "Workflow", Part 1):
#
#   make_filetree.sh                      md/{parm,prep,prep/prod/1,processed} + the pdb
#   parm/make_parm_<apo|ncov|cov>.sh      picked from LIGAND_MODE (none, noncovalent, covalent)
#   prep/make_prep.sh                     prep/{min,heat,equil} + prep/run_prep.sh
#   prep/make_prod.sh                     prep/prod/1
#   make_cluster.sh                       sync_cluster.sh (push/pull) + prep/prod/submit_prod.sh
#
# Generates only; nothing is run. The stages are then run and checked one at a time:
#   parm/run_parm.sh -> prep/run_prep.sh -> prep/prod/1/run_prod.sh (or sbatch run_prod.slurm)
#
# Ligand systems: the parm stage also needs the ligand files in the model folder (LIGAND_PDB;
# covalent: also LIGAND_MC; covalent with LIGAND_PARAMS=prebuilt: LIGAND_PREPIN + LIGAND_FRCMODS
# instead). They are copied from the folder of structure.pdb when they are there
# (a file already in the model folder is kept). Otherwise the parm script stops with what is
# needed: copy them into the model folder and run this script again (existing stages are kept).
#
# Usage: make_md.sh [-f|--force] <structure.pdb> <system.conf> [model_dir]
#   structure.pdb  prepared pdb; its file name must match PDB in the config
#                  (default <SYSTEM_NAME>.pdb)
#   model_dir      default: md (as make_filetree.sh), relative to the current directory
#   --force        overwrite stage files that were already generated

set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source "$here/lib/common.sh"

usage() {
    echo "Usage: $0 [-f|--force] <structure.pdb> <system.conf> [model_dir]" >&2
    exit 2
}

force_flag=()
if [[ ${1:-} == -f || ${1:-} == --force ]]; then
    force_flag=(--force)
    shift
fi
[[ $# -ge 2 && $# -le 3 ]] || usage

pdb=$1
[[ -f $pdb ]] || die "pdb file not found: $pdb"
[[ -f $2 ]] || die "config not found: $2"
conf=$(realpath "$2")
model=${3:-md}

# Validate the config before creating anything
load_config "$conf"
[[ $(basename "$pdb") == "$PDB" ]] ||
    die "the pdb is copied into the model folder as $(basename "$pdb"), but the config loads PDB=$PDB: rename the pdb or set PDB in the config"

case "$LIGAND_MODE" in
    none)        make_parm=make_parm_apo.sh ;;
    noncovalent) make_parm=make_parm_ncov.sh ;;
    covalent)    make_parm=make_parm_cov.sh ;;
esac

bash "$here/make_filetree.sh" "$pdb" "$model"

# Ligand files next to the pdb -> model folder (never overwritten)
ligand_files=()
if [[ $LIGAND_MODE == covalent && $LIGAND_PARAMS == prebuilt ]]; then
    # shellcheck disable=SC2206
    ligand_files+=("$LIGAND_PREPIN" $LIGAND_FRCMODS)
else
    [[ $LIGAND_MODE != none ]] && ligand_files+=("$LIGAND_PDB")
    [[ $LIGAND_MODE == covalent ]] && ligand_files+=("$LIGAND_MC")
fi
pdb_dir=$(dirname "$pdb")
for f in "${ligand_files[@]}"; do
    if [[ -f $pdb_dir/$f && ! -e $model/$f ]]; then
        cp "$pdb_dir/$f" "$model/$f"
        echo "copied $f into $model"
    fi
done

cd "$model"

bash "$here/parm/$make_parm" "${force_flag[@]}" "$conf"
bash "$here/prep/make_prep.sh" "${force_flag[@]}" "$conf"
bash "$here/prep/make_prod.sh" "${force_flag[@]}" "$conf"
bash "$here/make_cluster.sh" "$conf"

echo
echo "model folder ready: $model"
echo "next: $model/parm/run_parm.sh, then $model/prep/run_prep.sh, then production: locally (prep/prod/1/run_prod.sh)"
echo "      or on the cluster ($model/sync_cluster.sh push, then prep/prod/submit_prod.sh there, then sync_cluster.sh pull)"
