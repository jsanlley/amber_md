"""Extract a noncovalent ligand from an mmCIF file, with hydrogens, for tleap and antechamber.

Every copy of the ligand (e.g. one per protomer) is taken from the mmCIF, highest-occupancy
altloc (prepare_structure.read_atoms / pick_altloc). Bond orders and protonation come from a
template SDF: the RCSB instance SDF (heavy atoms; RDKit then adds the hydrogens of the neutral
molecule) or an SDF with hydrogens, e.g. the state check_protonation_schrodinger.py picked at the
pH (its hydrogen counts and formal charges are kept). The template is matched to each copy by
connectivity (bonds from distances), choosing among symmetric matches the one closest in
coordinates. Heavy atoms keep their mmCIF names; hydrogens are named H1..Hn, the same in every copy.
RDKit places the hydrogens on the crystal heavy atoms; prepare_structure.py --ligand keeps them
fixed and relaxes the protein hydrogens around them.

Usage: extract_ligand.py <assembly.cif> <COMP> <template.sdf> <NAME> <out_dir>
  COMP  ligand component id in the mmCIF (e.g. 7YY, ensitrelvir)
  NAME  residue name for Amber (LIGAND_NAME, e.g. LIG)
Writes to out_dir:
  <NAME>_copies.pdb  every copy, with hydrogens (input for prepare_structure.py --ligand NAME:<file>)
  <NAME>.pdb         one copy, no CONECT records (LIGAND_PDB of make_parm_ncov.sh)
  <NAME>.sdf         the same copy with bond orders and charges, atom names as aliases (input for
                     check_protonation_schrodinger.py, so Epik sees the molecule antechamber parametrizes)
and prints the net charge (LIGAND_CHARGE). Needs RDKit, numpy and Biopython (the 'structure' env).
"""
import os, sys
import numpy as np
from rdkit import Chem
from rdkit.Geometry import Point3D

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prepare_structure import read_atoms, pick_altloc   # noqa: E402

cif, comp, template_sdf, name, out_dir = sys.argv[1:6]
template = Chem.MolFromMolFile(template_sdf, removeHs=False)
has_h = any(a.GetAtomicNum() == 1 for a in template.GetAtoms())
heavy_t = Chem.RemoveHs(template)          # hydrogen counts kept on the heavy atoms
print(f'template {template_sdf}: {heavy_t.GetNumAtoms()} heavy atoms, protonation from '
      + ('its hydrogens' if has_h else 'RDKit (neutral molecule; RCSB SDF without hydrogens)'))

# every copy of COMP, heavy atoms
_, residues = read_atoms(cif)
copies = []
for (chain, auth_seq, ins, c), atoms in residues.items():
    if c == comp:
        atoms, alt = pick_altloc(atoms)
        if alt:
            print(f'altloc {chain} {comp} {auth_seq}: kept {alt[0]} of {",".join(alt[1])}')
        copies.append((chain, auth_seq, [a for a in atoms if a['element'] != 'H']))
if not copies:
    sys.exit(f'no {comp} in {cif}')


def skeleton(elements, bonds):
    """Graph only: elements and single bonds, no charges or aromaticity (for matching)."""
    rw = Chem.RWMol()
    for el in elements:
        a = Chem.Atom(el)
        a.SetNoImplicit(True)
        rw.AddAtom(a)
    for i, j in bonds:
        rw.AddBond(i, j, Chem.BondType.SINGLE)
    m = rw.GetMol()
    m.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(m)
    return m


def kabsch_rmsd(p, q):
    p, q = p - p.mean(0), q - q.mean(0)
    u, s, vt = np.linalg.svd(p.T @ q)
    d = np.sign(np.linalg.det(u @ vt))
    r = u @ np.diag([1, 1, d]) @ vt
    return float(np.sqrt(((p @ r - q) ** 2).sum(1).mean()))


pt = Chem.GetPeriodicTable()
t_xyz = heavy_t.GetConformer().GetPositions()
t_skel = skeleton([a.GetSymbol() for a in heavy_t.GetAtoms()],
                  [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in heavy_t.GetBonds()])
built = []
for chain, auth_seq, atoms in copies:
    els = [a['element'] for a in atoms]
    xyz = np.array([a['xyz'] for a in atoms])
    bonds = [(i, j) for i in range(len(atoms)) for j in range(i + 1, len(atoms))
             if np.linalg.norm(xyz[i] - xyz[j]) < pt.GetRcovalent(els[i]) + pt.GetRcovalent(els[j]) + 0.45]
    target = skeleton(els, bonds)
    if target.GetNumAtoms() != t_skel.GetNumAtoms():
        sys.exit(f'{comp} {chain} {auth_seq}: {target.GetNumAtoms()} heavy atoms, template {t_skel.GetNumAtoms()}')
    matches = target.GetSubstructMatches(t_skel, uniquify=False, maxMatches=10000)
    if not matches:
        sys.exit(f'{comp} {chain} {auth_seq}: template does not match the connectivity from the coordinates')
    match = min(matches, key=lambda m: kabsch_rmsd(t_xyz, xyz[list(m)]))   # template atom i -> copy atom match[i]
    rmsd = kabsch_rmsd(t_xyz, xyz[list(match)])
    mol = Chem.RWMol(heavy_t)
    conf = mol.GetConformer()
    names = {}
    for i, k in enumerate(match):
        conf.SetAtomPosition(i, Point3D(*xyz[k]))
        names[i] = atoms[k]['name']
    molH = Chem.AddHs(mol.GetMol(), addCoords=True)
    n = 0
    for a in molH.GetAtoms():
        if a.GetAtomicNum() == 1:
            n += 1
            names[a.GetIdx()] = f'H{n}'
    if len(set(names.values())) != molH.GetNumAtoms() or max(len(v) for v in names.values()) > 4:
        sys.exit(f'{comp} {chain} {auth_seq}: atom names not unique or longer than 4 characters')
    print(f'{comp} chain {chain} {auth_seq}: {len(atoms)} heavy atoms matched (template RMSD {rmsd:.2f} Å, '
          f'{len(matches)} symmetric matches), {n} H, formal charge {Chem.GetFormalCharge(molH)}')
    built.append((chain, auth_seq, molH, names))


def pdb_lines(molH, names, resname, chain, resnum, serial=1):
    c = molH.GetConformer()
    out = []
    for a in molH.GetAtoms():
        p, nm, el = c.GetAtomPosition(a.GetIdx()), names[a.GetIdx()], a.GetSymbol()
        nm_f = nm if len(nm) == 4 or len(el) == 2 else ' ' + nm
        out.append(f"HETATM{serial:5d} {nm_f:<4s} {resname:>3s} {chain:1s}{int(resnum):4d}    "
                   f"{p.x:8.3f}{p.y:8.3f}{p.z:8.3f}  1.00  0.00          {el.upper():>2s}\n")
        serial += 1
    return out


os.makedirs(out_dir, exist_ok=True)
lines = []
for k, (chain, auth_seq, molH, names) in enumerate(built):
    # copies get chain letters A, B, ... in order (assembly chain ids such as A-2 do not fit the pdb column;
    # prepare_structure.py --ligand assigns each copy to its protein chain by distance)
    lines.append(f'REMARK copy {chr(ord("A") + k)} = mmCIF {comp} chain {chain} {auth_seq}\n')
    lines += pdb_lines(molH, names, name, chr(ord('A') + k), auth_seq, len(lines) + 1) + ['TER\n']
with open(os.path.join(out_dir, f'{name}_copies.pdb'), 'w') as f:
    f.writelines(lines + ['END\n'])
chain, auth_seq, molH, names = built[0]
with open(os.path.join(out_dir, f'{name}.pdb'), 'w') as f:
    f.writelines(pdb_lines(molH, names, name, ' ', 1) + ['END\n'])
for a in molH.GetAtoms():
    a.SetProp('molFileAlias', names[a.GetIdx()])
molH.SetProp('_Name', name)
w = Chem.SDWriter(os.path.join(out_dir, f'{name}.sdf'))
w.write(molH)
w.close()
print(f'wrote {name}_copies.pdb ({len(built)} copies), {name}.pdb and {name}.sdf (copy {chain} {auth_seq}) to {out_dir}')
print(f'net charge {Chem.GetFormalCharge(molH)} (LIGAND_CHARGE; check the protonation at the pH with '
      f'check_protonation_schrodinger.py {name}.sdf)')
