#!/bin/bash

# Shared tleap pieces for the parm stage. Source it after lib/common.sh and load_config:
#   source "$(dirname "$0")/../lib/common.sh"
#   source "$(dirname "$0")/../lib/tleap.sh"
#
# The test solvation and the final build must load exactly the same force fields and ligand
# parameters, so both are written from these functions:
#   tleap_sources        leaprc lines (ligand FF, water model, protein FF)
#   tleap_ligand_loads   ligand parameter files for LIGAND_MODE (nothing for apo systems)
#   tleap_load_solvate   loadpdb + solvateoct (truncated octahedron, BOX_PAD Å, iso)
#   tleap_solvate_test   the whole test solvation input (no ions, nothing saved): its output gives
#                        the box volume and net charge for parm/calc_ions.sh

tleap_sources() {
    echo "source leaprc.$FF_LIGAND"
    echo "source leaprc.water.$WATER"
    echo "source leaprc.protein.$FF_PROTEIN"
}

# noncovalent: ligand frcmod + library (from antechamber/parmchk2 and tleap_lib.in)
# covalent:    custom amino acid prepin + its frcmods, in the order given in LIGAND_FRCMODS
tleap_ligand_loads() {
    local frcmod
    case "$LIGAND_MODE" in
        noncovalent)
            echo "loadamberparams $LIGAND_FRCMOD"
            echo "loadoff $LIGAND_LIB"
            ;;
        covalent)
            echo "loadamberprep $LIGAND_PREPIN"
            for frcmod in $LIGAND_FRCMODS; do
                echo "loadamberparams $frcmod"
            done
            ;;
    esac
}

tleap_load_solvate() {
    echo "$LEAP_UNIT = loadpdb $PDB"
    echo "solvateoct $LEAP_UNIT $WATER_BOX $BOX_PAD iso"
}

# Test solvation: same force fields, ligand parameters and box as the build, without ions.
# 'charge' prints the net charge of the solute; solvateoct prints the box volume.
tleap_solvate_test() {
    tleap_sources
    echo
    tleap_ligand_loads
    echo
    echo "$LEAP_UNIT = loadpdb $PDB"
    echo "charge $LEAP_UNIT"
    echo "solvateoct $LEAP_UNIT $WATER_BOX $BOX_PAD iso"
    echo
    echo "quit"
}

# ---------------------------------------------------------------------------------------------
# Pieces shared by parm/make_parm_{apo,ncov,cov}.sh
#
#   parm_check_file <key> <file>   the file named by a config key must be a plain file name in
#                                  the current (model) directory
#   parm_write_tleap <parm_dir>    copies PDB into <parm_dir>/tleap and writes the test solvation
#   run_parm_header <conf>         start of run_parm.sh: environment, paths, error.log + ERR trap,
#                                  check_tleap
#   run_parm_build                 PART 1 + PART 4 of run_parm.sh, run in parm/tleap:
#                                  test solvation -> ion counts -> build
# The generated run_parm.sh starts in the parm directory; a mode-specific block (PART 2-3,
# ligand parametrization) goes between the header and the build, and must end back there.

parm_check_file() {
    [[ $2 != */* ]] || die "$1 must be a file name in the model directory: $2"
    [[ -f $2 ]] || die "$1 not found in the current (model) directory: $2"
}

parm_write_tleap() {
    cp "$PDB" "$1/tleap/$PDB"
    tleap_solvate_test > "$1/tleap/tleap_solvate_test.in"
}

run_parm_header() {
    cat << RUN
#!/bin/bash

$(source_guard)

# -E: the ERR trap below also fires inside functions and command substitutions
set -Eeuo pipefail
$LOCAL_ENV_SETUP

amber_md=$AMBER_MD_ROOT
conf=$1
cd "\$(dirname "\$0")"

# Errors go to the screen and to parm/error.log (fresh on each run, deleted when the run
# succeeds); a failing command reports itself and its line instead of exiting silently
log=\$PWD/error.log
: > "\$log"
exec 2> >(tee -a "\$log" >&2)
trap 'echo "FAILED (exit \$?) at line \$LINENO: \$BASH_COMMAND" >&2' ERR

# tleap exits 0 even when the input has errors: check its summary line, and print the
# error lines of its output (tleap writes them there, not to the screen)
check_tleap() {
    grep -q "Errors = 0;" "\$1" && return
    {
        echo "tleap reported errors in \$PWD/\$1:"
        grep -E -B1 -A2 'Error|FATAL' "\$1" || true
        grep -E 'Errors = ' "\$1" || echo "(no 'Errors =' summary line: tleap did not finish)"
    } >&2
    exit 1
}
RUN
}

run_parm_build() {
    cat << 'RUN'

# PART 1: test solvation -> box volume and net charge -> ion counts
cd tleap
echo 'Running test solvation...'
tleap -f tleap_solvate_test.in > tleap_solvate_test.out
check_tleap tleap_solvate_test.out
ions=$(bash "$amber_md/parm/calc_ions.sh" "$conf" tleap_solvate_test.out)

# PART 4: build the solvated system
echo 'Building solvated system...'
bash "$amber_md/parm/write_build.sh" --force $ions "$conf" .
tleap -f tleap_build.in > tleap_build.out
check_tleap tleap_build.out
rm -f "$log"
echo 'Done!'
RUN
}
