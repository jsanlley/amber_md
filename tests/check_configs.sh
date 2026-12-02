#!/bin/bash

# M2 check: every test config (tests/configs/<ref>/<variant>.conf), loaded through
# lib/common.sh, must give the same masks, step counts and SLURM fields as the legacy
# fixture it stands for (tests/fixtures/<ref>/<variant>). Only values present in the fixture
# are checked (e.g. apo_monomer has no heat/equil fixture).
#
# Usage: tests/check_configs.sh
# Exit status: 0 = all match, 1 = mismatches found

set -euo pipefail

tests=$(cd "$(dirname "$0")" && pwd)
fixtures=$tests/fixtures
fail=0

# value <file> <key>: value of 'key=...' in an mdin (quotes and trailing comma/comment removed)
value() {
    [[ -f $1 ]] || return 0
    # quoted values (masks) are taken whole, since '!' is also the mask NOT operator;
    # unquoted values are cut at the '!' comment
    grep -E "^[[:space:]]*$2[[:space:]]*=" "$1" | head -1 | sed -e "s/^[^=]*=[[:space:]]*//" |
        awk '{
            if (substr($0, 1, 1) == "\047") { split($0, q, "\047"); print q[2] }
            else { sub(/[[:space:]]*!.*$/, ""); sub(/,[[:space:]]*$/, ""); print }
        }'
}

# check <label> <expected-from-fixture> <got-from-config>
check() {
    [[ -z $2 ]] && return 0            # not in this fixture
    if [[ $2 != "$3" ]]; then
        echo "  MISMATCH $1: fixture='$2' config='$3'"
        fail=1
    fi
}

for conf in "$tests"/configs/*/*.conf; do
    ref=$(basename "$(dirname "$conf")")
    variant=$(basename "$conf" .conf)
    echo "== $ref/$variant"

    # fixture directories for this reference
    case "$ref" in
        stage)          fx=$fixtures/stage/$variant;              prod=$fixtures/stage/common/prod ;;
        monolithic)     fx=$fixtures/monolithic/$variant;         prod=$fx/prod/1 ;;
        protein_ligand) fx=$fixtures/protein_ligand/$variant/prep; prod=$fixtures/protein_ligand/$variant/prod/1 ;;
    esac
    slurm=$prod/run_prod.slurm
    [[ $ref == monolithic ]] && slurm=$fx/run_prod.slurm

    # load the config in a subshell so variables don't leak between configs
    (
        source "$tests/../lib/common.sh"
        load_config "$conf"

        check min2-mask   "$(value "$fx/min/min2.mdin" restraintmask)"    "$MIN_PROTEIN_MASK"
        check min3-mask   "$(value "$fx/min/min3.mdin" restraintmask)"    "$MIN_BACKBONE_MASK"
        check min4-mask   "$(value "$fx/min/min4.mdin" restraintmask)"    "$MIN_LIGAND_MASK"
        if [[ -d $fx/min && ! -f $fx/min/min4.mdin && -n $MIN_LIGAND_MASK ]]; then
            echo "  MISMATCH min4: fixture has no min4, config MIN_LIGAND_MASK='$MIN_LIGAND_MASK'"; exit 1
        fi
        check rheat-mask  "$(value "$fx/heat/rheat.mdin" restraintmask)"  "$HEAT_RESTRAINT_MASK"
        check heat-nstlim "$(value "$fx/heat/heat.mdin" nstlim)"          "$(steps_from_ps "$HEAT_PS")"
        check heat-ntwx   "$(value "$fx/heat/heat.mdin" ntwx)"            "$(steps_from_ps "$HEAT_WRITE_PS")"
        check requil-mask "$(value "$fx/equil/requil.mdin" restraintmask)" "$EQUIL_RESTRAINT_MASK"
        check equil-nstlim "$(value "$fx/equil/equil.mdin" nstlim)"       "$(steps_from_ps "$EQUIL_PS")"
        check requil-ntwx "$(value "$fx/equil/requil.mdin" ntwx)"         "$(steps_from_ps "$REQUIL_WRITE_PS")"
        check equil-ntwx  "$(value "$fx/equil/equil.mdin" ntwx)"          "$(steps_from_ps "$EQUIL_WRITE_PS")"
        check temp0       "$(value "$fx/heat/heat.mdin" temp0)"           "$TEMP"
        check fit-mask    "$(cat "$fx"/equil/*.cpptraj 2>/dev/null | sed -n 's/^rms fit //p' | head -1)" "$FIT_MASK"

        check prod-nstlim "$(value "$prod/prod.mdin" nstlim)"             "$(steps_from_ps "$((PROD_NS * 1000))")"
        check prod-ntpr   "$(value "$prod/prod.mdin" ntpr)"               "$(steps_from_ps "$PROD_PRINT_PS")"
        check prod-ntwx   "$(value "$prod/prod.mdin" ntwx)"               "$(steps_from_ps "$PROD_WRITE_PS")"
        if [[ -f $slurm ]]; then
            check job-name "$(sed -n 's/^ *#SBATCH --job-name=//p' "$slurm")" "$SCHED_JOB_NAME"
            check output   "$(sed -n 's/^ *#SBATCH --output=//p' "$slurm")"   "$SCHED_OUTPUT"
            check walltime "$(sed -n 's/^ *#SBATCH -t //p' "$slurm")"         "$SCHED_WALLTIME"
            check account  "$(sed -n 's/^ *#SBATCH --account=//p' "$slurm")"  "$SCHED_ACCOUNT"
        fi
        exit $fail
    ) || fail=1
done

[[ $fail -eq 0 ]] && echo "all configs match their fixtures"
exit $fail
