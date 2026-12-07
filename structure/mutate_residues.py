"""Apply substitution mutations to a prepared, tleap-ready pdb (output of prepare_structure.py).

A substitution is exact when the new residue's heavy atoms are already present in the parent
residue (TYR->ALA, GLU->ALA, TYR->PHE, ILE->VAL, X->GLY, ...): the atoms the new residue does not
have are removed and the residue is renamed, so every kept atom holds its crystal-derived
position. Hydrogens the new residue has but the parent does not (ALA's HB1, for example) are left
for tleap to add from the force-field template when it reads the pdb.
A substitution that needs new heavy atoms (A->V, L->F, ...) is refused: its side chain has to be
built, which this script does not do. See the note at the end of the module docstring.

Usage: mutate_residues.py <in.pdb> <out.pdb> --mutate 126:ALA,290:ALA [--expect 126:TYR,...]
                          [--report report.txt]
  --mutate  [CHAIN:]RESNUM:NEWRES, comma separated. Without a chain the substitution is applied in
            every protein chain (the homodimer case), as prepare_structure.py --states does.
  --expect  [CHAIN:]RESNUM:PARENTRES: fail unless the parent residue is the one named. Without it
            the parent is only reported, so a wrong residue number is visible but not fatal.

Only ATOM records are treated as protein: the covalent residue and the waters prepare_structure.py
writes as HETATM are never touched. Residue numbering is unchanged; atom serial numbers are
renumbered, so compare with the parent pdb on the atom records rather than the serial column.

To build a side chain instead (non-subset substitution), the pieces are already here:
build_missing_schrodinger.py fills in missing side-chain atoms of an existing residue with
prepwizard -fillsidechains and relaxes them with OPLS. It reads a heavy-atom selection, so the
custom covalent residue and the hydrogens would have to be held aside and the result reprotonated.
"""
import argparse, sys
from collections import OrderedDict

# Atom names of each residue, in order, from $AMBERHOME/dat/leap/lib/amino19.lib (ff19SB) --
# the same library tleap loads, so a residue written here is one tleap can complete. Includes the
# protonation variants prepare_structure.py writes (HID/HIE/HIP, ASH/GLH, LYN, CYX).
RESIDUE_ATOMS = {
    'ALA': 'N H CA HA CB HB1 HB2 HB3 C O',
    'ARG': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD HD2 HD3 NE HE CZ NH1 HH11 HH12 NH2 HH21 HH22 C O',
    'ASH': 'N H CA HA CB HB2 HB3 CG OD1 OD2 HD2 C O',
    'ASN': 'N H CA HA CB HB2 HB3 CG OD1 ND2 HD21 HD22 C O',
    'ASP': 'N H CA HA CB HB2 HB3 CG OD1 OD2 C O',
    'CYM': 'N H CA HA CB HB3 HB2 SG C O',
    'CYS': 'N H CA HA CB HB2 HB3 SG HG C O',
    'CYX': 'N H CA HA CB HB2 HB3 SG C O',
    'GLH': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD OE1 OE2 HE2 C O',
    'GLN': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD OE1 NE2 HE21 HE22 C O',
    'GLU': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD OE1 OE2 C O',
    'GLY': 'N H CA HA2 HA3 C O',
    'HID': 'N H CA HA CB HB2 HB3 CG ND1 HD1 CE1 HE1 NE2 CD2 HD2 C O',
    'HIE': 'N H CA HA CB HB2 HB3 CG ND1 CE1 HE1 NE2 HE2 CD2 HD2 C O',
    'HIP': 'N H CA HA CB HB2 HB3 CG ND1 HD1 CE1 HE1 NE2 HE2 CD2 HD2 C O',
    'HYP': 'N CD HD22 HD23 CG HG OD1 HD1 CB HB2 HB3 CA HA C O',
    'ILE': 'N H CA HA CB HB CG2 HG21 HG22 HG23 CG1 HG12 HG13 CD1 HD11 HD12 HD13 C O',
    'LEU': 'N H CA HA CB HB2 HB3 CG HG CD1 HD11 HD12 HD13 CD2 HD21 HD22 HD23 C O',
    'LYN': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD HD2 HD3 CE HE2 HE3 NZ HZ2 HZ3 C O',
    'LYS': 'N H CA HA CB HB2 HB3 CG HG2 HG3 CD HD2 HD3 CE HE2 HE3 NZ HZ1 HZ2 HZ3 C O',
    'MET': 'N H CA HA CB HB2 HB3 CG HG2 HG3 SD CE HE1 HE2 HE3 C O',
    'PHE': 'N H CA HA CB HB2 HB3 CG CD1 HD1 CE1 HE1 CZ HZ CE2 HE2 CD2 HD2 C O',
    'PRO': 'N CD HD2 HD3 CG HG2 HG3 CB HB2 HB3 CA HA C O',
    'SER': 'N H CA HA CB HB2 HB3 OG HG C O',
    'THR': 'N H CA HA CB HB CG2 HG21 HG22 HG23 OG1 HG1 C O',
    'TRP': 'N H CA HA CB HB2 HB3 CG CD1 HD1 NE1 HE1 CE2 CZ2 HZ2 CH2 HH2 CZ3 HZ3 CE3 HE3 CD2 C O',
    'TYR': 'N H CA HA CB HB2 HB3 CG CD1 HD1 CE1 HE1 CZ OH HH CE2 HE2 CD2 HD2 C O',
    'VAL': 'N H CA HA CB HB CG1 HG11 HG12 HG13 CG2 HG21 HG22 HG23 C O',
}
RESIDUE_ATOMS = {k: v.split() for k, v in RESIDUE_ATOMS.items()}

# Formal charge at the protonation state each name stands for, for the net-charge report
FORMAL_CHARGE = {'ASP': -1, 'GLU': -1, 'CYM': -1, 'LYS': 1, 'ARG': 1, 'HIP': 1}

# Terminal atoms prepare_structure.py writes that no library entry has: kept whatever the
# substitution is, since they belong to the backbone and not to the side chain
TERMINAL_ATOMS = {'H1', 'H2', 'H3', 'OXT'}


def is_heavy(name):
    """Hydrogen by Amber atom-name convention: H, or a digit followed by H (1HB and the like)."""
    return not (name.startswith('H') or (len(name) > 1 and name[0].isdigit() and name[1] == 'H'))


def parse_spec(spec, what):
    """'126:ALA' or 'A:126:ALA' -> (chain|None, resnum, resname), as --states does."""
    out = OrderedDict()
    for item in filter(None, (s.strip() for s in spec.split(','))):
        f = item.split(':')
        if len(f) == 2:
            chain, num, res = None, f[0], f[1]
        elif len(f) == 3:
            chain, num, res = f[0], f[1], f[2]
        else:
            sys.exit(f'--{what} takes [CHAIN:]RESNUM:RESNAME, not {item!r}')
        if not num.isdigit():
            sys.exit(f'--{what} {item!r}: {num!r} is not a residue number')
        out[(chain, int(num))] = res.upper()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pdb')
    ap.add_argument('out')
    ap.add_argument('--mutate', required=True, help='[CHAIN:]RESNUM:NEWRES, comma separated')
    ap.add_argument('--expect', default='', help='[CHAIN:]RESNUM:PARENTRES, comma separated')
    ap.add_argument('--report')
    args = ap.parse_args()

    mutations = parse_spec(args.mutate, 'mutate')
    expected = parse_spec(args.expect, 'expect')
    for new in mutations.values():
        if new not in RESIDUE_ATOMS:
            sys.exit(f'--mutate: no ff19SB library entry named {new}; known: '
                     f'{" ".join(sorted(RESIDUE_ATOMS))}')
        if new in ('PRO', 'HYP'):
            sys.exit(f'--mutate: {new} as the new residue needs the ring closed and the backbone '
                     'amide H removed, which is not a substitution this script does correctly')

    report = []
    def log(s):
        report.append(s)
        print(s)

    lines = open(args.pdb).readlines()
    # protein = ATOM records; prepare_structure.py writes the covalent residue and the waters as
    # HETATM, so they are out of reach by construction
    residues = OrderedDict()                       # (chain, resnum) -> [resname, [line index, ...]]
    for i, line in enumerate(lines):
        if line.startswith('ATOM'):
            key = (line[21], int(line[22:26]))
            residues.setdefault(key, [line[17:20].strip(), []])[1].append(i)
    chains = list(OrderedDict.fromkeys(ch for ch, _ in residues))
    log(f'{args.pdb}: {len(residues)} protein residues in chains {" ".join(chains)}')

    drop, rename, charge = set(), {}, 0
    for (want_chain, num), new in mutations.items():
        targets = [(ch, num) for ch in (chains if want_chain is None else [want_chain])
                   if (ch, num) in residues]
        if not targets:
            where = 'any protein chain' if want_chain is None else f'protein chain {want_chain}'
            sys.exit(f'--mutate: residue {num} is not in {where} of {args.pdb} '
                     '(it may be a water or the covalent residue, which are HETATM records)')
        for key in targets:
            ch = key[0]
            parent, idx = residues[key]
            want = expected.get((want_chain, num), expected.get((None, num)))
            if want and parent != want:
                sys.exit(f'--expect {num}:{want}: chain {ch} residue {num} is {parent}')
            if parent not in RESIDUE_ATOMS:
                sys.exit(f'chain {ch} residue {num} is {parent}, which has no ff19SB library '
                         'entry: nothing to substitute from')
            have = [lines[i][12:16].strip() for i in idx]
            new_names, parent_names = set(RESIDUE_ATOMS[new]), set(RESIDUE_ATOMS[parent])
            missing = sorted(n for n in new_names - parent_names if is_heavy(n))
            if missing:
                sys.exit(f'chain {ch} {parent}{num} -> {new} needs the heavy atoms '
                         f'{" ".join(missing)} built, which this script does not do; '
                         'build the side chain (see the module docstring) or pick a substitution '
                         "whose heavy atoms the parent already has")
            keep = new_names | TERMINAL_ATOMS
            removed = [n for n in have if n not in keep]
            kept = [n for n in have if n in keep]
            rebuilt = sorted(n for n in new_names - set(have))
            for i in idx:
                if lines[i][12:16].strip() in keep:
                    rename[i] = new
                else:
                    drop.add(i)
            dq = FORMAL_CHARGE.get(new, 0) - FORMAL_CHARGE.get(parent, 0)
            charge += dq
            log(f'chain {ch} {parent}{num} -> {new}: removed {len(removed)} of {len(have)} atoms '
                f'({" ".join(removed) if removed else "none"}), kept {len(kept)} '
                f'({" ".join(kept)}), tleap adds {" ".join(rebuilt) if rebuilt else "nothing"}'
                f'{f"; formal charge {dq:+d}" if dq else ""}')

    out, serial = [], 1
    for i, line in enumerate(lines):
        if i in drop:
            continue
        if line.startswith(('ATOM', 'HETATM')):
            resname = rename.get(i)
            if resname is not None:
                line = line[:17] + f'{resname:>3}' + line[20:]
            line = line[:6] + f'{serial:5d}' + line[11:]
            serial += 1
        out.append(line)
    with open(args.out, 'w') as f:
        f.writelines(out)
    log(f'wrote {args.out}: {len(lines) - len(out)} atoms removed, {serial - 1} atoms, '
        f'net formal charge change {charge:+d}')
    if args.report:
        with open(args.report, 'w') as f:
            f.write('\n'.join(report) + '\n')


if __name__ == '__main__':
    main()
