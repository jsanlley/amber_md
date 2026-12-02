#!/bin/bash

# M3 check: generate a stage with the new generator for every test config whose legacy
# fixture contains that stage, and diff against the fixture (tests/golden_diff.sh).
#
# Usage: tests/run_golden.sh <stage> [ref]
#   stage   min, heat, equil, or prep (prep/make_prep.sh: min+heat+equil in one run, each
#           compared with its own fixture; more stages are added as their generators are written)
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

# generator, and the stage directories it writes (compared one by one)
case "$stage" in
    min)   generator=$repo/prep/make_min.sh;   substages=(.) ;;
    heat)  generator=$repo/prep/make_heat.sh;  substages=(.) ;;
    equil) generator=$repo/prep/make_equil.sh; substages=(.) ;;
    prep)  generator=$repo/prep/make_prep.sh;  substages=(min heat equil) ;;
    *)     echo "no generator for stage: $stage" >&2; usage ;;
esac

# fixture_dir <ref> <variant> <stage>: where the legacy output of a stage lives
fixture_dir() {
    case "$1" in
        stage|monolithic) echo "$tests/fixtures/$1/$2/$3" ;;
        protein_ligand)   echo "$tests/fixtures/$1/$2/prep/$3" ;;
    esac
}

# fixture_stage <substage>: stage name of a generated subdirectory ('.' = the stage itself)
fixture_stage() {
    if [[ $1 == . ]]; then echo "$stage"; else echo "$1"; fi
}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

status=0
for conf in "$tests"/configs/*/*.conf; do
    ref=$(basename "$(dirname "$conf")")
    variant=$(basename "$conf" .conf)
    [[ -n $only_ref && $ref != "$only_ref" ]] && continue

    # skip configs whose fixture has none of the stages this generator writes
    found=0
    for sub in "${substages[@]}"; do
        [[ -d $(fixture_dir "$ref" "$variant" "$(fixture_stage "$sub")") ]] && found=1
    done
    [[ $found -eq 1 ]] || continue

    out=$tmp/$ref/$variant
    echo "== $ref/$variant"
    bash "$generator" "$conf" "$out" > /dev/null
    for sub in "${substages[@]}"; do
        fixture=$(fixture_dir "$ref" "$variant" "$(fixture_stage "$sub")")
        [[ -d $fixture ]] || continue
        [[ $sub != . ]] && echo "  -- $sub"
        if ! bash "$tests/golden_diff.sh" "$fixture" "$out/$sub" | sed 's/^/  /'; then
            status=1
        fi
    done
done

exit $status
