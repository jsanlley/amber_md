#!/bin/bash

# Starting with a prepared pdb file, create the model directory tree used by the
# amber_md scripts to store the outputs of each stage (see README.md, "Output layout").
#
# model/
#   <structure>.pdb
#   parm/          antechamber/ (if a ligand is present), tleap/ (topology files)
#   prep/          min/, heat/, equil/
#   prod/          1/ .. N/ (one directory per replica)
#   processed/     clustered/ (MDance output)
#   network/       distmat/, covarmat/, mimat/, wisp/
#
# The script only creates directories and copies the pdb; it does not run anything.
# Re-running it on an existing model directory is safe: existing directories are kept
# and an existing pdb is never overwritten.

set -euo pipefail

usage() {
    echo "Usage: $0 <structure.pdb> [model_dir] [n_replicas]" >&2
    echo "  structure.pdb  prepared pdb (hydrogens, caps, ligand naming; see README 'Input structure')" >&2
    echo "  model_dir      directory to create (default: pdb name without .pdb)" >&2
    echo "  n_replicas     number of production replicas, prod/1..N (default: 3)" >&2
    exit 2
}

[[ $# -ge 1 && $# -le 3 ]] || usage

pdb=$1
[[ -f $pdb ]] || { echo "pdb file not found: $pdb" >&2; exit 2; }
[[ $pdb == *.pdb ]] || { echo "expected a .pdb file: $pdb" >&2; exit 2; }

structure=$(basename "$pdb" .pdb)
model=${2:-$structure}
n_replicas=${3:-3}
[[ $n_replicas =~ ^[1-9][0-9]*$ ]] || { echo "n_replicas must be a positive integer: $n_replicas" >&2; exit 2; }

# Stage directories (relative to the model directory)
stage_dirs=(
    parm/antechamber            # ligand parametrization output files
    parm/tleap                  # system solvation and topology files
    prep/min
    prep/heat
    prep/equil
    processed/clustered         # MDance output
    network/distmat             # distance coefficient matrix
    network/covarmat            # covariance coefficient matrix
    network/mimat               # mutual information matrix
    network/wisp                # WISP inputs and outputs
)

# Production replicas: prod/1 .. prod/N
for ((rep = 1; rep <= n_replicas; rep++)); do
    stage_dirs+=("prod/$rep")
done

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
