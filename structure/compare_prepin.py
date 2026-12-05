"""Compare atom types and charges of two prepin files for the same custom residue.

Atoms are matched by graph (heavy atoms by element + connectivity from each residue's capped pdb,
hydrogens by their heavy-atom parent; equivalent H are compared as parent sums).
Usage: compare_prepin.py <old.pdb> <old.prepin> <new.pdb> <new.prepin> [--map-out map.csv]
  --map-out  write the heavy-atom name map new -> old (new_name,old_name) for
             prepare_structure.py --covalent (new.pdb built by build_capped.py keeps the mmCIF
             atom names, so the map takes mmCIF names to the old prepin's names)
"""
import sys
from collections import defaultdict
from rdkit import Chem

def read_prepin(fn):
    out, on = {}, False
    for line in open(fn):
        f = line.split()
        if len(f) >= 11 and f[0].isdigit() and f[1] != 'DUMM':
            out[f[1]] = (f[2], float(f[-1]))
    return out

def graph(pdb):
    m = Chem.MolFromPDBFile(pdb, removeHs=False, sanitize=False, proximityBonding=True)
    rw = Chem.RWMol(m)
    for b in rw.GetBonds(): b.SetBondType(Chem.BondType.SINGLE); b.SetIsAromatic(False)
    for a in rw.GetAtoms(): a.SetIsAromatic(False); a.SetNoImplicit(True)
    m = rw.GetMol(); m.UpdatePropertyCache(strict=False)
    names = [a.GetPDBResidueInfo().GetName().strip() for a in m.GetAtoms()]
    return m, names

def heavy(m):
    return Chem.RWMol(Chem.RemoveHs(m, sanitize=False, implicitOnly=False)) if False else m

old_pdb, old_prep, new_pdb, new_prep = sys.argv[1:5]
map_out = sys.argv[sys.argv.index('--map-out') + 1] if '--map-out' in sys.argv else None
mo, no = graph(old_pdb); mn, nn = graph(new_pdb)
po, pn = read_prepin(old_prep), read_prepin(new_prep)
# heavy-atom subgraphs
def hsub(m):
    keep = [a.GetIdx() for a in m.GetAtoms() if a.GetAtomicNum() > 1]
    rw = Chem.RWMol(m)
    for i in sorted({a.GetIdx() for a in m.GetAtoms()} - set(keep), reverse=True): rw.RemoveAtom(i)
    return rw.GetMol(), keep
ho, ko = hsub(mo); hn, kn = hsub(mn)
match = hn.GetSubstructMatch(ho)  # ho atom i -> hn atom match[i]
assert match, 'no graph match'
rows = []
for i, j in enumerate(match):
    a_old, a_new = no[ko[i]], nn[kn[j]]
    if a_old not in po or a_new not in pn: continue  # caps
    h_old = [no[x.GetIdx()] for x in mo.GetAtomWithIdx(ko[i]).GetNeighbors() if x.GetAtomicNum() == 1]
    h_new = [nn[x.GetIdx()] for x in mn.GetAtomWithIdx(kn[j]).GetNeighbors() if x.GetAtomicNum() == 1]
    t_o, q_o = po[a_old]; t_n, q_n = pn[a_new]
    hq_o = sum(po[h][1] for h in h_old if h in po); hq_n = sum(pn[h][1] for h in h_new if h in pn)
    ht_o = ','.join(sorted({po[h][0] for h in h_old if h in po})); ht_n = ','.join(sorted({pn[h][0] for h in h_new if h in pn}))
    rows.append((a_old, a_new, t_o, t_n, q_o, q_n, len(h_old), ht_o, ht_n, q_o + hq_o, q_n + hq_n))
print(f"{'old':5s} {'new':5s} {'type_o':6s} {'type_n':6s} {'q_old':>8s} {'q_new':>8s} {'nH':>2s} {'Htype_o':7s} {'Htype_n':7s} {'grp_old':>8s} {'grp_new':>8s} {'dgrp':>7s}")
for r in rows:
    flag = '  <-- type' if r[2] != r[3] or r[7] != r[8] else ''
    flag += '  <-- |dq|>0.1' if abs(r[10] - r[9]) > 0.1 else ''
    print(f"{r[0]:5s} {r[1]:5s} {r[2]:6s} {r[3]:6s} {r[4]:8.4f} {r[5]:8.4f} {r[6]:2d} {r[7]:7s} {r[8]:7s} {r[9]:8.4f} {r[10]:8.4f} {r[10]-r[9]:7.3f}{flag}")
import numpy as np
d = np.array([r[10] - r[9] for r in rows])
print(f"\nmatched heavy atoms: {len(rows)}; group-charge diff RMS {np.sqrt((d**2).mean()):.3f}, max |d| {abs(d).max():.3f}")
if map_out:
    with open(map_out, 'w') as f:
        f.write('cif_name,prepin_name\n')
        for r in rows:
            f.write(f'{r[1]},{r[0]}\n')
    print(f'name map ({len(rows)} heavy atoms) -> {map_out}')
print('totals old/new', round(sum(v[1] for v in po.values()), 4), round(sum(v[1] for v in pn.values()), 4), 'atoms', len(po), len(pn))
