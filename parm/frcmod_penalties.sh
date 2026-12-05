#!/bin/bash

# List the parmchk2 terms with a high penalty score in one or more frcmod files.
#
# parmchk2 fills each missing bond/angle/torsion with the closest term it finds and writes how
# far that analogy is ('penalty score=N' in the comment column; 0 = exact type match). A large
# score means the term was borrowed from a chemically different group and deserves a look: e.g.
# nirmatrelvir's thioimidate C=N torsion in nrm_145 came from an aromatic X-CN-NA-X term
# (score 736.5), a ~3 kcal/mol barrier where a real C=N barrier is far higher, so the N-H
# flips between its two in-plane positions during MD.
#
# Reports only; it never stops the run. The last frcmod loaded wins for a term defined twice,
# so a listed term may be overridden by a later file (check the load order in tleap_build.in).
#
# Usage: frcmod_penalties.sh [-t threshold] file.frcmod [...]    (threshold default 50)

threshold=50
if [[ ${1:-} == -t ]]; then
    threshold=$2
    shift 2
fi
[[ $# -ge 1 ]] || { echo "Usage: $0 [-t threshold] file.frcmod [...]" >&2; exit 2; }

for f in "$@"; do
    awk -v t="$threshold" -v f="$(basename "$f")" '
        match($0, /penalty score= *[0-9.]+/) {
            s = substr($0, RSTART, RLENGTH); sub(/.*= */, "", s)
            if (s + 0 > t) { n++; printf "  %s: %s\n", f, $0 }
        }
        END {
            if (n) printf "parmchk2: %d term(s) in %s with penalty score > %s (borrowed from a different group: check them)\n", n, f, t
            else   printf "parmchk2: no term in %s with penalty score > %s\n", f, t
        }' "$f"
done
