#!/bin/bash

# Generate golden fixtures from the legacy generators (M1: freeze legacy behavior).
#
# Each legacy script is run, unmodified, in its own empty directory under tests/fixtures/,
# with fixed example arguments. The legacy scripts only write files (cat/mkdir/cp/echo/chmod);
# nothing is executed (no tleap, pmemd.cuda, cpptraj, sbatch).
#
# Reference sets:
#   stage/           numbered stage generators in legacy/old_md_scripts/1-prep .. 5-prod
#   monolithic/      legacy/prep/make-mdin-peptide-full-main.sh
#   protein_ligand/  legacy/old_md_scripts/0-parm/old_protein*/ (1-make_parm, 2-make_prep, 3-make_md)
#
# Fixed example inputs (match the legacy MPro defaults):
#   system name = sys, ligand = LIG, ligand charge = 0, job name = job
#   protein length = 306, ligand residue = 307 (3-make_md.sh arguments)
#
# The legacy heredocs are unquoted, so $HOME and $AMBERHOME are expanded at generation
# time. They are pinned to the literal strings '$HOME' / '$AMBERHOME' here so the fixtures
# do not depend on who runs this or whether amber is loaded.
#
# Usage: tests/make_fixtures.sh            (from anywhere; refuses to overwrite tests/fixtures)

set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
fixtures=$repo/tests/fixtures
legacy=$repo/legacy/old_md_scripts

if [[ -e $fixtures ]]; then
    echo "fixtures already exist, not overwritten: $fixtures" >&2
    echo "(move or delete it first if you really want to regenerate)" >&2
    exit 1
fi

# run_legacy <output_dir> <script> [args...]
# Run one legacy script in a fresh directory with a pinned environment.
run_legacy() {
    local out=$1 script=$2
    shift 2
    mkdir -p "$out"
    echo "== $script $* -> ${out#$repo/}"
    (
        cd "$out"
        env -i PATH="$PATH" HOME='$HOME' AMBERHOME='$AMBERHOME' bash "$script" "$@" > /dev/null
    )
}

# placeholder <dir> <file...>
# Empty input files that some legacy scripts cp (contents are not used by the fixtures).
placeholder() {
    local dir=$1
    shift
    mkdir -p "$dir"
    for f in "$@"; do : > "$dir/$f"; done
}

# ---------------------------------------------------------------------------
# stage/: numbered stage generators
# ---------------------------------------------------------------------------
stage=$fixtures/stage

# 1-prep (tleap inputs)
run_legacy "$stage/monomer/prep"          "$legacy/1-prep/make_prep_monomer.sh"          sys LIG
run_legacy "$stage/dimer/prep"            "$legacy/1-prep/make_prep_dimer.sh"            sys LIG
run_legacy "$stage/apo_dimer/prep"        "$legacy/1-prep/make_prep_apo.sh"              sys
run_legacy "$stage/customaa_monomer/prep" "$legacy/1-prep/make_prep_customaa_monomer.sh" sys LIG
run_legacy "$stage/customaa_dimer/prep"   "$legacy/1-prep/make_prep_customaa_dimer.sh"   sys LIG

# 2-min
for state in monomer dimer dimer_asym apo_monomer apo_dimer; do
    run_legacy "$stage/$state/min" "$legacy/2-min/make_min.sh" "$state" sys
done

# 3-heat
for state in monomer dimer dimer_asym; do
    run_legacy "$stage/$state/heat" "$legacy/3-heat/make_heat.sh" "$state" sys
done

# 4-equil (+ process_equil.cpptraj, which hard-codes the monomer fit mask :1-306)
for state in monomer dimer dimer_asym; do
    run_legacy "$stage/$state/equil" "$legacy/4-equil/make_equil_$state.sh" sys
done
run_legacy "$stage/monomer/equil" "$legacy/4-equil/make_process_equil.sh" sys

# 5-prod (no variant-specific values)
run_legacy "$stage/common/prod" "$legacy/5-prod/make_prod.slurm" sys job

# ---------------------------------------------------------------------------
# monolithic/: make-mdin-peptide-full-main.sh
# Note: the script uses $1 both as the state and as the system name, so output files
# are named <state>_min1.mdout etc. This is reproduced as-is.
# ---------------------------------------------------------------------------
for state in monomer dimer dimer_asym; do
    run_legacy "$fixtures/monolithic/$state" "$repo/legacy/prep/make-mdin-peptide-full-main.sh" "$state" job
done

# ---------------------------------------------------------------------------
# protein_ligand/: old_protein-ligand-non-covalent and old_protein_ligand_custom_aa
# 3-make_md.sh copies parm/tleap/*solvated.* into prep/min, so placeholders are created
# first and removed afterwards (only generated files are kept).
# ---------------------------------------------------------------------------
pl=$fixtures/protein_ligand
noncov=$legacy/0-parm/old_protein-ligand-non-covalent
cov=$legacy/0-parm/old_protein_ligand_custom_aa

# non-covalent
placeholder "$pl/noncovalent" sys.pdb
run_legacy "$pl/noncovalent" "$noncov/1-make_parm.sh" LIG 0
run_legacy "$pl/noncovalent" "$noncov/2-make_prep.sh" sys LIG
placeholder "$pl/noncovalent/parm/tleap" sys_solvated.prmtop sys_solvated.pdb sys_solvated.inpcrd
run_legacy "$pl/noncovalent" "$noncov/3-make_md.sh" 306 307 sys

# covalent (custom amino acid)
placeholder "$pl/covalent" sys.pdb LIG_capped.pdb
run_legacy "$pl/covalent" "$cov/1-make_parm.sh" LIG sys 0
placeholder "$pl/covalent/parm/tleap" sys_solvated.prmtop sys_solvated.pdb sys_solvated.inpcrd
run_legacy "$pl/covalent" "$cov/3-make_md.sh" 306 307 sys

# Remove the placeholder inputs (and the copies the legacy scripts made of them)
find "$pl" -type f -empty -delete

echo "fixtures written to ${fixtures#$repo/}"
