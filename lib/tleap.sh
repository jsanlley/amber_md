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
