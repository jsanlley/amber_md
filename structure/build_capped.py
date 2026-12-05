"""Build the ACE/NME-capped custom residue (Cys145 + covalent ligand) with hydrogens.

Bond orders of the ligand come from its RCSB SDF (matched to the mmCIF atoms by coordinates);
the backbone and caps are added by hand; RDKit adds the hydrogens. Cap atoms are named to
match the amber_md .mc template (ACE: C81 C82 O83 H84-86, NME: N91 C92 H93-96).
Usage: build_capped.py <site.json> <ligand.sdf> <resname> <out.pdb> [--sdf out.sdf]
  --sdf  also write the molecule as SDF (bond orders, formal charges, 3D, atom names as aliases):
         input for structure/check_protonation_schrodinger.py, so Epik sees the same molecule
         antechamber parametrizes
"""
import json, sys
import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem
from rdkit.Geometry import Point3D

site, sdf, resname, out = sys.argv[1:5]
sdf_out = sys.argv[sys.argv.index('--sdf') + 1] if '--sdf' in sys.argv else None
atoms = json.load(open(site))
lig = Chem.MolFromMolFile(sdf, removeHs=False)
rw = Chem.RWMol(lig)
conf = rw.GetConformer()

# name the ligand atoms from the mmCIF (coordinate match, < 0.01 Å)
lig_keys = [k for k in atoms if k.startswith('lig:')]
names = {}
for i in range(lig.GetNumAtoms()):
    p = np.array(conf.GetAtomPosition(i))
    k = min(lig_keys, key=lambda k: np.linalg.norm(np.array(atoms[k][1:]) - p))
    assert np.linalg.norm(np.array(atoms[k][1:]) - p) < 0.01, k
    names[i] = k.split(':')[1]

def add(key, name):
    el, x, y, z = atoms[key]
    a = Chem.Atom(el.capitalize())
    i = rw.AddAtom(a)
    conf.SetAtomPosition(i, Point3D(x, y, z))
    names[i] = name
    return i

idx = {}
for key, name in [('res144:CA', 'C81'), ('res144:C', 'C82'), ('res144:O', 'O83'),
                  ('res145:N', 'N'), ('res145:CA', 'CA'), ('res145:CB', 'CB'), ('res145:SG', 'SG'),
                  ('res145:C', 'C'), ('res145:O', 'O'), ('res146:N', 'N91'), ('res146:CA', 'C92')]:
    idx[name] = add(key, name)
S, D = Chem.BondType.SINGLE, Chem.BondType.DOUBLE
for a, b, t in [('C81', 'C82', S), ('C82', 'O83', D), ('C82', 'N', S), ('N', 'CA', S),
                ('CA', 'CB', S), ('CB', 'SG', S), ('CA', 'C', S), ('C', 'O', D),
                ('C', 'N91', S), ('N91', 'C92', S)]:
    rw.AddBond(idx[a], idx[b], t)
# covalent bond SG - ligand atom closest to SG
sg = np.array(conf.GetAtomPosition(idx['SG']))
link = min(range(lig.GetNumAtoms()), key=lambda i: np.linalg.norm(np.array(conf.GetAtomPosition(i)) - sg))
print('SG linked to', names[link], round(float(np.linalg.norm(np.array(conf.GetAtomPosition(link)) - sg)), 3), 'Å')
rw.AddBond(idx['SG'], link, S)

mol = rw.GetMol()
Chem.SanitizeMol(mol)
molH = Chem.AddHs(mol, addCoords=True)
print('formal charge', Chem.GetFormalCharge(molH), 'atoms', molH.GetNumAtoms())

# hydrogen names: backbone/caps by convention, ligand H1..Hn
fixed_h = {'N': ['H'], 'CA': ['HA'], 'CB': ['HB2', 'HB3'], 'C81': ['H84', 'H85', 'H86'],
           'N91': ['H93'], 'C92': ['H94', 'H95', 'H96']}
n = 0
for a in molH.GetAtoms():
    if a.GetAtomicNum() != 1: continue
    heavy = names[a.GetNeighbors()[0].GetIdx()]
    if heavy in fixed_h and fixed_h[heavy]:
        names[a.GetIdx()] = fixed_h[heavy].pop(0)
    else:
        n += 1; names[a.GetIdx()] = f'H{n}'
assert len(set(names.values())) == molH.GetNumAtoms()

c = molH.GetConformer()
with open(out, 'w') as f:
    for a in molH.GetAtoms():
        p = c.GetAtomPosition(a.GetIdx()); nm = names[a.GetIdx()]; el = a.GetSymbol()
        nm_f = nm if len(nm) == 4 else ' ' + nm
        f.write(f"HETATM{a.GetIdx()+1:5d} {nm_f:<4s} {resname:>3s}   145    {p.x:8.3f}{p.y:8.3f}{p.z:8.3f}  1.00  0.00          {el:>2s}\n")
    f.write('END\n')
print('wrote', out)
if sdf_out:
    for a in molH.GetAtoms():
        a.SetProp('molFileAlias', names[a.GetIdx()])
    molH.SetProp('_Name', f'{resname}_capped')
    w = Chem.SDWriter(sdf_out)
    w.write(molH)
    w.close()
    print('wrote', sdf_out)
