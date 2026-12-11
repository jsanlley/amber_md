#!/usr/bin/env python
"""Prepare an mmCIF structure for tleap (amber_md step 1, "Prepare the PDB file").

mmCIF in, PDB out (tleap reads PDB only). Steps:
  0. stop if the sequence has modified residues (e.g. CSO): they are decided case by case, not here
  1. read the atom records of the (assembly) mmCIF; keep, per residue, the alternate location
     with the highest occupancy
  2. keep protein chains, crystal waters, the covalent ligand and the noncovalent ligand (--ligand); drop everything else
     (cosolvents such as DMS, ions, buffer molecules); renumber the protein by sequence position
     (label_seq_id), so author numbering gaps do not look like missing residues
  3. missing residues (from the deposited sequence, termini included) and missing heavy atoms:
     built by PDBFixer, or read from --model (e.g. built with Schrödinger:
     structure/build_missing_schrodinger.py on the --write-selection output; PDBFixer then only
     checks it). PDBFixer builds without clash checks (e.g. a C-terminal residue into the
     protein): use the Schrödinger route when the tleap check shows contacts. Drop duplicate waters (symmetry copies in assembly files) and waters
     closer than 2.2 Å to protein or ligand heavy atoms
  4. PROPKA (propka3) at --ph: protonation states of ASP, GLU, HIS, LYS; hydrogens added with
     OpenMM Modeller (neutral HIS tautomers chosen by Modeller from hydrogen bonding)
  5. hydrogens (and heavy atoms built by PDBFixer) relaxed with OpenMM (amber14 + TIP3P, other
     heavy atoms fixed, the covalent residue as fixed repulsive spheres), so tleap 'check'
     finds no close contacts
  6. covalent residue (--covalent): the bonded residue (e.g. Cys145) and its ligand are written
     as one custom residue, renamed with the template name map (deposited ligand hydrogens are
     dropped). With the prepin given, its hydrogens are placed from the crystal heavy atoms by
     local geometry (prepin topology and names); tleap would place them from the prepin's
     internal coordinates, which come from another conformation. An imine-like N-H (N with one
     heavy neighbour and one H, e.g. a thioimidate) has two in-plane positions: by default the
     one farther from its neighbours is kept, chain by chain (so protomers can differ);
     --imine-h REF:cis|trans places it on the same side of a named atom in every chain. The
     report says which side was used, relative to each heavy neighbour of the C
  6b. noncovalent ligand (--ligand NAME:copies.pdb, written by structure/extract_ligand.py with its
     hydrogens): each copy is assigned to the closest protein chain and kept as it is (fixed); its heavy
     atoms are context for PROPKA, the HIS tautomers and the water removal, and all its atoms are fixed
     repulsive spheres in the hydrogen relaxation
  7. write the PDB: Amber residue and atom names for the protonation states (HID/HIE/HIP, ASH, GLH, LYN),
     protein chains first (TER between them), then the noncovalent ligand copies (residue NAME, TER after
     each), then waters. The C-terminal OXT PDBFixer adds
     (deposited models rarely have it) is placed from the crystal C=O and kept fixed; the report
     lists it with its closest heavy atom

Usage:
  prepare_structure.py <assembly.cif> <out.pdb> [--asu <asu.cif>] [--ph 7.4]
      [--covalent RESNUM:LIGCOMP:NEWNAME:name_map.csv[:prepin]] [--ligand NAME:copies.pdb]
      [--states 41:HID,80:HID,...]
      [--imine-h SG:trans] [--no-waters] [--report report.txt]
      [--write-selection sel.pdb | --model model.pdb]

  --asu       the asymmetric-unit mmCIF: the source of the covalent link (_struct_conn),
              which assembly files do not carry; also used for the sequence if missing
  --covalent  RESNUM:LIGCOMP:NEWNAME:name_map.csv[:custom.prepin], e.g.
              145:4WI:NRM:name_map_4WI_to_nrm_145.csv:nrm_145.prepin (residue number in sequence
              numbering; the csv maps mmCIF atom names to the prepin names: cif_name,<prepin>_name)
  --ligand    NAME:copies.pdb, the noncovalent ligand with hydrogens from structure/extract_ligand.py
              (<NAME>_copies.pdb: every copy, e.g. one per protomer); NAME is LIGAND_NAME of the config
  --states    protonation states set by hand, by sequence number, in every protein chain
              (HID HIE HIP ASH ASP GLH GLU LYN LYS); they replace the PROPKA/Modeller choice
              (e.g. to match a published system)
  --imine-h   REF:cis|trans: the imine-like N-H of the covalent residue on this side of REF
              (prepin name of a heavy atom bonded to the C of C=N), e.g. SG:trans = H anti to the
              Cys S across C=N (the published nrm_145 start). Default: the less crowded side

  --write-selection  write the selected heavy atoms (steps 1-2) and stop: input for an external
              builder; --model  read the built heavy atoms back from that builder

Requires Biopython (MMCIF2Dict), PDBFixer/OpenMM and propka3 (on PATH); on the workstation the
base ~/miniconda3 Python has all three Python packages and propka3 is in /usr/bin.
"""
import argparse
import csv
import io
import os
import re
import subprocess
import sys
import tempfile
from collections import OrderedDict, defaultdict

from Bio.PDB.MMCIF2Dict import MMCIF2Dict

AMINO = {'ALA', 'ARG', 'ASN', 'ASP', 'CYS', 'GLN', 'GLU', 'GLY', 'HIS', 'ILE', 'LEU', 'LYS',
         'MET', 'PHE', 'PRO', 'SER', 'THR', 'TRP', 'TYR', 'VAL'}
WATER = {'HOH', 'WAT', 'DOD'}


# ---------------------------------------------------------------------------------------------
# 1-2. read, altlocs, selection
# ---------------------------------------------------------------------------------------------
def read_atoms(cif):
    """Atom records of model 1 as dicts, grouped by residue (in file order)."""
    d = MMCIF2Dict(cif)
    n = len(d['_atom_site.id'])
    model = d.get('_atom_site.pdbx_PDB_model_num', ['1'] * n)
    first_model = model[0]
    residues = OrderedDict()
    for i in range(n):
        if model[i] != first_model:
            continue
        key = (d['_atom_site.auth_asym_id'][i], d['_atom_site.auth_seq_id'][i],
               d['_atom_site.pdbx_PDB_ins_code'][i], d['_atom_site.label_comp_id'][i])
        residues.setdefault(key, []).append({
            'name': d['_atom_site.label_atom_id'][i],
            'element': d['_atom_site.type_symbol'][i].capitalize(),
            'alt': d['_atom_site.label_alt_id'][i],
            'occ': float(d['_atom_site.occupancy'][i]),
            'xyz': tuple(float(d[f'_atom_site.Cartn_{c}'][i]) for c in 'xyz'),
            'label_seq': d['_atom_site.label_seq_id'][i],
        })
    return d, residues


def pick_altloc(atoms):
    """Keep one alternate location per residue: the one with the highest mean occupancy."""
    alts = defaultdict(list)
    for a in atoms:
        if a['alt'] not in ('.', '?'):
            alts[a['alt']].append(a['occ'])
    if not alts:
        return atoms, None
    best = max(sorted(alts), key=lambda k: sum(alts[k]) / len(alts[k]))
    return [a for a in atoms if a['alt'] in ('.', '?', best)], (best, sorted(alts))


def entity_sequence(d):
    """Sequence (3-letter) of the first polypeptide entity, by position."""
    ids = d.get('_entity_poly_seq.entity_id', [])
    nums = d.get('_entity_poly_seq.num', [])
    mons = d.get('_entity_poly_seq.mon_id', [])
    first = ids[0] if ids else None
    return {int(n): m for e, n, m in zip(ids, nums, mons) if e == first}


def check_modified_residues(sequence, d):
    """
    Stop before any selection or building if the protein sequence has modified residues (e.g. CSO,
    S-hydroxycysteine; MSE, selenomethionine; MLZ, methyllysine). This script keeps only the 20 standard
    amino acids, so a modified residue would be dropped and rebuilt from a template that does not exist.
    How to treat one is decided case by case (another structure, the parent residue, or parameters for
    the modification), so the script names them, with their parent residue (_pdbx_struct_mod_residue,
    from the ASU file), and exits.
    """
    modified = {p: m for p, m in sequence.items() if m not in AMINO}
    if not modified:
        return
    parent = dict(zip(d.get('_pdbx_struct_mod_residue.label_comp_id', []),
                      d.get('_pdbx_struct_mod_residue.parent_comp_id', [])))
    found = ', '.join(f'{m} {p} (parent {parent.get(m, "?")})' for p, m in sorted(modified.items()))
    sys.exit(f'modified residues in the sequence: {found}.\n'
             'Not handled by this script: choose another structure, or decide how to treat them '
             '(e.g. revert to the parent residue) before preparing this one.')


def covalent_links(d):
    """Covalent links (_struct_conn conn_type covale) as tuples of auth ids."""
    out = []
    for i, t in enumerate(d.get('_struct_conn.conn_type_id', [])):
        if t != 'covale':
            continue
        f = lambda k: d[f'_struct_conn.{k}'][i]
        out.append(((f('ptnr1_auth_comp_id'), f('ptnr1_auth_seq_id'), f('ptnr1_label_atom_id')),
                    (f('ptnr2_auth_comp_id'), f('ptnr2_auth_seq_id'), f('ptnr2_label_atom_id'))))
    return out


def read_prepin(fn):
    """Atoms (name -> type), main-chain atoms and bonds of a prepin residue (tree + LOOP)."""
    lines = open(fn).read().splitlines()
    atoms, index, bonds, main, charge, i = {}, {}, set(), set(), {}, 0
    while not lines[i].strip().startswith('CORRECT') and 'BEG' not in lines[i]:
        i += 1
    i += 2
    while lines[i].strip():
        f = lines[i].split()
        num, name, typ, tree, parent = int(f[0]), f[1], f[2], f[3], int(f[4])
        index[num] = name
        if name != 'DUMM':
            atoms[name] = typ
            charge[name] = float(f[-1])
            if tree == 'M':
                main.add(name)
            if index.get(parent, 'DUMM') != 'DUMM':
                bonds.add(frozenset((name, index[parent])))
        i += 1
    for j in range(i, len(lines)):
        if lines[j].strip() == 'LOOP':
            k = j + 1
            while lines[k].strip():
                a, b = lines[k].split()
                bonds.add(frozenset((a, b)))
                k += 1
    return {'atoms': atoms, 'bonds': bonds, 'main': main, 'charge': charge}


SP2_TYPES = {'C', 'CA', 'CM', 'CB', 'CC', 'CK', 'CQ', 'CR', 'CV', 'CW', 'C*', 'CN', 'CD', 'C2',
             'N', 'NA', 'N2', 'N*', 'NB', 'NC', 'c', 'ca', 'c2', 'n', 'na', 'nh', 'n2'}
XH_BOND = {'C': 1.09, 'N': 1.01, 'O': 0.96, 'S': 1.34}


def _unit(v):
    import numpy as np
    return v / np.linalg.norm(v)


def _nerf(a, b, c, bond, angle, torsion):
    """Position of d bonded to c with |cd| = bond, angle bcd, torsion abcd (degrees)."""
    import numpy as np
    bc = _unit(c - b)
    n = _unit(np.cross(b - a, bc))
    m = np.cross(n, bc)
    ang, tor = np.radians(angle), np.radians(torsion)
    d2 = np.array([-bond * np.cos(ang), bond * np.sin(ang) * np.cos(tor), bond * np.sin(ang) * np.sin(tor)])
    return c + d2[0] * bc + d2[1] * m + d2[2] * n


def custom_residue_hydrogens(prepin, xyz, prev_c=None, env=None, log=print, tag='', imine_h=None):
    """Hydrogen positions for a prepin residue from its heavy-atom coordinates (xyz: name -> Å),
    by local geometry (sp3/sp2 from the prepin atom type); prev_c is the C of the previous
    residue (for the main-chain N-H). An imine-like N-H (one heavy neighbour, one H) has two
    in-plane positions: the less crowded one is kept (lower soft repulsion, sum of (2.5/d)^12
    over env, the heavy atoms around, Å, and this residue's other hydrogens), or, with
    imine_h=(REF, 'cis'|'trans'), the one on that side of REF across the C=N.
    Returns {H name: position}."""
    import numpy as np
    nb = defaultdict(set)
    for b in prepin['bonds']:
        a, c = tuple(b)
        nb[a].add(c)
        nb[c].add(a)
    is_h = lambda n: prepin['atoms'][n].upper().startswith('H')
    out = {}
    # the imine-like N-H last, so its choice also sees this residue's other hydrogens
    def imine_last(item):
        atom = item[0]
        return (sum(1 for x in nb[atom] if not is_h(x)) == 1 and item[1] in SP2_TYPES
                and sum(1 for x in nb[atom] if is_h(x)) == 1)
    for atom, typ in sorted(prepin['atoms'].items(), key=imine_last):
        if is_h(atom):
            continue
        hs = sorted(x for x in nb[atom] if is_h(x))
        if not hs:
            continue
        heavy = [xyz[x] for x in sorted(nb[atom]) if not is_h(x)]
        if atom in prepin['main'] and atom == 'N' and prev_c is not None:
            heavy.append(prev_c)
        a = xyz[atom]
        r = XH_BOND.get(typ[0].upper(), 1.0)
        us = [_unit(h - a) for h in heavy]
        sp2 = typ in SP2_TYPES
        qs = {prepin['charge'][h] for h in hs}
        if len(qs) > 1:
            log(f'{tag} {atom}: its H ({" ".join(hs)}) have different charges; names assigned by order')
        if len(hs) == 1 and len(heavy) >= 2:
            out[hs[0]] = a + r * _unit(-sum(us))
        elif len(hs) == 2 and len(heavy) == 2 and not sp2:
            bis = _unit(-(us[0] + us[1]))
            perp = _unit(np.cross(us[0], us[1]))
            half = np.radians(109.5 / 2)
            out[hs[0]] = a + r * (np.cos(half) * bis + np.sin(half) * perp)
            out[hs[1]] = a + r * (np.cos(half) * bis - np.sin(half) * perp)
        elif len(heavy) == 1:
            x_name = [x for x in nb[atom] if not is_h(x)][0]
            ref = [y for y in sorted(nb[x_name]) if y != atom and not is_h(y)]
            x, y = xyz[x_name], xyz[ref[0]]
            if sp2:   # in-plane positions, 120° from X
                cands = [_nerf(y, x, a, r, 120.0, t) for t in (0.0, 180.0)]
                if len(hs) == 2:
                    out[hs[0]], out[hs[1]] = cands
                else:
                    near = np.array(list(out.values()) + ([] if env is None else list(env)))
                    dist = [np.linalg.norm(near - c, axis=1) for c in cands]
                    dmin = [float(np.min(d_)) for d_ in dist]
                    crowd = [float(np.sum((2.5 / d_[d_ < 4.0]) ** 12)) for d_ in dist]
                    # cands[0] is cis to ref[0], cands[1] trans; with imine_h the side is given
                    if imine_h:
                        want, side = imine_h
                        if want not in ref:
                            raise ValueError(f'{tag} --imine-h {want}: not bonded to {x_name} '
                                             f'(neighbours: {" ".join(ref)})')
                        best = int((side == 'cis') != (want == ref[0]))
                        how = f'--imine-h {want}:{side}'
                    else:
                        best = int(np.argmin(crowd))
                        how = f'less crowded side, repulsion {crowd[best]:.1f} vs {crowd[1 - best]:.1f}'
                    out[hs[0]] = cands[best]
                    sides = ', '.join(f'{"cis" if (best == 0) == (y_ == ref[0]) else "trans"} to {y_}'
                                      for y_ in ref)
                    log(f'{tag} {hs[0]} on {atom}: {sides} across {x_name}={atom} ({how}; closest atom '
                        f'{dmin[best]:.2f} Å, other position {dmin[1 - best]:.2f} Å)')
            else:     # sp3 rotor: staggered, first H anti to the reference atom
                for h, t in zip(hs, (180.0, 60.0, -60.0)):
                    out[h] = _nerf(y, x, a, r, 109.5, t)
        else:
            raise ValueError(f'{tag} {atom}: no rule for {len(hs)} H with {len(heavy)} heavy neighbours ({typ})')
    return out


def relax_hydrogens(modeller, cov_res, cov, log, built=frozenset(), cov_h=None, fixed=()):
    """Minimize the hydrogens and the heavy atoms PDBFixer built (built: (chain, resid, name));
    every other atom is massless = fixed. The covalent residue is not in the force field: its
    atoms (cov_res heavy atoms + cov_h hydrogens) are added as fixed, uncharged Lennard-Jones
    spheres the free atoms cannot enter; so are the atoms in fixed (xyz, element: the noncovalent ligand).
    Returns positions in Å."""
    import numpy as np
    from openmm import LocalEnergyMinimizer, NonbondedForce, VerletIntegrator, unit
    from openmm.app import ForceField, Modeller, NoCutoff
    from openmm import Context, Platform

    m = Modeller(modeller.topology, modeller.positions)
    lig_res = [r for r in m.topology.residues() if r.chain.id.startswith('L')]
    m.delete(lig_res)
    ff = ForceField('amber14-all.xml', 'amber14/tip3p.xml')
    system = ff.createSystem(m.topology, nonbondedMethod=NoCutoff, constraints=None, rigidWater=False)
    atoms = list(m.topology.atoms())
    for a in atoms:
        if a.element.symbol != 'H' and (a.residue.chain.id, a.residue.id, a.name) not in built:
            system.setParticleMass(a.index, 0.0)
    nbf = [f for f in system.getForces() if isinstance(f, NonbondedForce)][0]
    # polar and water hydrogens have no Lennard-Jones term in amber14/TIP3P: with the heavy atoms
    # fixed they would collapse onto their acceptors, so they get a small radius here (relaxation only)
    for a in atoms:
        q, sig, eps = nbf.getParticleParameters(a.index)
        if a.element.symbol == 'H' and eps.value_in_unit(unit.kilojoule_per_mole) == 0:
            nbf.setParticleParameters(a.index, q, 0.10, 0.2)
    pos = [p.value_in_unit(unit.angstrom) for p in m.positions]
    lig_idx = []
    for nc, latoms in cov_res.items():
        own = [a.index for a in atoms if a.residue.chain.id == nc and int(a.residue.id) == cov['resnum']]
        new = []
        spheres = [(a['xyz'], 0.30) for a in latoms]                      # nm: carbon-like
        spheres += [(h, 0.25) for h in (cov_h or {}).get(nc, {}).values()]  # its hydrogens
        for xyz_, sig in spheres:
            i = system.addParticle(0.0)
            nbf.addParticle(0.0, sig, 0.4)
            pos.append(tuple(xyz_))
            new.append(i)
        for k, i in enumerate(new):
            for j in new[:k] + own:
                nbf.addException(i, j, 0.0, 1.0, 0.0)
        lig_idx += new
    new = []
    for xyz_, el in fixed:   # noncovalent ligand copies, hydrogens included
        i = system.addParticle(0.0)
        nbf.addParticle(0.0, 0.25 if el == 'H' else 0.30, 0.4)
        pos.append(tuple(xyz_))
        new.append(i)
    for k, i in enumerate(new):
        for j in new[:k]:
            nbf.addException(i, j, 0.0, 1.0, 0.0)
    integ = VerletIntegrator(0.001)
    ctx = Context(system, integ, Platform.getPlatformByName('Reference' if system.getNumParticles() < 2000 else 'CPU'))
    ctx.setPositions(np.array(pos) * unit.angstrom)
    e0 = ctx.getState(getEnergy=True).getPotentialEnergy()
    LocalEnergyMinimizer.minimize(ctx, 1.0, 0)
    st = ctx.getState(getEnergy=True, getPositions=True)
    new_pos = st.getPositions(asNumpy=True).value_in_unit(unit.angstrom)
    moved = np.linalg.norm(new_pos[:len(atoms)] - np.array(pos[:len(atoms)]), axis=1)
    log(f'relaxed hydrogens + {len(built)} built heavy atoms (other heavy atoms fixed): energy {e0.value_in_unit(unit.kilojoule_per_mole):.0f} -> '
        f'{st.getPotentialEnergy().value_in_unit(unit.kilojoule_per_mole):.0f} kJ/mol, '
        f'largest move {moved.max():.2f} Å')
    # back onto the modeller's atom order (ligand atoms were deleted from m, not from modeller)
    by_key = {(a.residue.chain.id, a.residue.id, a.residue.name, a.name): new_pos[a.index] for a in atoms}
    out = []
    for a in modeller.topology.atoms():
        k = (a.residue.chain.id, a.residue.id, a.residue.name, a.name)
        out.append(by_key[k] if k in by_key else np.array(modeller.positions[a.index].value_in_unit(unit.angstrom)))
    return out


def openmm_vec(xyz):
    from openmm import Vec3
    return Vec3(*xyz)


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


# ---------------------------------------------------------------------------------------------
# PDB writing
# ---------------------------------------------------------------------------------------------
def pdb_atom_name(name, element):
    if len(name) >= 4 or len(element) == 2:
        return f'{name:<4s}'
    return f' {name:<3s}'


def pdb_line(serial, name, resname, chain, resnum, xyz, element, het=False):
    rec = 'HETATM' if het else 'ATOM  '
    return (f'{rec}{serial % 100000:5d} {pdb_atom_name(name, element)} {resname:>3s} {chain:1s}'
            f'{resnum % 10000:4d}    {xyz[0]:8.3f}{xyz[1]:8.3f}{xyz[2]:8.3f}  1.00  0.00'
            f'          {element:>2s}\n')


# ---------------------------------------------------------------------------------------------
# 4. protonation
# ---------------------------------------------------------------------------------------------
def run_propka(pdb_text, ph, workdir):
    """pKa values from propka3: {(chain, resnum, resname): pKa}."""
    pdb = os.path.join(workdir, 'propka_in.pdb')
    with open(pdb, 'w') as f:
        f.write(pdb_text)
    subprocess.run(['propka3', '-o', str(ph), os.path.basename(pdb)], cwd=workdir, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pkas, summary = {}, False
    for line in open(os.path.join(workdir, 'propka_in.pka')):
        if line.startswith('SUMMARY OF THIS PREDICTION'):
            summary = True
            continue
        if summary:
            if line.startswith('-----'):
                break
            m = re.match(r'\s+([A-Z+-]{2,3})\s+(\d+)\s+(\S)\s+(-?[\d.]+)', line)
            if m:
                pkas[(m.group(3), int(m.group(2)), m.group(1))] = float(m.group(4))
    return pkas


def variants_from_pka(topology, pkas, ph, skip):
    """Modeller variants list: protonated/deprotonated forms where PROPKA disagrees with the
    usual state; neutral HIS left to Modeller (tautomer from hydrogen bonding)."""
    variants, notes = [], []
    for res in topology.residues():
        key = (res.chain.id, int(res.id), res.name)
        pka = pkas.get(key)
        v = None
        if pka is not None and (res.chain.id, int(res.id)) not in skip:
            if res.name == 'ASP' and pka > ph:
                v = 'ASH'
            elif res.name == 'GLU' and pka > ph:
                v = 'GLH'
            elif res.name == 'HIS' and pka > ph:
                v = 'HIP'
            elif res.name == 'LYS' and pka < ph:
                v = 'LYN'
            elif res.name in ('CYS', 'TYR') and pka < ph:
                notes.append(f'{res.name}{res.id} chain {res.chain.id}: pKa {pka:.2f} < pH '
                             f'{ph} (kept protonated; check)')
        variants.append(v)
    return variants, notes


def amber_resname(res, atom_names):
    if res.name == 'HIS':
        d, e = 'HD1' in atom_names, 'HE2' in atom_names
        return 'HIP' if d and e else 'HID' if d else 'HIE'
    if res.name == 'ASP' and 'HD2' in atom_names:
        return 'ASH'
    if res.name == 'GLU' and 'HE2' in atom_names:
        return 'GLH'
    if res.name == 'LYS' and 'HZ3' not in atom_names:
        return 'LYN'
    return res.name


# ---------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cif')
    ap.add_argument('out')
    ap.add_argument('--asu')
    ap.add_argument('--ph', type=float, default=7.4)
    ap.add_argument('--covalent')
    ap.add_argument('--ligand', help='NAME:copies.pdb, noncovalent ligand with hydrogens (structure/extract_ligand.py)')
    ap.add_argument('--states', default='')
    ap.add_argument('--imine-h', help='REF:cis|trans side of the imine-like N-H of the covalent residue')
    ap.add_argument('--no-waters', action='store_true')
    ap.add_argument('--write-selection', help='write the selected heavy atoms (protein + waters, '
                    'sequence numbering) before any building, then stop: input for an external builder')
    ap.add_argument('--model', help='heavy-atom PDB with the missing residues/atoms already built '
                    '(e.g. by structure/build_missing_schrodinger.py from --write-selection); '
                    'PDBFixer then only checks it')
    ap.add_argument('--report')
    args = ap.parse_args()
    imine_h = None
    if args.imine_h:
        imine_h = tuple(args.imine_h.split(':'))
        if len(imine_h) != 2 or imine_h[1] not in ('cis', 'trans'):
            sys.exit(f'--imine-h REF:cis|trans, not {args.imine_h}')

    from openmm import unit
    from openmm.app import Modeller, PDBFile
    from pdbfixer import PDBFixer

    report = []
    log = lambda s: (report.append(s), print(s))

    d, residues = read_atoms(args.cif)
    d_asu = MMCIF2Dict(args.asu) if args.asu else d
    sequence = entity_sequence(d) or entity_sequence(d_asu)
    if not sequence:
        sys.exit('no _entity_poly_seq in the mmCIF files')
    check_modified_residues(sequence, d_asu)

    cov = None
    if args.covalent:
        fields = args.covalent.split(':')
        resnum, lig_comp, new_name, map_csv = fields[:4]
        prepin = fields[4] if len(fields) > 4 else None
        with open(map_csv) as f:
            rows = list(csv.reader(f))
        name_map = {r[0]: r[1] for r in rows[1:]}
        cov = {'resnum': int(resnum), 'comp': lig_comp, 'name': new_name, 'map': name_map,
               'prepin': read_prepin(prepin) if prepin else None}
        links = [l for l in covalent_links(d_asu) if lig_comp in (l[0][0], l[1][0])]
        if not links:
            sys.exit(f'no covalent link to {lig_comp} in _struct_conn (give --asu)')
        a, b = links[0] if links[0][1][0] == lig_comp else links[0][::-1]
        cov['res_atom'], cov['lig_atom'] = a[2], b[2]
        log(f'covalent link (ASU _struct_conn): {a[0]} {a[1]} {a[2]} - {b[0]} {b[1]} {b[2]}')

    ncov = []   # noncovalent ligand copies: {'name', 'key', 'atoms': [{name, element, xyz}]} (hydrogens included)
    if args.ligand:
        ncov_name, copies_pdb = args.ligand.split(':', 1)
        by_res = OrderedDict()
        for line in open(copies_pdb):
            if line.startswith(('ATOM', 'HETATM')):
                by_res.setdefault((line[21], line[22:26].strip()), []).append(
                    {'name': line[12:16].strip(), 'element': line[76:78].strip().capitalize(),
                     'xyz': (float(line[30:38]), float(line[38:46]), float(line[46:54]))})
        ncov = [{'name': ncov_name, 'key': k, 'atoms': v} for k, v in by_res.items()]
        if not ncov:
            sys.exit(f'--ligand: no atoms in {copies_pdb}')

    # --- select, altlocs, chains -------------------------------------------------------------
    protein = OrderedDict()   # auth chain -> {label_seq: (resname, atoms)}
    ligands, waters, dropped = [], [], defaultdict(int)
    for (chain, auth_seq, ins, comp), atoms in residues.items():
        atoms, alt = pick_altloc(atoms)
        if alt:
            log(f'altloc {chain} {comp} {auth_seq}: kept {alt[0]} of {",".join(alt[1])}')
        if comp in AMINO and atoms[0]['label_seq'] not in ('.', '?'):
            protein.setdefault(chain, OrderedDict())[int(atoms[0]['label_seq'])] = (comp, atoms)
        elif comp in WATER:
            if not args.no_waters:
                waters.append(atoms)
        elif cov and comp == cov['comp']:
            ligands.append((chain, auth_seq, [a for a in atoms if a['element'] != 'H']))
        else:
            dropped[comp] += 1
    for comp, n in dropped.items():
        log(f'dropped {n} x {comp}')
    new_chain = {c: chr(ord('A') + i) for i, c in enumerate(protein)}
    for c, nc in new_chain.items():
        log(f'protein chain {c} -> {nc}: {len(protein[c])} residues observed')

    # missing residues (sequence positions not observed), termini included
    missing = {}
    for c, res in protein.items():
        observed = sorted(res)
        gaps = [p for p in sorted(sequence) if p not in res]
        for p in gaps:
            log(f'missing residue chain {new_chain[c]} {sequence[p]} {p} '
                f'({"in --model" if args.model else "built by PDBFixer"})')
        missing[c] = gaps
        for p in observed:
            if res[p][0] != sequence[p]:
                sys.exit(f'chain {c} position {p}: {res[p][0]} in coordinates, {sequence[p]} in sequence')

    # covalent ligand -> protomer, by the bonded atom distance
    cov_res = {}   # new chain -> ligand heavy atoms
    if cov:
        for lchain, lseq, latoms in ligands:
            la = [a for a in latoms if a['name'] == cov['lig_atom']]
            best = None
            for c, res in protein.items():
                if cov['resnum'] not in res:
                    continue
                ra = [a for a in res[cov['resnum']][1] if a['name'] == cov['res_atom']]
                if la and ra:
                    r = dist(la[0]['xyz'], ra[0]['xyz'])
                    if best is None or r < best[0]:
                        best = (r, c)
            if best is None or best[0] > 2.2:
                sys.exit(f'ligand {lchain} {lseq}: no bonded {cov["res_atom"]} within 2.2 Å')
            nc = new_chain[best[1]]
            unmapped = [a['name'] for a in latoms if a['name'] not in cov['map']]
            if unmapped:
                sys.exit(f'ligand atoms not in the name map: {unmapped}')
            cov_res[nc] = latoms
            log(f'{cov["comp"]} (chain {lchain}) bonded to chain {nc} {cov["res_atom"]}'
                f'{cov["resnum"]}: {best[0]:.2f} Å; {len(latoms)} heavy atoms '
                f'(deposited H dropped; H rebuilt from the prepin topology)')

    # noncovalent ligand copies -> protomer, by the closest protein heavy atom
    for lig in ncov:
        heavy = [a['xyz'] for a in lig['atoms'] if a['element'] != 'H']
        best = None
        for c, res in protein.items():
            for p, (comp, atoms) in res.items():
                for a in atoms:
                    if a['element'] != 'H':
                        r = min(dist(a['xyz'], x) for x in heavy)
                        if best is None or r < best[0]:
                            best = (r, c, f'{comp}{p} {a["name"]}')
        lig['chain'] = new_chain[best[1]]
        n_h = sum(a['element'] == 'H' for a in lig['atoms'])
        log(f'{lig["name"]} (copy {lig["key"][0]} {lig["key"][1]}) -> chain {lig["chain"]}: {len(heavy)} heavy atoms + '
            f'{n_h} H (kept as given), closest protein heavy atom {best[2]} at {best[0]:.2f} Å')

    # --- 3. PDBFixer: protein + waters -------------------------------------------------------
    lines, serial = [], 1
    for c, res in protein.items():
        for p, (comp, atoms) in res.items():
            for a in atoms:
                if a['element'] == 'H':
                    continue
                lines.append(pdb_line(serial, a['name'], comp, new_chain[c], p, a['xyz'], a['element']))
                serial += 1
        lines.append('TER\n')
    for i, atoms in enumerate(waters, 1):
        for a in atoms:
            if a['element'] != 'H':
                lines.append(pdb_line(serial, a['name'], 'HOH', 'W', i, a['xyz'], a['element'], het=True))
                serial += 1
    lines.append('END\n')
    if args.write_selection:
        with open(args.write_selection, 'w') as f:
            f.writelines(lines)
        log(f'wrote the selection to {args.write_selection}; missing residues: ' +
            '; '.join(f'chain {new_chain[c]} ' + ' '.join(f'{sequence[p]}{p}' for p in g) for c, g in missing.items() if g))
        return
    if args.model:
        lines = [l for l in open(args.model) if l.startswith(('ATOM', 'HETATM', 'TER', 'END'))]
        missing = {c: [] for c in missing}
        log(f'model with built residues/atoms read from {args.model}')
    fixer = PDBFixer(pdbfile=io.StringIO(''.join(lines)))
    fixer.findMissingResidues()
    fixer.missingResidues = {}
    chains = list(fixer.topology.chains())
    for c, gaps in missing.items():
        ch = [x for x in chains if x.id == new_chain[c]][0]
        resids = [int(r.id) for r in ch.residues()]
        for p in gaps:
            idx = sum(1 for r in resids if r < p)
            fixer.missingResidues.setdefault((ch.index, idx), []).append(sequence[p])
    fixer.findNonstandardResidues()
    fixer.findMissingAtoms()
    for r, atoms in fixer.missingAtoms.items():
        log(f'missing atoms chain {r.chain.id} {r.name}{r.id}: {" ".join(a.name for a in atoms)} (built by PDBFixer)')
    before = {(a.residue.chain.id, a.residue.id, a.name) for a in fixer.topology.atoms()}
    fixer.addMissingAtoms()
    built = frozenset((a.residue.chain.id, a.residue.id, a.name) for a in fixer.topology.atoms()
                      if (a.residue.chain.id, a.residue.id, a.name) not in before
                      and a.element.symbol != 'H' and a.name != 'OXT')
    # terminal OXT: placed from the crystal C=O (sp2 geometry), then kept fixed like the crystal
    # atoms; listed with its closest heavy atom, since a short O...O contact is not a tleap error
    import numpy as np
    fx_xyz = np.array(fixer.positions.value_in_unit(unit.angstrom))
    fx_atoms = list(fixer.topology.atoms())
    for a in fx_atoms:
        if a.name == 'OXT' and (a.residue.chain.id, a.residue.id, a.name) not in before:
            others = [b for b in fx_atoms if b.residue != a.residue and b.element.symbol != 'H']
            dd = np.linalg.norm(fx_xyz[[b.index for b in others]] - fx_xyz[a.index], axis=1)
            j = int(np.argmin(dd))
            b = others[j]
            log(f'C-terminal OXT added chain {a.residue.chain.id} {a.residue.name}{a.residue.id} (PDBFixer, '
                f'from the C=O; fixed): closest heavy atom {b.residue.chain.id} {b.residue.name}{b.residue.id} '
                f'{b.name} {dd[j]:.2f} Å')

    # waters: symmetry duplicates (assembly files repeat waters on the 2-fold axis) and waters
    # overlapping protein/ligand heavy atoms (e.g. side chains just built) are removed
    import numpy as np
    fixed = Modeller(fixer.topology, fixer.positions)
    xyz = np.array(fixed.getPositions().value_in_unit(unit.angstrom))
    solute = [a.index for a in fixed.topology.atoms() if a.residue.chain.id != 'W' and a.element.symbol != 'H']
    solute_xyz = np.vstack([xyz[solute]] + [np.array([a['xyz'] for a in l]) for l in cov_res.values()]
                           + [np.array([a['xyz'] for a in lig['atoms'] if a['element'] != 'H']) for lig in ncov])
    kept_o, drop, n_dup, n_clash = [], [], 0, 0
    for res in fixed.topology.residues():
        if res.chain.id != 'W':
            continue
        o = xyz[[a.index for a in res.atoms() if a.element.symbol == 'O'][0]]
        if kept_o and np.min(np.linalg.norm(np.array(kept_o) - o, axis=1)) < 2.0:
            drop.append(res); n_dup += 1
        elif np.min(np.linalg.norm(solute_xyz - o, axis=1)) < 2.2:
            drop.append(res); n_clash += 1
        else:
            kept_o.append(o)
    fixed.delete(drop)
    log(f'waters: {len(kept_o)} kept; dropped {n_dup} within 2.0 Å of another water '
        f'(symmetry copies), {n_clash} within 2.2 Å of protein/ligand heavy atoms')
    n_waters = len(kept_o)

    # --- 4. protonation ----------------------------------------------------------------------
    heavy = io.StringIO()
    PDBFile.writeFile(fixed.topology, fixed.positions, heavy, keepIds=True)
    pk_text = heavy.getvalue().replace('END\n', '')
    for nc, latoms in cov_res.items():   # ligand atoms present for PROPKA (environment)
        for a in latoms:
            pk_text += pdb_line(1, a['name'][:4], 'LIG', nc, 900, a['xyz'], a['element'], het=True)
    for k, lig in enumerate(ncov):   # noncovalent ligand heavy atoms, also environment
        for a in lig['atoms']:
            if a['element'] != 'H':
                pk_text += pdb_line(1, a['name'][:4], 'LIG', lig['chain'], 901 + k, a['xyz'], a['element'], het=True)
    pk_text += 'END\n'
    skip = {(nc, cov['resnum']) for nc in cov_res} if cov else set()
    with tempfile.TemporaryDirectory() as tmp:
        pkas = run_propka(pk_text, args.ph, tmp)
    variants, notes = variants_from_pka(fixed.topology, pkas, args.ph, skip)
    for n in notes:
        log(n)
    for (c, num, name), pka in sorted(pkas.items(), key=lambda x: (x[0][0], x[0][1])):
        if name in ('HIS', 'ASP', 'GLU', 'LYS', 'CYS', 'TYR') and abs(pka - args.ph) < 1.5:
            log(f'propka {c} {name}{num}: pKa {pka:.2f} (within 1.5 of pH {args.ph})')
    manual = dict(x.split(':') for x in args.states.split(',') if x)
    base = {'HID': 'HIS', 'HIE': 'HIS', 'HIP': 'HIS', 'ASH': 'ASP', 'ASP': 'ASP', 'GLH': 'GLU',
            'GLU': 'GLU', 'LYN': 'LYS', 'LYS': 'LYS'}
    for res in fixed.topology.residues():
        state = manual.get(res.id)
        if state and res.chain.id != 'W':
            if base.get(state) != res.name:
                sys.exit(f'--states {res.id}:{state}: residue {res.id} is {res.name}')
            variants[res.index] = state
    if manual:
        log(f'protonation set by hand (--states): {args.states}')
    # the ligand joins the hydrogen placement as a residue without template (no H added to it),
    # so its N/O/F atoms count as hydrogen-bond partners when Modeller picks HIS tautomers
    from openmm.app import Topology, element as elem
    modeller = Modeller(fixed.topology, fixed.positions)
    if cov_res:
        lig_top, lig_pos = Topology(), []
        for nc, latoms in cov_res.items():
            lch = lig_top.addChain('L' + nc)
            lres = lig_top.addResidue('LIG', lch, str(cov['resnum']))
            for a in latoms:
                lig_top.addAtom(a['name'], elem.get_by_symbol(a['element']), lres)
                lig_pos.append(openmm_vec(a['xyz']))
        modeller.add(lig_top, lig_pos * unit.angstrom)
        variants += [None] * len(cov_res)
    if ncov:   # noncovalent ligand heavy atoms: hydrogen-bond partners for the HIS tautomers, as above
        lig_top, lig_pos = Topology(), []
        for k, lig in enumerate(ncov):
            lch = lig_top.addChain(f'LN{k}')
            lres = lig_top.addResidue('LIG', lch, str(901 + k))
            for a in lig['atoms']:
                if a['element'] != 'H':
                    lig_top.addAtom(a['name'], elem.get_by_symbol(a['element']), lres)
                    lig_pos.append(openmm_vec(a['xyz']))
        modeller.add(lig_top, lig_pos * unit.angstrom)
        variants += [None] * len(ncov)
    modeller.addHydrogens(pH=args.ph, variants=variants)

    # --- 5-6. write ----------------------------------------------------------------------------
    cov_h = {}
    if cov and cov['prepin']:
        pos0 = modeller.getPositions().value_in_unit(unit.angstrom)
        for ch in modeller.topology.chains():
            if ch.id not in cov_res:
                continue
            res_list = list(ch.residues())
            res = [r for r in res_list if int(r.id) == cov['resnum']][0]
            prev = res_list[res_list.index(res) - 1]
            named = {a.name: np.array(pos0[a.index]) for a in res.atoms() if a.element.symbol != 'H' and a.name != 'OXT'}
            named.update({cov['map'][a['name']]: np.array(a['xyz']) for a in cov_res[ch.id]})
            prev_c = np.array([pos0[a.index] for a in prev.atoms() if a.name == 'C'][0])
            # environment for the imine-like N-H choice: heavy atoms only. Modeller minimizes the
            # hydrogens it adds, so their positions change slightly from run to run, and the
            # relaxation moves them anyway; heavy atoms make the choice reproducible
            env = np.array([pos0[a.index] for a in modeller.topology.atoms()
                            if a.residue != res and not a.residue.chain.id.startswith('L')
                            and a.element.symbol != 'H'])
            cov_h[ch.id] = custom_residue_hydrogens(cov['prepin'], named, prev_c, env, log,
                                                    f'chain {ch.id} {cov["name"]}{res.id}', imine_h)
            missing_h = [n for n, t in cov['prepin']['atoms'].items() if t.upper().startswith('H') and n not in cov_h[ch.id]]
            if missing_h:
                sys.exit(f'no position for {missing_h}')
    pos = relax_hydrogens(modeller, cov_res, cov, log, built, cov_h,
                          fixed=[(a['xyz'], a['element']) for lig in ncov for a in lig['atoms']])
    out, serial, states = [], 1, defaultdict(list)
    protein_chains = [ch for ch in modeller.topology.chains() if ch.id != 'W' and not ch.id.startswith('L')]
    water_chains = [ch for ch in modeller.topology.chains() if ch.id == 'W']
    for ch in protein_chains:
        for res in ch.residues():
            names = {a.name for a in res.atoms()}
            if cov and ch.id in cov_res and int(res.id) == cov['resnum']:
                for a in res.atoms():
                    if a.element.symbol != 'H' and a.name != 'OXT':
                        out.append(pdb_line(serial, a.name, cov['name'], ch.id, int(res.id), pos[a.index], a.element.symbol, het=True))
                        serial += 1
                for a in cov_res[ch.id]:
                    out.append(pdb_line(serial, cov['map'][a['name']], cov['name'], ch.id, int(res.id), a['xyz'], a['element'], het=True))
                    serial += 1
                for h, xyz_h in cov_h.get(ch.id, {}).items():
                    out.append(pdb_line(serial, h, cov['name'], ch.id, int(res.id), xyz_h, 'H', het=True))
                    serial += 1
                continue
            rn = amber_resname(res, names)
            if rn != res.name or res.name == 'HIS':
                states[rn].append(f'{ch.id}{res.id}')
            first = res == next(ch.residues())
            for a in res.atoms():
                name = 'H1' if first and a.name == 'H' else a.name   # Amber N-terminus: H1 H2 H3
                out.append(pdb_line(serial, name, rn, ch.id, int(res.id), pos[a.index], a.element.symbol))
                serial += 1
        out.append('TER\n')
    for lig in ncov:   # noncovalent ligand copies, as given (hydrogens included), one residue each
        for a in lig['atoms']:
            out.append(pdb_line(serial, a['name'], lig['name'], lig['chain'], int(lig['key'][1]), a['xyz'], a['element'].upper(), het=True))
            serial += 1
        out.append('TER\n')
    for ch in water_chains:
        for res in ch.residues():
            for a in res.atoms():
                out.append(pdb_line(serial, a.name, 'WAT', 'W', int(res.id), pos[a.index], a.element.symbol, het=True))
                serial += 1
            out.append('TER\n')
    out.append('END\n')
    with open(args.out, 'w') as f:
        f.writelines(out)
    for rn in sorted(states):
        log(f'protonation {rn}: {" ".join(states[rn])}')
    log(f'pH {args.ph}; wrote {args.out}: {len(protein_chains)} protein chains, '
        f'{sum(1 for _ in protein_chains[0].residues())} residues/chain, '
        + (f'{len(ncov)} x {ncov[0]["name"]}, ' if ncov else '') + f'{n_waters} waters')
    if args.report:
        with open(args.report, 'w') as f:
            f.write('\n'.join(report) + '\n')


if __name__ == '__main__':
    main()
