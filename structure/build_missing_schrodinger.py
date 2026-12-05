"""Build missing residues and side chains with the Schrödinger API (run with $SCHRODINGER/run).

Input: the heavy-atom selection written by prepare_structure.py --write-selection (protein chains
in sequence numbering + waters). Output: a heavy-atom PDB for prepare_structure.py --model.

  1. missing terminal residues (--grow CHAIN:after:RES[,...], e.g. A:305:GLN,B:305:GLN) are grown
     from the C of the residue they follow, with the Schrödinger peptide fragments
     (schrodinger.protein.buildpeptide.grow_fragment)
  2. the grown residues and the side chains with missing atoms are placed with Prime side-chain
     prediction (prepwizard -fillsidechains, OPLS4, the rest of the structure fixed)
  3. hydrogens removed; written as PDB with the input residue numbering

Usage: $SCHRODINGER/run build_missing_schrodinger.py <selection.pdb> <model.pdb> [--grow ...]
Requires a Schrödinger license with Prime (module load schrodinger/2025u2).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

from schrodinger import structure
from schrodinger.protein import buildpeptide
from schrodinger.structutils import build


def last_c(st, chain, resnum):
    for a in st.atom:
        if a.chain == chain and a.resnum == resnum and a.pdbname.strip() == 'C':
            return a.index
    sys.exit(f'no C atom in chain {chain} residue {resnum}')


def grow(st, chain, after, resname):
    """Grow one residue after chain/after (C-terminal extension)."""
    c = last_c(st, chain, after)
    # the grow replaces a hydrogen on the C: the open valence after hydrogen addition
    build.add_hydrogens(st, atom_list=[c])
    h = [n.index for n in st.atom[c].bonded_atoms if n.element == 'H']
    if not h:
        sys.exit(f'chain {chain} {after}: no open valence on C to grow from')
    buildpeptide.grow_fragment(st, c, h[0], 'peptide', resname, direction='forward(N-to-C)')
    new = [r for r in st.residue if r.chain == chain and r.pdbres.strip() == resname
           and r.resnum not in {x.resnum for x in st.residue if x.chain == chain and x.resnum <= after}]
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('selection')
    ap.add_argument('out')
    ap.add_argument('--grow', default='')
    args = ap.parse_args()

    st = structure.StructureReader.read(args.selection)
    grown = set()
    for item in filter(None, args.grow.split(',')):
        chain, after, resname = item.split(':')
        after = int(after)
        before = {(r.chain, r.resnum) for r in st.residue}
        grow(st, chain, after, resname)
        new = [r for r in st.residue if r.chain == chain and (r.chain, r.resnum) not in before]
        print(f'grown chain {chain}: ' + ' '.join(f'{r.pdbres.strip()}{r.resnum}' for r in new))
        # keep the residue asked for; the fragment's terminal cap (if any) is deleted
        keep = [r for r in new if r.pdbres.strip() == resname][:1]
        if not keep:
            sys.exit(f'chain {chain}: no {resname} among the grown residues')
        drop = [a.index for r in new if r not in keep for a in r.atom]
        for a in keep[0].atom:
            a.resnum = after + 1
        grown.add((chain, after + 1))
        if drop:
            st.deleteAtoms(drop)

    tmp = tempfile.mkdtemp(dir='.')
    try:
        inp = os.path.join(tmp, 'grown.mae')
        st.write(inp)
        # Prime side chains for incomplete residues (-fillsidechains); waters kept (-keepfarwat)
        cmd = [os.path.join(os.environ['SCHRODINGER'], 'utilities', 'prepwizard'), '-fillsidechains',
               '-keepfarwat', '-noprotassign', '-noimpref', '-noepik', '-NOJOBID', 'grown.mae', 'filled.mae']
        subprocess.run(cmd, cwd=tmp, check=True, stdout=open(os.path.join(tmp, 'pw.log'), 'w'),
                       stderr=subprocess.STDOUT)
        out = structure.StructureReader.read(os.path.join(tmp, 'filled.mae'))
        for line in open(os.path.join(tmp, 'pw.log')):
            if 'Prime' in line or 'missing' in line.lower():
                print('prepwizard:', line.strip())
    finally:
        shutil.copy(os.path.join(tmp, 'pw.log'), args.out + '.prepwizard.log') if os.path.exists(os.path.join(tmp, 'pw.log')) else None
        shutil.rmtree(tmp, ignore_errors=True)

    # the grown residues keep the fragment geometry: OPLS minimization of their atoms (and
    # their hydrogens) with every other atom frozen removes contacts with the protein
    if grown:
        from schrodinger.forcefield import minimizer
        idx = [a.index for r in out.residue if (r.chain, r.resnum) in grown for a in r.atom]
        minimizer.minimize_substructure(out, idx)
        print(f'minimized {len(idx)} atoms of the grown residues (OPLS, rest frozen)')
    build.delete_hydrogens(out)
    with open(args.out, 'w') as f:
        serial = 1
        for chain in out.chain:
            for r in chain.residue:
                name = r.pdbres.strip()
                name = {'HID': 'HIS', 'HIE': 'HIS', 'HIP': 'HIS', 'ASH': 'ASP', 'GLH': 'GLU',
                        'LYN': 'LYS', 'CYX': 'CYS', 'WAT': 'HOH'}.get(name, name)
                het = name == 'HOH'
                for a in r.atom:
                    an = a.pdbname.strip()
                    el = a.element
                    fn = f'{an:<4s}' if len(an) >= 4 else f' {an:<3s}'
                    rec = 'HETATM' if het else 'ATOM  '
                    f.write(f'{rec}{serial % 100000:5d} {fn} {name:>3s} {r.chain:1s}{r.resnum % 10000:4d}    '
                            f'{a.x:8.3f}{a.y:8.3f}{a.z:8.3f}  1.00  0.00          {el:>2s}\n')
                    serial += 1
            f.write('TER\n')
        f.write('END\n')
    print(f'wrote {args.out}')


if __name__ == '__main__':
    main()
