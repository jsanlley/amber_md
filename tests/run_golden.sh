#!/bin/bash

# M3 check: generate a stage with the new generator for every test config whose legacy
# fixture contains that stage, and diff against the fixture (tests/golden_diff.sh).
#
# Usage: tests/run_golden.sh <stage> [ref]
#   stage   min, heat, equil, prod, build (parm/write_build.sh), parm_ncov (parm/make_parm_ncov.sh),
#           parm_cov (parm/make_parm_cov.sh), or prep (prep/make_prep.sh: min+heat+equil in one run, each
#           compared with its own fixture; more stages are added as their generators are written)
#   ref     only this reference set: stage | monolithic | protein_ligand
# Exit status: 0 = all identical, 1 = differences found
#
# Known, accepted differences:
#   all stages  the new run scripts read files in place by relative path (golden_diff.sh drops
#               the folders), so the protein_ligand 'cp' to the next stage lines are gone; no
#               progress echo lines; local run scripts export CUDA_DEVICE_ORDER=PCI_BUS_ID after
#               the module load (LOCAL_ENV_SETUP, M6.1: GPU indices as in nvidia-smi); local run
#               scripts start with the source_guard lines (lib/common.sh: a sourced script runs
#               itself as a child bash, so the terminal stays open; not in run_prod.slurm)
#   min       run_min.sh ends with the ambpdb <system>_minimized.pdb snapshot (protein_ligand
#               legacy; the stage and monolithic references had none)
#   processing  every stage writes process_<stage>.cpptraj (M5.2) and its run script ends with
#               'mkdir -p dat' + 'cpptraj -i process_<stage>.cpptraj': min (EPtot/GMAX/RMS per
#               round), heat (TEMP, energies, aligned trajectory, <system>_heated.pdb from cpptraj
#               instead of legacy ambpdb), equil (TEMP/PRESS/Density/energies, heavy-atom RMSD;
#               no ambpdb), prod (thermo, RMSD and 'run' added to the legacy aligned trajectory)
#   processed   equil and prod write their trajectory products to model/processed/{equil,prod}
#               (2026-12-03; equil also writes a backbone RMSF):
#               every EQUIL_PROCESS_STRIDE/PROD_PROCESS_STRIDE-th frame, fitted to the first
#               frame ('rms fit ... first'), solvated trajectory via 'outtraj', then 'strip
#               STRIP_MASK nobox parmout' + dry trajectory; prod adds RMSF, a dry average and dry
#               first/last/multi-frame pdbs, with the replica as the cpptraj variable $REP set by
#               the run scripts ('set REP = N' | cpptraj). Legacy file names and folders differ.
#   equil/prod  requil, equil and prod.mdin use 'irest=1' (legacy irest=0: same velocities, but a
#               new clock and a step-0 report; M6.2)
#   heat        heat.mdin continues rheat: 'irest=1, ntx=5' (legacy ntx=1 drew new velocities at
#               tempi; M5.3, Javier)
#   plots       local run_min/heat/equil/prod.sh end with '$PLOT_PYTHON <repo>/analyze_md.py'
#               (dat/*.dat -> plots/*.png; not in run_prod.slurm)
#   equil       one process_equil.cpptraj for every system (legacy: combine_equil.cpptraj in the
#               stage scripts, none in the monolithic one), and the representative pdb is the
#               last frame via a second 'lastframe' pass (legacy: onlyframes 50 50 1)
#   prod        prep/prod/1 holds prod.mdin, run_prod.sh and run_prod.slurm (legacy: the stage scripts
#               write no run_prod.sh; the monolithic one writes run_prod.slurm next to prod/, so
#               its fixture is assembled from prod/1 + that file); process_prod.cpptraj (M5)
#   build       legacy tleap inputs are compared as tleap_build.in; protein_ligand noncovalent has
#               an extra 'check pdb' line, the covalent one has no 'quit'
#   parm_ncov   only the ligand parametrization inputs are compared: antechamber/run_antechamber.sh
#               with the legacy antechamber/run_parm.sh, antechamber/tleap_lib.in with the legacy
#               tleap/parm_tleap.in (the build input is checked by 'build')
#   parm_cov    the .mc template (written when no .mc exists) with the legacy LIG_capped.mc, and
#               antechamber/run_antechamber.sh with the legacy antechamber/run_parm.sh. Accepted:
#               'module load amber' and the cp to ../tleap are in run_parm.sh; the DU grep is a
#               check that stops (or a fix with LIGAND_DU_TYPE); echo lines; parmchk2 reads the
#               .ac as before, with the frcmods in LIGAND_FRCMODS order; the sed that drops the
#               'ATTN, need revision' lines from the ff19SB frcmod (M5.3)

set -euo pipefail

tests=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$tests/.." && pwd)

usage() {
    echo "Usage: $0 <stage> [stage|monolithic|protein_ligand]" >&2
    exit 2
}
[[ $# -ge 1 && $# -le 2 ]] || usage
stage=$1
only_ref=${2:-}

# generator, and the stage directories it writes (compared one by one)
case "$stage" in
    min)   generator=$repo/prep/make_min.sh;   substages=(.) ;;
    heat)  generator=$repo/prep/make_heat.sh;  substages=(.) ;;
    equil) generator=$repo/prep/make_equil.sh; substages=(.) ;;
    prod)  generator=$repo/prep/make_prod.sh;  substages=(.) ;;
    build) generator=$repo/parm/write_build.sh; substages=(.) ;;
    parm_ncov) generator=$repo/parm/make_parm_ncov.sh; substages=(.) ;;
    parm_cov)  generator=$repo/parm/make_parm_cov.sh;  substages=(.) ;;
    prep)  generator=$repo/prep/make_prep.sh;  substages=(min heat equil) ;;
    *)     echo "no generator for stage: $stage" >&2; usage ;;
esac

# fixture_dir <ref> <variant> <stage>: where the legacy output of a stage lives
fixture_dir() {
    if [[ $3 == prod ]]; then
        prod_fixture_dir "$1" "$2"
        return
    fi
    if [[ $3 == build ]]; then
        build_fixture_dir "$1" "$2"
        return
    fi
    case "$1" in
        stage|monolithic) echo "$tests/fixtures/$1/$2/$3" ;;
        protein_ligand)   echo "$tests/fixtures/$1/$2/prep/$3" ;;
    esac
}

# prod_fixture_dir <ref> <variant>: production fixtures differ in layout between references
prod_fixture_dir() {
    local fx=$tests/fixtures/$1/$2
    case "$1" in
        stage)          echo "$tests/fixtures/stage/common/prod" ;;   # same for every variant
        protein_ligand) echo "$fx/prod/1" ;;
        monolithic)
            # prod/1 + the run_prod.slurm the legacy script wrote next to prod/
            [[ -d $fx/prod/1 ]] || { echo "$fx/prod/1"; return; }
            local merged=$tmp/fixture/monolithic/$2
            mkdir -p "$merged"
            cp "$fx"/prod/1/* "$fx/run_prod.slurm" "$merged/"
            echo "$merged"
            ;;
    esac
}

# build_fixture_dir <ref> <variant>: the legacy tleap build input, renamed tleap_build.in
# (stage: 1-prep/make_prep_*.sh; protein_ligand: 2-make_prep.sh / 1-make_parm.sh)
build_fixture_dir() {
    local fx=$tests/fixtures/$1/$2 legacy=""
    case "$1" in
        stage)          legacy=$(ls "$fx"/prep/*.in 2>/dev/null | head -1) ;;
        protein_ligand) legacy=$(ls "$fx"/parm/tleap/solvate_tleap.in "$fx"/parm/tleap/parm_tleap_customaa.in 2>/dev/null | head -1) ;;
    esac
    if [[ -z $legacy ]]; then
        echo "$fx/none"          # no legacy build input for this config
        return
    fi
    local merged=$tmp/fixture/build/$1/$2
    mkdir -p "$merged"
    cp "$legacy" "$merged/tleap_build.in"
    echo "$merged"
}

# fixture_stage <substage>: stage name of a generated subdirectory ('.' = the stage itself)
fixture_stage() {
    if [[ $1 == . ]]; then echo "$stage"; else echo "$1"; fi
}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# parm_ncov: the generator reads the PDB files from the model directory (its current directory)
# and writes several files; only the ligand parametrization inputs have legacy counterparts
if [[ $stage == parm_ncov ]]; then
    status=0
    for conf in "$tests"/configs/protein_ligand/noncovalent.conf; do
        [[ -n $only_ref && $only_ref != protein_ligand ]] && continue
        fx=$tests/fixtures/protein_ligand/noncovalent/parm
        echo "== protein_ligand/noncovalent"
        model=$tmp/model
        mkdir -p "$model/parm/tleap" "$model/parm/antechamber" "$tmp/fixture" "$tmp/generated"
        ( cd "$model" && touch sys.pdb LIG.pdb && bash "$generator" "$conf" > /dev/null )
        cp "$fx/antechamber/run_parm.sh" "$tmp/fixture/run_antechamber.sh"
        cp "$fx/tleap/parm_tleap.in" "$tmp/fixture/tleap_lib.in"
        cp "$model/parm/antechamber/run_antechamber.sh" "$model/parm/antechamber/tleap_lib.in" "$tmp/generated/"
        if ! bash "$tests/golden_diff.sh" "$tmp/fixture" "$tmp/generated" | sed 's/^/  /'; then
            status=1
        fi
    done
    exit $status
fi

# parm_cov: first run without a .mc (writes the template and stops), then generate
if [[ $stage == parm_cov ]]; then
    status=0
    for conf in "$tests"/configs/protein_ligand/covalent.conf; do
        [[ -n $only_ref && $only_ref != protein_ligand ]] && continue
        fx=$tests/fixtures/protein_ligand/covalent/parm/antechamber
        echo "== protein_ligand/covalent"
        model=$tmp/model
        mkdir -p "$model/parm/tleap" "$model/parm/antechamber" "$tmp/fixture" "$tmp/generated"
        ( cd "$model" && touch sys.pdb LIG_capped.pdb
          bash "$generator" "$conf" > /dev/null 2>&1 || true      # template .mc only
          cp LIG_capped.mc "$tmp/generated/"
          bash "$generator" "$conf" > /dev/null )
        cp "$fx/LIG_capped.mc" "$tmp/fixture/LIG_capped.mc"
        cp "$fx/run_parm.sh" "$tmp/fixture/run_antechamber.sh"
        cp "$model/parm/antechamber/run_antechamber.sh" "$tmp/generated/"
        if ! bash "$tests/golden_diff.sh" "$tmp/fixture" "$tmp/generated" | sed 's/^/  /'; then
            status=1
        fi
    done
    exit $status
fi

status=0
for conf in "$tests"/configs/*/*.conf; do
    ref=$(basename "$(dirname "$conf")")
    variant=$(basename "$conf" .conf)
    [[ -n $only_ref && $ref != "$only_ref" ]] && continue

    # skip configs whose fixture has none of the stages this generator writes
    found=0
    for sub in "${substages[@]}"; do
        [[ -d $(fixture_dir "$ref" "$variant" "$(fixture_stage "$sub")") ]] && found=1
    done
    [[ $found -eq 1 ]] || continue

    out=$tmp/$ref/$variant
    echo "== $ref/$variant"
    bash "$generator" "$conf" "$out" > /dev/null
    for sub in "${substages[@]}"; do
        fixture=$(fixture_dir "$ref" "$variant" "$(fixture_stage "$sub")")
        [[ -d $fixture ]] || continue
        [[ $sub != . ]] && echo "  -- $sub"
        if ! bash "$tests/golden_diff.sh" "$fixture" "$out/$sub" | sed 's/^/  /'; then
            status=1
        fi
    done
done

exit $status
