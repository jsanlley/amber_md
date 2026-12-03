#!/bin/bash

# Shared cpptraj pieces for the process_<stage>.cpptraj inputs (min, heat, equil, prod). Source it
# after lib/common.sh and load_config. Each stage's run script runs its process file at the end,
# after 'mkdir -p dat' (the energy/thermo data files go in <stage>/dat).
#
#   cpptraj_readdata <tag>                 read <system>_<tag>.mdout as data sets <tag>[...]
#   cpptraj_writedata <file> <tag> <set>...
#                                          one data file with the columns <tag>[<set>] ...
#                                          (sets as cpptraj names them from an mdout: EPtot,
#                                          GMAX, RMS for minimization; Etot, EPtot, EKtot, TEMP,
#                                          PRESS, Density, VOLUME for MD; Density/PRESS only NPT)
#   cpptraj_align <out.nc> <rmsd file|-> <trajin line>...
#                                          autoimage, optional heavy-atom RMSD (RMSD_MASK, vs the
#                                          first frame), fit on FIT_MASK, write the aligned
#                                          trajectory
#   cpptraj_lastframe <in.nc> <out.pdb>    last frame of a trajectory as a pdb (picked by cpptraj)
#   plot_line                              analyze_md.py call that plots dat/*.dat -> plots/*.png
#                                          (local run scripts, after the processing; PLOT_PYTHON)

cpptraj_readdata() {
    echo "readdata ${SYSTEM_NAME}_$1.mdout name $1"
}

cpptraj_writedata() {
    local file=$1 tag=$2 set line
    shift 2
    line="writedata $file"
    for set in "$@"; do
        line+=" $tag[$set]"
    done
    echo "$line"
}

cpptraj_align() {
    local out=$1 rmsd=$2
    shift 2
    echo "parm $TOPOLOGY.prmtop"
    printf '%s\n' "$@"
    echo
    echo "autoimage"
    [[ $rmsd != - ]] && echo "rms rmsd_heavy $RMSD_MASK first out $rmsd"
    echo "rms fit $FIT_MASK"
    echo
    echo "trajout $out"
    echo "run"
}

plot_line() {
    echo "$PLOT_PYTHON $AMBER_MD_ROOT/analyze_md.py"
}

cpptraj_lastframe() {
    echo "clear actions"
    echo "clear trajin"
    echo "clear trajout"
    echo "trajin $1 lastframe"
    echo "trajout $2 pdb"
    echo "run"
}
