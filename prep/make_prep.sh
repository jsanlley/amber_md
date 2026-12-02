#!/bin/bash

# Write all preparation stages for a system: minimization, heating and equilibration
# (prep/min, prep/heat, prep/equil), using the same system config for each.
#
# Thin wrapper around prep/make_min.sh, prep/make_heat.sh and prep/make_equil.sh; see those
# scripts for what each stage contains. A stage that was already generated is skipped
# ('file already exists...') unless --force is given.
#
# Generates only; the run_*.sh scripts are executed separately.
#
# Usage: prep/make_prep.sh [-f|--force] <system.conf> [prep_dir]
#   prep_dir  default: prep (relative to the current directory, i.e. the model directory)
#   --force   overwrite files in stage directories that were already generated

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"

usage() {
    echo "Usage: $0 [-f|--force] <system.conf> [prep_dir]" >&2
    exit 2
}

force_flag=()
if [[ ${1:-} == -f || ${1:-} == --force ]]; then
    force_flag=(--force)
    shift
fi
[[ $# -ge 1 && $# -le 2 ]] || usage

conf=$1
prep=${2:-prep}

# Validate the config once before writing anything
load_config "$conf"

here=$(dirname "$0")
bash "$here/make_min.sh"   "${force_flag[@]}" "$conf" "$prep/min"
bash "$here/make_heat.sh"  "${force_flag[@]}" "$conf" "$prep/heat"
bash "$here/make_equil.sh" "${force_flag[@]}" "$conf" "$prep/equil"
