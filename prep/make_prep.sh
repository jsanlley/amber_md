#!/bin/bash

# Write all preparation stages for a system: minimization, heating and equilibration
# (prep/min, prep/heat, prep/equil), using the same system config for each.
#
# Thin wrapper around prep/make_min.sh, prep/make_heat.sh and prep/make_equil.sh; see those
# scripts for what each stage contains. A stage that was already generated is skipped
# ('file already exists...') unless --force is given.
#
# Also writes <prep_dir>/run_prep.sh, which runs the three stages in order (each stage can still
# be run on its own from its folder).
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

# Run script for all preparation stages
run_prep=$prep/run_prep.sh
if [[ -e $run_prep && ${#force_flag[@]} -eq 0 ]]; then
    echo "file already exists... ($run_prep)"
    exit 0
fi
{
    echo '#!/bin/bash'
    echo
    source_guard
    echo
    cat << 'EOF'
# Run the preparation stages in order: minimization, heating, equilibration. Each stage runs in
# its own folder and ends with its processing (process_<stage>.cpptraj -> <stage>/dat); check
# those outputs before production. A stage can also be run on its own: cd min && ./run_min.sh

set -euo pipefail
cd "$(dirname "$0")"

echo 'Running minimization...'
(cd min && ./run_min.sh)

echo 'Running heating...'
(cd heat && ./run_heat.sh)

echo 'Running equilibration...'
(cd equil && ./run_equil.sh)
echo 'Done!'
EOF
} > "$run_prep"
chmod +x "$run_prep"
echo "preparation run script written to $run_prep"
