"""Extract Cys145 + covalent 4WI and the cap atoms (144 CA/C/O, 146 N/CA) from an mmCIF file.

Biopython keeps the highest-occupancy altloc as the selected atom of a disordered atom.
Writes JSON: {key: [element, x, y, z]} with keys like 'res145:SG', 'lig:C3'.
"""
import json, sys
from Bio.PDB import MMCIFParser

cif, chain_id, out = sys.argv[1], sys.argv[2], sys.argv[3]
s = MMCIFParser(QUIET=True).get_structure('x', cif)
ch = s[0][chain_id]
atoms = {}
def add(key, a):
    atoms[key] = [a.element, *map(float, a.coord)]
for r in ch:
    het, num, _ = r.id
    if het == ' ' and num == 144:
        for n in ('CA', 'C', 'O'): add(f'res144:{n}', r[n])
    elif het == ' ' and num == 145:
        for a in r: add(f'res145:{a.get_id()}', a)
    elif het == ' ' and num == 146:
        for n in ('N', 'CA'): add(f'res146:{n}', r[n])
    elif het == 'H_4WI':
        for a in r: add(f'lig:{a.get_id()}', a)
json.dump(atoms, open(out, 'w'), indent=0)
print(len(atoms), 'atoms ->', out)
