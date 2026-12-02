#!/bin/bash

# Compare a directory of generated files against a golden fixture directory.
#
# By default both sides are normalized first, so only the values that change a simulation
# are compared (namelist values, masks, filenames, run lines), not comments or formatting:
#   all files      leading/trailing whitespace trimmed, repeated spaces collapsed, blank lines dropped
#   *.mdin         title line (first line, if it starts with #), '! ...' comments outside quotes
#                  and trailing commas dropped
#   *.in, *.cpptraj, *.mc
#                  trailing '# ...' comments dropped (full-line comments kept)
#   *.sh, *.slurm  kept as-is apart from whitespace (commented-out pmemd lines matter), except
#                  'wait' and 'set -euo pipefail' lines, which don't change the protocol, and
#                  'module load amber/<version>', compared as 'module load amber' (legacy loaded
#                  the default version; the new scripts pin it, LOCAL_ENV_SETUP)
#   *.sh, *.slurm, *.cpptraj
#                  relative folders in front of file names are dropped ('../../parm/tleap/x' and
#                  '../min/x' compare as 'x'): legacy copied files into each stage folder, the
#                  new scripts read them in place
#
# Usage: tests/golden_diff.sh [--raw] <fixture_dir> <generated_dir>
#   --raw   exact diff, no normalization
# Exit status: 0 = identical, 1 = differences found, 2 = usage error

set -euo pipefail

usage() {
    echo "Usage: $0 [--raw] <fixture_dir> <generated_dir>" >&2
    exit 2
}

raw=0
if [[ ${1:-} == --raw ]]; then
    raw=1
    shift
fi
[[ $# -eq 2 ]] || usage
fixture=$1
generated=$2
[[ -d $fixture ]] || { echo "not a directory: $fixture" >&2; exit 2; }
[[ -d $generated ]] || { echo "not a directory: $generated" >&2; exit 2; }

# normalize <file>: print the normalized contents of one file
normalize() {
    local file=$1
    case "$file" in
        *.mdin)
            # drop the title line; cut '!' comments only outside quotes ('!' is also the
            # mask NOT operator, e.g. '!@H='); drop trailing namelist commas
            awk 'NR == 1 && /^[[:space:]]*#/ { next }
                 {
                     q = 0; out = ""
                     for (i = 1; i <= length($0); i++) {
                         c = substr($0, i, 1)
                         if (c == "\047") q = !q
                         if (c == "!" && !q) break
                         out = out c
                     }
                     sub(/[[:space:]]*,[[:space:]]*$/, "", out)
                     print out
                 }' "$file"
            ;;
        *.in|*.cpptraj|*.mc)
            sed -e 's/\([^[:space:]#].*[^[:space:]]\)[[:space:]]\{1,\}#.*$/\1/' "$file"
            ;;
        *.sh|*.slurm)
            { grep -v -x -E '[[:space:]]*(wait|set -euo pipefail)[[:space:]]*' "$file" || true; } |
                sed -e 's|^\([[:space:]]*module load amber\)/[^[:space:]]*|\1|'
            ;;
        *)
            cat "$file"
            ;;
    esac | case "$file" in
        *.sh|*.slurm|*.cpptraj) sed -e 's#\(\.\./\)\{1,\}\([^[:space:]/]*/\)*##g' ;;
        *)                      cat ;;
    esac | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/[[:space:]]\{1,\}/ /g' | grep -v '^$' || true
}

# 1. Same set of files on both sides
status=0
if ! diff <(cd "$fixture" && find . -type f | sort) <(cd "$generated" && find . -type f | sort) > /dev/null; then
    echo "### file lists differ (< fixture, > generated)"
    diff <(cd "$fixture" && find . -type f | sort) <(cd "$generated" && find . -type f | sort) || true
    status=1
fi

# 2. Contents of files present on both sides
while IFS= read -r rel; do
    [[ -f $generated/$rel ]] || continue
    if [[ $raw -eq 1 ]]; then
        out=$(diff "$fixture/$rel" "$generated/$rel" || true)
    else
        out=$(diff <(normalize "$fixture/$rel") <(normalize "$generated/$rel") || true)
    fi
    if [[ -n $out ]]; then
        echo "### $rel"
        echo "$out"
        status=1
    fi
done < <(cd "$fixture" && find . -type f | sort)

[[ $status -eq 0 ]] && echo "identical: $fixture == $generated"
exit $status
