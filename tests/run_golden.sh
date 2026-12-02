#!/bin/bash

# M3 check: generate a stage with the new generator for every test config whose legacy
# fixture contains that stage, and diff against the fixture (tests/golden_diff.sh).
#
# Usage: tests/run_golden.sh <stage> [ref]
#   stage   min, heat, equil (more stages are added as their generators are written)
#   ref     only this reference set: stage | monolithic | protein_ligand
# Exit status: 0 = all identical, 1 = differences found
#
# Known, accepted differences:
#   all stages  protein_ligand run scripts copy files to the next stage and write ambpdb
#               snapshots; the new generators don't (deferred to M5)
#   equil       one process_equil.cpptraj for every system (legacy: combine_equil.cpptraj in the
#               stage scripts, none in the monolithic one), and the representative pdb is the
#               last frame via a second 'lastframe' pass (legacy: onlyframes 50 50 1)

set -euo pipefail

tests=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$tests/.." && pwd)

usage() {
    echo "Usage: $0 <stage> [stage|monolithic|protein_ligand]" >&2
    exit 2
}
[[ $# -ge 1 && $# -le 2 ]] || usage
stage=$1
only_ref=${2:-}

case "$stage" in
    min)  generator=$repo/prep/make_min.sh ;;
    heat) generator=$repo/prep/make_heat.sh ;;
    equil) generator=$repo/prep/make_equil.sh ;;
    *)   echo "no generator for stage: $stage" >&2; usage ;;
esac

# fixture_dir <ref> <variant>: where the legacy output of this stage lives
fixture_dir() {
    case "$1" in
        stage|monolithic) echo "$tests/fixtures/$1/$2/$stage" ;;
        protein_ligand)   echo "$tests/fixtures/$1/$2/prep/$stage" ;;
    esac
}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

status=0
for conf in "$tests"/configs/*/*.conf; do
    ref=$(basename "$(dirname "$conf")")
    variant=$(basename "$conf" .conf)
    [[ -n $only_ref && $ref != "$only_ref" ]] && continue
    fixture=$(fixture_dir "$ref" "$variant")
    [[ -d $fixture ]] || continue

    out=$tmp/$ref/$variant
    echo "== $ref/$variant"
    bash "$generator" "$conf" "$out" > /dev/null
    if ! bash "$tests/golden_diff.sh" "$fixture" "$out" | sed 's/^/  /'; then
        status=1
    fi
done

exit $status
