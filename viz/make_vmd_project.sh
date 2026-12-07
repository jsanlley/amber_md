#!/bin/bash

# Write a VMD file that loads every model of a project for a stage: each model's processed dry
# trajectories, one molecule per replica (prod) or one per model (equil), as viz/make_vmd.sh
# writes them for one model. All molecules of a model share its protein color (VIZ_COLORS,
# cycled over the models in the order found).
#
# Models are found under the project directory (links followed, as projects link md/<model> to
# data/): a *.conf file whose SYSTEM_NAME has a dry topology in a model folder next to it
# (<conf dir>/<model_dir>/processed/<SYSTEM_NAME>_dry.prmtop; model_dir is md unless make_md.sh
# was given another name). Other .conf files are skipped; models with no trajectories for the
# stage are reported and left out. Each model's representations come from its own config
# (LIGAND_NAME, VIZ_RESIDUES).
#
# Output: <project>/vmd/<project name>_<stage>.vmd, loading its files by paths relative to 'here',
# the file's own folder, written in full on its 'set here' line (through the project's links); an
# existing file is overwritten (it is generated).
#
# Usage: viz/make_vmd_project.sh [--max-depth N] <project_dir> <equil|prod>
#   --max-depth  how deep to look for model configs (default 3: <project>/md/<model>/<system>.conf)
# Then:          vmd -e <project_dir>/vmd/<project name>_<stage>.vmd

set -euo pipefail
here=$(dirname "$0")
source "$here/../lib/common.sh"
source "$here/../lib/vmd.sh"

usage() {
    echo "Usage: $0 [--max-depth N] <project_dir> <equil|prod>" >&2
    exit 2
}

depth=3
if [[ ${1:-} == --max-depth ]]; then
    [[ $# -ge 2 ]] || usage
    depth=$2
    require_int --max-depth "$depth"
    shift 2
fi
[[ $# -eq 2 ]] || usage
[[ -d $1 ]] || die "project directory not found: $1"
project=$(realpath -s "$1")
stage=$2
[[ $stage == equil || $stage == prod ]] || usage

# The model color cycle (each model's own config is loaded in its own subshell below)
# shellcheck source=/dev/null
source "$AMBER_MD_ROOT/config/defaults.conf"
read -r -a colors <<< "$VIZ_COLORS"
[[ ${#colors[@]} -gt 0 ]] || colors=(6)

vmd_dir=$project/vmd
name=$(basename "$project")
out=$vmd_dir/${name}_${stage}.vmd

# model_info <conf>: "<SYSTEM_NAME> <model folder>" when the config belongs to a model with a dry
# topology; nothing otherwise (a message on stderr when the config loads but nothing is processed
# yet, except for a config at the project's top level). Run in a subshell: every config sets the
# same global keys.
model_info() {
    (
        load_config "$1" > /dev/null 2>&1 || exit 0
        local d
        for d in "$(dirname "$1")"/*/; do
            d=${d%/}
            if [[ -f $(vmd_processed_dir "$d")/${SYSTEM_NAME}_dry.prmtop ]]; then
                echo "$SYSTEM_NAME $d"
                exit 0
            fi
        done
        # A config at the project's top level (e.g. a shared template) is skipped quietly
        [[ $(realpath -s "$(dirname "$1")") == "$project" ]] && exit 0
        echo "$SYSTEM_NAME: no processed dry topology next to $(vmd_relpath "$1" "$project") (skipped)" >&2
    )
}

blocks=""
summary=()
j=0
while IFS= read -r conf; do
    info=$(model_info "$conf")
    [[ -n $info ]] || continue
    sys=${info%% *}
    md_dir=${info#* }
    color=${colors[$((j % ${#colors[@]}))]}
    if model_blocks=$(load_config "$conf" > /dev/null && vmd_model_blocks "$md_dir" "$stage" "$vmd_dir" "$color"); then
        blocks+="# --- $sys (ColorID $color) ---------------------------------------------"$'\n'
        blocks+="$model_blocks"$'\n\n'
        summary+=("#   ColorID $color  $sys  ($(vmd_relpath "$md_dir" "$project"))")
        j=$((j + 1))
    fi
done < <(find -L "$project" -maxdepth "$depth" -name '*.conf' -type f 2>/dev/null | sort)

[[ $j -gt 0 ]] || die "no model with $stage trajectories found under $project (--max-depth $depth)"

mkdir -p "$vmd_dir"
{
    vmd_header viz/make_vmd_project.sh "$vmd_dir"
    echo "# --- project $name, $stage: $j model(s) ------------------------------------------"
    printf '%s\n' "${summary[@]}"
    echo
    printf '%s' "$blocks"
    echo "animate goto 0"
} > "$out"
echo "VMD file: $out ($j model(s))"
