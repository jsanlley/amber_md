"""
CA-CA distances of residue pairs in each production replica, per protomer or across the dimer interface.

    from traj_analysis import load, distances
    ref, rep_list = load.make_universe(*load.amber_md_paths(model_dir))
    chains = load.protomer_chains(nres=306, n_protomers=2)
    pairs = [(41, 145),           # one pair, measured in chain A (H41-C145_A) and in chain B (H41-C145_B)
             (166, 1, True)]      # interchain: E166-S1' and S1-E166' (chain A residue with chain B residue)
    dist = distances.get_distances(rep_list, pairs, chains, names={'NRM': 'C'})   # {label: (replicas, frames)}, Å

Residue numbers in `pairs` count within one protomer (1-NRES); chain B residues are found by the chain offset.
Labels carry the one-letter code and number, e.g. 'H41-C145'; a residue of the second protomer gets a prime
("S1'"). Letters come from the residue names of the topology (Amber variants included); `names` adds the
letter of any other residue, e.g. a covalent ligand residue ({'NRM': 'C'}: Cys145 + nirmatrelvir in MPro).

Ported from the TRJ-01 notebook (residue_label, get_distances, save_distances), which took the letters from
the MPro sequence and the chain offset 306; here the letters come from the topology and the offset from the
chains, and the caller saves (safe_label gives a file-name-safe label).
Needs MDAnalysis and numpy.
"""

import numpy as np
from MDAnalysis.analysis import distances

from traj_analysis.load import common_frames

# one-letter codes, including the Amber names of protonation states and disulfides
THREE_TO_ONE = {'ALA': 'A', 'ARG': 'R', 'ASN': 'N', 'ASP': 'D', 'ASH': 'D', 'CYS': 'C', 'CYX': 'C', 'CYM': 'C',
                'GLN': 'Q', 'GLU': 'E', 'GLH': 'E', 'GLY': 'G', 'HIS': 'H', 'HID': 'H', 'HIE': 'H', 'HIP': 'H',
                'ILE': 'I', 'LEU': 'L', 'LYS': 'K', 'LYN': 'K', 'MET': 'M', 'PHE': 'F', 'PRO': 'P', 'SER': 'S',
                'THR': 'T', 'TRP': 'W', 'TYR': 'Y', 'VAL': 'V'}


def residue_letters(u, names=None):
    """{resid: one-letter code} for every residue of u; names = extra {resname: letter}; unknown residues are 'X'."""
    table = {**THREE_TO_ONE, **(names or {})}
    return {res.resid: table.get(res.resname, 'X') for res in u.residues}


def residue_label(res, letters, offset):
    """Letter + number in one protomer's numbering: 40 -> 'F40'; a residue of the second protomer (> offset) gets a prime: 346 -> "F40'"."""
    if res > offset:
        return f"{letters[res]}{res - offset}'"
    return f"{letters[res]}{res}"


def safe_label(label):
    """Label usable as a file name: the prime becomes 'i' ("S1-E166'" -> 'S1-E166i')."""
    return label.replace("'", 'i')


def pair_entries(u, pairs, chains, interchain=False, names=None, verbose=True):
    """
    The labels of the distances get_distances measures, each with its two residues in topology numbering:
    {label: (resid 1, resid 2)}. Needs only the topology (u may be a Universe of the prmtop alone), so the
    labels, and the file names built from them, are known before any trajectory is read.
    Arguments as in get_distances; verbose prints the interchain pairs skipped for a monomer.
    """
    if len(chains) > 2:
        raise ValueError('get_distances handles one protomer or a dimer')
    offset = chains[1][1] - 1 if len(chains) == 2 else chains[0][2]   # resid shift from chain A to chain B (306 for MPro)
    letters = residue_letters(u, names)

    entries = {}   # label -> (resid 1, resid 2) in topology numbering
    for pair in pairs:
        a, b = pair[0], pair[1]
        inter = pair[2] if len(pair) > 2 else interchain
        base = f'{residue_label(a, letters, offset)}-{residue_label(b, letters, offset)}'
        if len(chains) == 1:
            if inter:
                if verbose:
                    print(f'interchain pair {base} skipped: monomer')
                continue
            entries[base] = (a, b)
        elif inter:
            entries[f'{residue_label(a, letters, offset)}-{residue_label(b + offset, letters, offset)}'] = (a, b + offset)   # e.g. S1-C145'
            entries[f'{residue_label(b, letters, offset)}-{residue_label(a + offset, letters, offset)}'] = (b, a + offset)   # e.g. C145-S1'
        else:
            entries[f'{base}_{chains[0][0]}'] = (a, b)
            entries[f'{base}_{chains[1][0]}'] = (a + offset, b + offset)
    return entries


def get_distances(rep_list, pairs, chains, interchain=False, names=None, label=''):
    """
    Distance between the CA atoms of residue pairs for each replica and frame.

    rep_list   : one Universe per replica (load.make_universe)
    pairs      : list of (res_a, res_b) or (res_a, res_b, interchain), residue numbers of one protomer (1-NRES)
    chains     : [(name, first resid, last resid), ...] (load.protomer_chains): one protomer or a dimer
    interchain : default for pairs written without the third element
    names      : extra {resname: letter} for the labels (see residue_letters)
    label      : name printed when the replicas differ in length

    One protomer: one distance per pair, label 'H41-C145' (an interchain pair is skipped).
    Dimer: each pair in chain A and in chain B, labels ending in '_A' / '_B'; an interchain pair instead gives
    both cross-chain distances, res_a of chain A with res_b of chain B and res_b of chain A with res_a of chain B
    ((1, 145, True): "S1-C145'" and "C145-S1'").
    Labels and residues come from pair_entries.
    Returns {label: (replicas, frames)}; all replicas are cut to the shortest one.
    """
    entries = pair_entries(rep_list[0], pairs, chains, interchain, names)

    n_frames = common_frames(rep_list, label)
    dist = {lab: [] for lab in entries}
    for rep in rep_list:
        groups = {}
        for lab, (r1, r2) in entries.items():
            g1 = rep.select_atoms(f'resid {r1} and name CA')
            g2 = rep.select_atoms(f'resid {r2} and name CA')
            assert len(g1) == 1 and len(g2) == 1, f'{lab}: resid {r1} / {r2} not found'
            groups[lab] = (g1, g2)
        per_rep = {lab: [] for lab in entries}
        for ts in rep.trajectory[:n_frames]:
            for lab, (g1, g2) in groups.items():
                dist_arr = distances.distance_array(g1.positions, g2.positions, box=rep.dimensions)
                per_rep[lab].append(np.min(dist_arr))
        for lab in entries:
            dist[lab].append(per_rep[lab])
    return {lab: np.array(v) for lab, v in dist.items()}
