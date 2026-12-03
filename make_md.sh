#!/bin/bash

# Set up a model folder for a system in one command: create the filetree from the prepared pdb,
# then write the inputs and run scripts of every stage (README "Workflow", Part 1):
#
#   make_filetree.sh                      model/{parm,prep,prod/1,processed,network} + the pdb
#   parm/make_parm_<apo|ncov|cov>.sh      picked from LIGAND_MODE (none, noncovalent, covalent)
#   prep/make_prep.sh                     prep/{min,heat,equil} + prep/run_prep.sh
#   prod/make_prod.sh                     prod/1
#
# Generates only; nothing is run. The stages are then run and checked one at a time:
#   parm/run_parm.sh -> prep/run_prep.sh -> prod/1/run_prod.sh (or sbatch run_prod.slurm)
#
# Ligand systems: the parm stage also needs the ligand files in the model folder (LIGAND_PDB;
# covalent: also LIGAND_MC). They are copied from the folder of structure.pdb when they are there
# (a file already in the model folder is kept). Otherwise the parm script stops with what is
# needed: copy them into the model folder and run this script again (existing stages are kept).
#
# Usage: make_md.sh [-f|--force] <structure.pdb> <system.conf> [model_dir]
#   structure.pdb  prepared pdb; its file name must match PDB in the config
#                  (default <SYSTEM_NAME>.pdb)
#   model_dir      default: pdb name without .pdb (as make_filetree.sh)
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
model=${3:-$(basename "$pdb" .pdb)}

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
[[ $LIGAND_MODE != none ]] && ligand_files+=("$LIGAND_PDB")
[[ $LIGAND_MODE == covalent ]] && ligand_files+=("$LIGAND_MC")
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
bash "$here/prod/make_prod.sh" "${force_flag[@]}" "$conf"

echo
echo "model folder ready: $model"
echo "next: $model/parm/run_parm.sh, then $model/prep/run_prep.sh, then production (prod/1)"
