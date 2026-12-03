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
#   cpptraj_process <solv.nc> <dry.nc> <rmsd> <rmsf|-> <average.pdb|-> <trajin line>...
#                                          equil/prod: autoimage, heavy-atom RMSD and fit on
#                                          FIT_MASK, both vs the first frame; optional backbone
#                                          RMSF by residue (RMSF_MASK); the solvated aligned
#                                          trajectory; then STRIP_MASK removed (DRY_PRMTOP
#                                          written), optional dry average structure, and the dry
#                                          aligned trajectory
#   cpptraj_dry_parm                       load DRY_PRMTOP as [dry] (once, after cpptraj_process)
#   cpptraj_dry_frames <dry.nc> <out.pdb> <frames> [pdb options]
#                                          frames of the dry trajectory as a pdb, read with the
#                                          [dry] topology ('lastframe', '1 1', '1 last N', ...)
#   processed_dirs <stage>                 'mkdir -p' line for the model/processed/<stage> folders
#                                          (equil, prod): trajectories/, pdb/, rmsd/dat/, rmsf/dat/
#   plot_line [dir...]                     analyze_md.py call that plots <dir>/dat/**.dat ->
#                                          <dir>/plots/** (local run scripts, after the
#                                          processing; PLOT_PYTHON; default dir '.'), with a
#                                          --ylim per PLOT_YLIM entry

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
    local line="$PLOT_PYTHON $AMBER_MD_ROOT/analyze_md.py" ylim
    for ylim in $PLOT_YLIM; do
        line+=" --ylim $ylim"
    done
    [[ $# -gt 0 ]] && line+=" $*"
    echo "$line"
}

cpptraj_process() {
    local solv=$1 dry=$2 rmsd=$3 rmsf=$4 average=$5
    shift 5
    echo "parm $TOPOLOGY.prmtop"
    printf '%s\n' "$@"
    echo
    echo "autoimage"
    echo "rms rmsd_heavy $RMSD_MASK first out $rmsd"
    echo "rms fit $FIT_MASK first"
    [[ $rmsf != - ]] && echo "atomicfluct rmsf $RMSF_MASK byres out $rmsf"
    echo "outtraj $solv"
    echo "strip $STRIP_MASK nobox parmout $DRY_PRMTOP"
    [[ $average != - ]] && echo "average $average pdb"
    echo
    echo "trajout $dry"
    echo "run"
}

cpptraj_dry_parm() {
    echo "parm $DRY_PRMTOP [dry]"
}

cpptraj_dry_frames() {
    local dry=$1 out=$2 frames=$3
    shift 3
    echo "clear actions"
    echo "clear trajin"
    echo "clear trajout"
    echo "trajin $dry $frames parm [dry]"
    echo "trajout $out pdb${*:+ $*} parm [dry]"
    echo "run"
}

processed_dirs() {
    local d=$PROCESSED/$1
    echo "mkdir -p $d/trajectories $d/pdb $d/rmsd/dat $d/rmsf/dat"
}

cpptraj_lastframe() {
    echo "clear actions"
    echo "clear trajin"
    echo "clear trajout"
    echo "trajin $1 lastframe"
    echo "trajout $2 pdb"
    echo "run"
}
