#!/bin/bash

# Calculate the ion counts for the solvated system from the output of the test solvation
# (tleap_solvate_test.in, see lib/tleap.sh):
#
#   salt pairs    N_salt = round(V * 1e-27 * SALT_CONC * N_A)
#                 V: box volume tleap prints after solvateoct (Å^3; 1 Å^3 = 1e-27 L)
#                 SALT_CONC: NaCl concentration in M (config, default 0.150)
#                 same formula as tools/calculate_salt.py (which takes mM)
#   neutralizing  net charge q (rounded) of the solute: |q| Na+ if q < 0, q Cl- if q > 0
#
# The tleap output is read for its last 'Total unperturbed charge:' and 'Volume:' lines (leap.log
# is appended to on every run, so the last ones belong to the latest run).
#
# Prints the counts to stderr, and the matching options for parm/write_build.sh to stdout:
#   ions=$(parm/calc_ions.sh system.conf tleap_solvate_test.out)
#   parm/write_build.sh $ions system.conf
# If the config sets NA_SALT/CL_SALT/NA_NEUTRAL/CL_NEUTRAL, write_build.sh uses those instead;
# they are printed here as well, next to the calculated values.
#
# Usage: parm/calc_ions.sh <system.conf> <tleap output or leap.log>

set -euo pipefail
source "$(dirname "$0")/../lib/common.sh"

[[ $# -eq 2 ]] || { echo "Usage: $0 <system.conf> <tleap output or leap.log>" >&2; exit 2; }

load_config "$1"
log=$2
[[ -f $log ]] || die "tleap output not found: $log"

volume=$(awk '/^ *Volume:/ {v = $2} END {print v}' "$log")
charge=$(awk '/Total unperturbed charge:/ {q = $NF} END {print q}' "$log")
[[ -n $volume ]] || die "no 'Volume:' line in $log (did solvateoct run?)"
[[ -n $charge ]] || die "no 'Total unperturbed charge:' line in $log (did 'charge' run?)"

read -r salt na_neutral cl_neutral < <(awk -v v="$volume" -v c="$SALT_CONC" -v q="$charge" 'BEGIN {
    NA = 6.02214076e23
    salt = int(v * 1e-27 * c * NA + 0.5)
    q = (q < 0) ? -int(-q + 0.5) : int(q + 0.5)
    print salt, (q < 0 ? -q : 0), (q > 0 ? q : 0)
}')

{
    echo "test solvation: volume $volume A^3, net charge $charge"
    echo "calculated ions (${SALT_CONC}M): Na+/Cl- $salt/$salt, neutralizing Na+ $na_neutral, Cl- $cl_neutral"
    if [[ -n ${NA_SALT:-}${CL_SALT:-}${NA_NEUTRAL:-}${CL_NEUTRAL:-} ]]; then
        echo "config sets (used by write_build.sh instead): NA_SALT=${NA_SALT:-} CL_SALT=${CL_SALT:-}" \
             "NA_NEUTRAL=${NA_NEUTRAL:-} CL_NEUTRAL=${CL_NEUTRAL:-}"
    fi
} >&2

echo "--salt $salt --na-neutral $na_neutral --cl-neutral $cl_neutral"
