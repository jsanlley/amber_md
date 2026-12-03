#!/bin/bash

# Shared helpers for the amber_md generators. Source it, don't run it:
#   source "$(dirname "$0")/../lib/common.sh"
#
#   die <message>                       print to stderr and exit 2
#   require_int <name> <value>          exit unless value is a non-negative integer
#   require_keys <key...>               exit unless every config key is set (per-stage checks)
#   load_config <system.conf>           defaults + system config, validated, masks derived
#   make_stage_dir <dir> [force]        create a stage directory, refuse if it exists
#   steps_from_ps <ps>                  number of MD steps for a duration, using DT
#   pmemd_line <mdin> <tag> <prev> [traj]
#                                       one pmemd.cuda command of a run script
#   source_guard                        lines after the shebang of a local run script: when it is
#                                       sourced ('. run_prep.sh'), it runs itself as its own bash
#                                       process, so the terminal stays open

AMBER_MD_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

die() {
    echo "$*" >&2
    exit 2
}

require_int() {
    [[ $2 =~ ^[0-9]+$ ]] || die "$1 must be an integer: $2"
}

require_keys() {
    local key
    for key in "$@"; do
        [[ -n ${!key:-} ]] || die "config: $key is required for this stage"
    done
}

# load_config <system.conf>
# Source config/defaults.conf, then the system config, then check the keys every stage needs
# and fill in the values derived from them (masks, file names, scheduler names).
# Stage-specific keys (e.g. ion counts for tleap) are checked by that stage with require_keys.
load_config() {
    local conf=$1
    [[ -f $conf ]] || die "config file not found: $conf"

    # shellcheck source=/dev/null
    source "$AMBER_MD_ROOT/config/defaults.conf"
    # shellcheck source=/dev/null
    source "$conf"

    # Required for every system
    local key
    for key in SYSTEM_NAME NRES LIGAND_MODE; do
        [[ -n ${!key:-} ]] || die "$conf: $key is required"
    done
    require_int NRES "$NRES"

    case "$LIGAND_MODE" in
        none)
            LIGAND_NRES=0
            ;;
        noncovalent)
            [[ -n ${LIGAND_NAME:-} ]] || die "$conf: LIGAND_NAME is required for LIGAND_MODE=noncovalent"
            : "${LIGAND_NRES:=1}"
            require_int LIGAND_NRES "$LIGAND_NRES"
            ;;
        covalent)
            # The custom amino acid sits inside the protein numbering, so its mask cannot be
            # derived from NRES: it has to be given.
            [[ -n ${LIGAND_NAME:-} ]] || die "$conf: LIGAND_NAME is required for LIGAND_MODE=covalent"
            [[ -n ${LIGAND_MASK:-} ]] || die "$conf: LIGAND_MASK is required for LIGAND_MODE=covalent (e.g. :145)"
            LIGAND_NRES=0
            ;;
        *)
            die "$conf: LIGAND_MODE must be none, noncovalent or covalent: $LIGAND_MODE"
            ;;
    esac

    derive_defaults
}

# derive_defaults
# Fill in every value that depends on the system and was not set in the config.
# The defaults reproduce the legacy stage generators (legacy/old_md_scripts/2-min/make_min.sh,
# 3-heat/make_heat.sh, 4-equil/make_equil_*.sh):
#   PROTEIN_MASK          :1-NRES
#   LIGAND_MASK           :NRES+1  or  :NRES+1-NRES+LIGAND_NRES   (empty for apo)
#   MIN_PROTEIN_MASK      PROTEIN_MASK & !@H=        (min2)
#   MIN_BACKBONE_MASK     PROTEIN_MASK@CA,N,C,O      (min3)
#   MIN_LIGAND_MASK       LIGAND_MASK & !@H=         (min4; empty -> min4 is skipped)
#   HEAT_RESTRAINT_MASK   :1-(NRES+LIGAND_NRES)      (rheat)
#   EQUIL_RESTRAINT_MASK  :1-(NRES+LIGAND_NRES)      (requil)
#   FIT_MASK              PROTEIN_MASK@CA            (cpptraj alignment)
#   RMSD_MASK             PROTEIN_MASK&!@H=          (cpptraj heavy-atom RMSD, equil and prod)
#   RMSF_MASK             PROTEIN_MASK@C,CA,N        (cpptraj backbone RMSF by residue, prod)
#   PDB                   <SYSTEM_NAME>.pdb          (structure loaded by tleap)
#   TOPOLOGY              ../../parm/tleap/<SYSTEM_NAME>_solvated
#                         solvated prmtop/inpcrd without extension, relative to a stage folder
#                         (prep/min, prep/heat, prep/equil): stages read it in place; the
#                         replica folders (prep/prod/<rep>) are one level deeper, and
#                         prep/make_prod.sh adds the '../' to TOPOLOGY, PROCESSED and DRY_PRMTOP
#   PROCESSED             ../../processed            (model/processed, relative to a stage folder;
#                         equil and prod write to PROCESSED/equil and PROCESSED/prod)
#   DRY_PRMTOP            PROCESSED/<SYSTEM_NAME>_dry.prmtop   (written by process_equil/prod)
# Ligand parameter files loaded by tleap (names as written by the protein_ligand parm scripts,
# legacy/old_md_scripts/0-parm/old_protein*/1-make_parm.sh):
#   noncovalent  LIGAND_PDB=<LIG>.pdb (antechamber input),
#                LIGAND_FRCMOD=<LIG>.frcmod, LIGAND_LIB=<LIG>.lib
#   covalent     LIGAND_PDB=<LIG>_capped.pdb (capped custom amino acid); the other files are
#                named from its prefix (LIGAND_PDB without .pdb, e.g. LIG_capped):
#                LIGAND_MC=<prefix>.mc, LIGAND_PREPIN=<prefix>.prepin,
#                LIGAND_FRCMODS="<prefix>_gaff.frcmod <prefix>_ff19SB.frcmod" (load order: the
#                later file wins for parameters in both)
derive_defaults() {
    : "${PROTEIN_MASK:=:1-$NRES}"

    if [[ -z ${LIGAND_MASK:-} && $LIGAND_NRES -gt 0 ]]; then
        local ligand_start=$((NRES + 1))
        local ligand_end=$((NRES + LIGAND_NRES))
        LIGAND_MASK=":$ligand_start"
        [[ $LIGAND_NRES -gt 1 ]] && LIGAND_MASK=":$ligand_start-$ligand_end"
    fi
    : "${LIGAND_MASK:=}"

    : "${MIN_PROTEIN_MASK:=$PROTEIN_MASK & !@H=}"
    : "${MIN_BACKBONE_MASK:=$PROTEIN_MASK@CA,N,C,O}"
    if [[ -n $LIGAND_MASK ]]; then
        : "${MIN_LIGAND_MASK:=$LIGAND_MASK & !@H=}"
    fi
    : "${MIN_LIGAND_MASK:=}"

    : "${HEAT_RESTRAINT_MASK:=:1-$((NRES + LIGAND_NRES))}"
    : "${EQUIL_RESTRAINT_MASK:=:1-$((NRES + LIGAND_NRES))}"
    : "${FIT_MASK:=$PROTEIN_MASK@CA}"
    : "${RMSD_MASK:=$PROTEIN_MASK&!@H=}"
    : "${RMSF_MASK:=$PROTEIN_MASK@C,CA,N}"
    : "${PDB:=${SYSTEM_NAME}.pdb}"
    : "${TOPOLOGY:=../../parm/tleap/${SYSTEM_NAME}_solvated}"
    : "${PROCESSED:=../../processed}"
    : "${DRY_PRMTOP:=$PROCESSED/${SYSTEM_NAME}_dry.prmtop}"

    case "$LIGAND_MODE" in
        noncovalent)
            : "${LIGAND_PDB:=$LIGAND_NAME.pdb}"
            : "${LIGAND_FRCMOD:=$LIGAND_NAME.frcmod}"
            : "${LIGAND_LIB:=$LIGAND_NAME.lib}"
            ;;
        covalent)
            : "${LIGAND_PDB:=${LIGAND_NAME}_capped.pdb}"
            local prefix=${LIGAND_PDB%.pdb}
            : "${LIGAND_MC:=$prefix.mc}"
            : "${LIGAND_PREPIN:=$prefix.prepin}"
            : "${LIGAND_FRCMODS:=${prefix}_gaff.frcmod ${prefix}_ff19SB.frcmod}"
            ;;
    esac

    : "${JOB_NAME:=$SYSTEM_NAME}"
    : "${SCHED_JOB_NAME:=${JOB_NAME}_0_0}"
    : "${SCHED_OUTPUT:=${SYSTEM_NAME}_prod_rep_run_abv_%j.out}"
}

# make_stage_dir <dir> [force]
# Create a stage directory. As in the legacy generators, a stage that was already generated is
# left alone ('file already exists...') and the function returns 1 so the caller can skip it.
# An existing but empty directory (e.g. from make_filetree.sh) is used as-is; with force=1 a
# non-empty directory is reused and the generated files are overwritten.
make_stage_dir() {
    local dir=$1 force=${2:-0}
    if [[ -n $(ls -A "$dir" 2>/dev/null) && $force -ne 1 ]]; then
        echo "file already exists... ($dir)"
        return 1
    fi
    mkdir -p "$dir"
}

# steps_from_ps <ps>
# Number of MD steps for a duration in ps with timestep DT (same math as legacy/calculate_steps.py).
steps_from_ps() {
    awk -v ps="$1" -v dt="$DT" 'BEGIN { printf "%d\n", ps / dt + 0.5 }'
}

# pmemd_line <mdin> <tag> <prev> [traj]
# One pmemd.cuda command, chaining from the restart file of the previous step. Files are read
# where they are (nothing is copied between stages): the topology from $TOPOLOGY, the previous
# restart from its own stage folder.
#   mdin   input file, e.g. min1.mdin
#   tag    output name, e.g. min1 -> ${SYSTEM_NAME}_min1.{mdout,rst,info[,nc]} (in this folder)
#   prev   tag of the previous step, with its folder if it ran in another stage
#          (e.g. min1, ../min/min5 -> ../min/${SYSTEM_NAME}_min5.rst);
#          'solvated' starts from $TOPOLOGY.inpcrd
#   traj   1 to write a trajectory (-x ${SYSTEM_NAME}_<tag>.nc), default 0
pmemd_line() {
    local mdin=$1 tag=$2 prev=$3 traj=${4:-0}
    local s=$SYSTEM_NAME start dir=""
    if [[ $prev == solvated ]]; then
        start=$TOPOLOGY.inpcrd
    else
        [[ $prev == */* ]] && dir=${prev%/*}/
        start=${dir}${s}_${prev##*/}.rst
    fi
    local line="pmemd.cuda -O -i $mdin -o ${s}_${tag}.mdout -p $TOPOLOGY.prmtop -c $start -r ${s}_${tag}.rst -ref $start -inf ${s}_${tag}.info"
    [[ $traj -eq 1 ]] && line+=" -x ${s}_${tag}.nc"
    echo "$line"
}

# source_guard: written right after '#!/bin/bash' in every local run script. Sourcing a script
# ('. run_prep.sh') runs it in the terminal's own shell, where its 'set -e', 'exit', 'cd' and
# error log would act on that shell and close the terminal; sourced, the script instead runs
# itself as a child bash process and returns its exit status.
source_guard() {
    cat << 'GUARD'
# Sourced ('. run_x.sh')? Run this file as its own bash process instead, so 'set -e', 'exit',
# 'cd' and any redirections act on that process, never on the terminal's shell
if (return 0 2>/dev/null); then
    bash "${BASH_SOURCE[0]}" "$@"
    return $?
fi
GUARD
}
