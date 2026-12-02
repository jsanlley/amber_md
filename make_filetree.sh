#!/bin/bash

# Starting with a prepared pdb file, create the model directory tree used by the
# amber_md scripts to store the outputs of each stage (see README.md, "Output layout").
#
# model/
#   <structure>.pdb
#   parm/          antechamber/ (if a ligand is present), tleap/ (topology files)
#   prep/          min/, heat/, equil/
#   prod/          1/ (first replica; prod/make_prod.sh writes it, copy it for more: cp -r 1 2)
#   processed/     clustered/ (MDance output)
#   network/       distmat/, covarmat/, mimat/, wisp/
#
# The script only creates directories and copies the pdb; it does not run anything.
# Re-running it on an existing model directory is safe: existing directories are kept
# and an existing pdb is never overwritten.

set -euo pipefail

usage() {
    echo "Usage: $0 <structure.pdb> [model_dir]" >&2
    echo "  structure.pdb  prepared pdb (hydrogens, caps, ligand naming; see README 'Input structure')" >&2
    echo "  model_dir      directory to create (default: pdb name without .pdb)" >&2
    exit 2
}

[[ $# -ge 1 && $# -le 2 ]] || usage

pdb=$1
[[ -f $pdb ]] || { echo "pdb file not found: $pdb" >&2; exit 2; }
[[ $pdb == *.pdb ]] || { echo "expected a .pdb file: $pdb" >&2; exit 2; }

structure=$(basename "$pdb" .pdb)
model=${2:-$structure}

# Stage directories (relative to the model directory)
stage_dirs=(
    parm/antechamber            # ligand parametrization output files
    parm/tleap                  # system solvation and topology files
    prep/min
    prep/heat
    prep/equil
    prod/1                      # first replica; more are copies of it (cp -r 1 2)
    processed/clustered         # MDance output
    network/distmat             # distance coefficient matrix
    network/covarmat            # covariance coefficient matrix
    network/mimat               # mutual information matrix
    network/wisp                # WISP inputs and outputs
)

for dir in "${stage_dirs[@]}"; do
    if [[ -d $model/$dir ]]; then
        echo "exists:  $model/$dir"
    else
        mkdir -p "$model/$dir"
        echo "created: $model/$dir"
    fi
done

# Copy the starting structure into the model directory (never overwrite)
if [[ -e $model/$structure.pdb ]]; then
    echo "pdb already in model directory, not overwritten: $model/$structure.pdb"
else
    cp "$pdb" "$model/$structure.pdb"
    echo "copied:  $model/$structure.pdb"
fi
