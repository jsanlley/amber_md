"""Protonation check of a capped custom residue with LigPrep/Epik (run with $SCHRODINGER/run).

Before parametrizing a covalent ligand (make_parm_cov.sh), or before reusing a published
parameter set, check that the protonation drawn in the capped residue (build_capped.py --sdf)
is the one Epik predicts at the simulation pH:
  1. LigPrep with Epik Classic (-epik) and with Epik 7 (-epikx) on each input, at --ph ± --pht,
     keeping the input stereocentres (-g) and one stereoisomer
  2. every output state is checked against the first input: same heavy-atom connectivity (the
     covalent bond to the residue included: no state may lose it) and same stereocentres
  3. per state: total charge, Epik population / state penalty, and the heavy atoms whose
     hydrogens or formal charge differ from the first input, with Epik's aqueous pKa there

More inputs (the same molecule drawn in other protonation forms, e.g. the anion of an imine N)
show whether the answer depends on the input: Epik 7 can keep an unlikely input form (it
returned the thioimidate anion for nirmatrelvir from the anion input, against its own pKa of
11.9), Epik Classic converges. Epik predicts the state in water: a protein site (e.g. an
oxyanion hole) can shift it; the report is a check, not a proof.

Usage: $SCHRODINGER/run check_protonation_schrodinger.py capped.sdf [other_forms.sdf ...]
           [--ph 7.4] [--pht 2.0] [--report report.txt]
Requires a Schrödinger license with LigPrep and Epik (module load schrodinger/2025u2).
Writes <input>_lp_epik.mae and <input>_lp_epikx.mae next to each input.
"""
import argparse
import os

from schrodinger import structure
from schrodinger.job import jobcontrol
from schrodinger.structutils.analyze import get_chiral_atoms

METHODS = {'Epik Classic': '-epik', 'Epik 7': '-epikx'}


def sdf_names(path):
    """Atom names from the SDF alias lines (build_capped.py --sdf), 1-based index -> name."""
    names, lines = {}, open(path).read().split('\n')
    for i, line in enumerate(lines):
        if line.startswith('A  ') and i + 1 < len(lines):
            names[int(line.split()[1])] = lines[i + 1].strip()
        if line.startswith('$$$$'):
            break
    return names


def heavy_graph(st):
    """Heavy atoms in order (element) and their bonds, by heavy-atom rank."""
    heavy = [a for a in st.atom if a.element != 'H']
    rank = {a.index: k for k, a in enumerate(heavy)}
    bonds = {frozenset((rank[b.atom1.index], rank[b.atom2.index])) for b in st.bond
             if b.atom1.index in rank and b.atom2.index in rank}
    return heavy, [a.element for a in heavy], bonds


def h_count(atom):
    return sum(1 for n in atom.bonded_atoms if n.element == 'H')


def run_ligprep(inp, out, flag, ph, pht):
    cmd = [os.path.join(os.environ['SCHRODINGER'], 'ligprep'), '-isd', inp, '-omae', out, flag,
           '-ph', str(ph), '-pht', str(pht), '-g', '-s', '1']
    job = jobcontrol.launch_job(cmd)
    job.wait()
    if not job.succeeded():
        raise SystemExit(f'ligprep failed ({job.Status}): {" ".join(cmd)}')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('inputs', nargs='+', help='SDF of the capped residue; the first is the reference form')
    ap.add_argument('--ph', type=float, default=7.4)
    ap.add_argument('--pht', type=float, default=2.0)
    ap.add_argument('--report')
    args = ap.parse_args()

    out_lines = []
    log = lambda s='': (out_lines.append(s), print(s))

    ref = next(structure.StructureReader(args.inputs[0]))
    names = sdf_names(args.inputs[0])
    ref_heavy, ref_el, ref_bonds = heavy_graph(ref)
    ref_chiral = get_chiral_atoms(ref)
    label = lambda k: f'{names.get(ref_heavy[k].index, ref_heavy[k].element + str(ref_heavy[k].index))}'
    ref_state = [(h_count(a), a.formal_charge) for a in ref_heavy]
    log(f'reference {args.inputs[0]}: charge {ref.formal_charge:+d}, {len(ref_heavy)} heavy atoms, '
        f'{len(ref_chiral)} stereocentres; pH {args.ph} ± {args.pht}')

    top = {}
    for inp in args.inputs:
        base = os.path.splitext(inp)[0]
        log(f'\n== input {inp}')
        for method, flag in METHODS.items():
            out = f'{base}_lp_{flag.lstrip("-")}.mae'
            run_ligprep(inp, out, flag, args.ph, args.pht)
            for k, st in enumerate(structure.StructureReader(out), 1):
                heavy, el, bonds = heavy_graph(st)
                if el != ref_el or bonds != ref_bonds:
                    lost = sorted('-'.join(label(i) for i in b) for b in ref_bonds - bonds)
                    raise SystemExit(f'{out} state {k}: heavy-atom connectivity changed '
                                     f'(bonds lost: {lost or "none"}; order or elements differ)')
                chiral = get_chiral_atoms(st)
                stereo = 'stereo kept' if chiral == ref_chiral else f'STEREO CHANGED {chiral}'
                p = st.property
                pop = p.get('r_epik_Population')
                pen = p.get('r_epik_State_Penalty')
                diff = []
                for i, a in enumerate(heavy):
                    if (h_count(a), a.formal_charge) != ref_state[i]:
                        pka = a.property.get('r_epik_H2O_pKa')
                        diff.append(f'{label(i)} {ref_state[i][0]}H{ref_state[i][1]:+d} -> '
                                    f'{h_count(a)}H{a.formal_charge:+d}' + (f' (pKa {pka:.1f})' if pka else ''))
                # pKa values Epik reports on atoms that keep the reference state
                pkas = [f'{label(i)} {a.property["r_epik_H2O_pKa"]:.1f}±{a.property.get("r_epik_H2O_pKa_uncertainty", 0):.1f}'
                        for i, a in enumerate(heavy) if a.property.get('r_epik_H2O_pKa') is not None]
                log(f'  {method} state {k}: charge {st.formal_charge:+d}'
                    + (f', population {pop:.2f}' if pop is not None else '')
                    + (f', penalty {pen:.2f}' if pen is not None else '')
                    + f'; {stereo}; ' + ('same protonation as the reference' if not diff
                                         else 'differs: ' + '; '.join(diff)))
                if pkas:
                    log(f'      Epik aqueous pKa: {", ".join(pkas)}')
                if k == 1:
                    top.setdefault(method, []).append(not diff)

    log('\nsummary (top state per input):')
    for method, same in top.items():
        log(f'  {method}: ' + ', '.join(f'{os.path.basename(i)} -> {"reference form" if s else "other form"}'
                                       for i, s in zip(args.inputs, same)))
    log('Epik predicts the state in water; a binding site can shift it (see the docstring).')
    if args.report:
        with open(args.report, 'w') as f:
            f.write('\n'.join(out_lines) + '\n')


if __name__ == '__main__':
    main()
