"""
RMSF of each production replica by residue (CA atoms), replica means, RMSF ratios, and RMSF written as B-factors.

    from traj_analysis import load, rmsf
    ref, rep_list = load.make_universe(*load.amber_md_paths(model_dir))
    chains = load.protomer_chains(nres=306, n_protomers=2)
    result = rmsf.get_per_rep_rmsf(rep_list, ref, chains)    # {'global', 'A', 'B'}: (replicas, residues), Å
    mean = rmsf.replica_mean(result, chains)                 # {'A', 'B', 'mean'}: (residues,)
    ratio = rmsf.chain_ratio(lig['A'], lig['B'], apo['A'], apo['B'])   # (residues, 3): A, B, mean of chains

Ported from the TRJ-01 notebook (get_per_rep_rmsf, the replica means, chain_ratio, normalize, rank_residues,
save_rmsf_pdb); the notebook took (ligand, state) and saved the arrays itself, here the chains are an
argument and the caller saves. get_per_rep_rmsf aligns each replica once, on a copy (see its docstring;
the faithful port is commit f2f1605). The amber_md run scripts write backbone
RMSF by residue (processed/prod/rmsf/dat/), a different quantity.
Needs MDAnalysis and numpy.
"""

import numpy as np
from MDAnalysis.analysis import align, rms

from traj_analysis.rmsd import resid_selection


def get_per_rep_rmsf(rep_list, ref, chains, fit='backbone and name CA', atoms='name CA'):
    """
    RMSF of each replica by residue, after aligning the trajectory on `fit` to ref.

    rep_list : one Universe per replica (load.make_universe); not modified
    ref      : the reference Universe at its current frame (load.make_universe: frame 0 of replica 1)
    chains   : [(name, first resid, last resid), ...] (load.protomer_chains)
    fit      : alignment selection (default 'backbone and name CA')
    atoms    : atoms measured in each range (default 'name CA', one value per residue)

    Returns {'global': (replicas, residues)} for one protomer; with several, also one entry per chain
    ('A', 'B', ...). 'global' covers resid <first of the first chain>-<last of the last chain>.

    Each replica is copied and aligned once, in memory, and every selection is measured on that copy.
    Changed from the notebook (which repeated AverageStructure + AlignTraj in place for each selection, so
    the chains were measured after extra fits and rep_list was overwritten): 'global' is identical to the
    notebook's, the chains differ only at floating-point level (tests/check_traj_analysis.py reports it).
    """
    selections = {'global': resid_selection(chains[0][1], chains[-1][2], atoms)}
    if len(chains) > 1:
        selections.update({name: resid_selection(first, last, atoms) for name, first, last in chains})

    rmsf_lists = {key: [] for key in selections}  # append rmsf's here
    for rep in rep_list:  # iterate over replicas
        aligned = rep.copy()  # the caller's Universe keeps its own coordinates
        align.AlignTraj(aligned, ref, select=fit, in_memory=True).run()
        for key, sel in selections.items():
            rmsf_lists[key].append(rms.RMSF(aligned.select_atoms(sel)).run().results.rmsf)
        del aligned  # one replica in memory at a time
    return {key: np.array(values) for key, values in rmsf_lists.items()}  # (replicas, residues)


def replica_mean(result, chains):
    """
    Mean over the replicas (the notebook's replacement for TRJ-02's row [3], 'running mean from triplicates').
    One protomer: {'global': (residues,)}. Several: {'A', 'B', ...: (residues,), 'mean': mean of the chains}.
    """
    if len(chains) == 1:
        return {'global': result['global'].mean(axis=0)}
    mean = {name: result[name].mean(axis=0) for name, _, _ in chains}
    mean['mean'] = np.mean([mean[name] for name, _, _ in chains], axis=0)
    return mean


def chain_ratio(num_a, num_b, den_a, den_b):
    """
    RMSF ratio chain by chain: values < 1 are residues stabilized, > 1 destabilized, relative to the denominator.
    Returns (residues, 3): columns chain A, chain B, mean of chains.
    """
    ra, rb = num_a / den_a, num_b / den_b
    return np.column_stack((ra, rb, np.mean([ra, rb], axis=0)))


def normalize(arr, t_min, t_max):
    """Scale a one dimensional array to [t_min, t_max] (TRJ-02)."""
    norm_arr = []
    diff = t_max - t_min
    diff_arr = max(arr) - min(arr)

    for i in arr:
        temp = (((i - min(arr)) * diff) / diff_arr) + t_min
        norm_arr.append(temp)

    return np.array(norm_arr)


def rank_residues(ratio, ref, n_show=15):
    """
    Print the n_show most stabilized (ratio < 1) and destabilized (ratio > 1) residues; residue numbers count
    from 1 along ref's residues (chain A numbering for a per-chain ratio).
    Returns {residue number: (residue name, ratio rounded to 3 decimals)}.
    """
    residues = ref.residues.resnames.tolist()

    median = 1
    residue_dict = {}

    for index, (resname, rmsf_value) in enumerate(zip(residues, np.round(ratio, 3)), start=1):
        residue_dict[index] = (resname, rmsf_value)

    stabilized = dict(sorted({k: v for k, v in residue_dict.items() if v[1] < median}.items(), key=lambda item: item[1][1]))
    destabilized = dict(sorted({k: v for k, v in residue_dict.items() if v[1] > median}.items(), key=lambda item: item[1][1], reverse=True))

    print("Residue Number\tResidue Name\tRMSF")
    print("Stabilized Residues:")
    for k, v in list(stabilized.items())[:n_show]:
        print(f"{v[0]+str(k)}\t{v[1]}")

    print("\nDestabilized Residues:")
    for k, v in list(destabilized.items())[:n_show]:
        print(f"{v[0]+str(k)}\t{v[1]}")

    return residue_dict


def save_rmsf_pdb(u, pdb_path, rmsf, extra_sel=None, chains=None):
    """
    Write the protein of u with one value per residue (e.g. RMSF or an RMSF ratio) as the B-factor of its atoms.

    rmsf      : one value per residue, in the order of the protein residues
    extra_sel : residues inside the chain that MDAnalysis does not count as protein, e.g. a covalent ligand
                residue ('resname NRM', Cys145 + nirmatrelvir in MPro). Without it, every value after that
                residue lands one residue too early.
    chains    : [(name, first resid, last resid), ...] (load.protomer_chains). Amber topologies have no chain IDs;
                with chains, the pdb gets them, residues are numbered within their chain (chain B 307-612 -> 1-306,
                so NRM 451 is NRM 145 of chain B) and a TER record ends each chain. Protein residues after the last
                chain (e.g. the capped substrate peptides of the MPro nat systems, ACE ... NME) get chains of their
                own, one per peptide, numbered from 1, from chain C on (also in monomers, so B is always a
                protomer) or after the last protomer chain; their B-factor is 0 (no value in rmsf).
                This is done on a copy of u, so u keeps its numbering.
                Without chains: chain X, topology numbering (as the TRJ-01 notebook wrote).
    """
    if chains:
        u = u.copy()
        u.add_TopologyAttr('chainIDs')
        # peptides after the last chain, found before any residue is renumbered
        end = max(last for _, _, last in chains)
        sel = 'protein' + (f' or {extra_sel}' if extra_sel else '')
        peptides = []
        for res in u.select_atoms(sel).residues:
            if res.resid <= end:
                continue
            if not peptides or res.resname == 'ACE' or peptides[-1][-1].resname == 'NME' \
                    or res.resid != peptides[-1][-1].resid + 1:
                peptides.append([])
            peptides[-1].append(res)
        for name, first, last in chains:
            group = u.select_atoms(f'resid {first}-{last}')
            group.chainIDs = name
            group.residues.resids = group.residues.resids - (first - 1)
        start = max('C', chr(ord(max(name for name, _, _ in chains)) + 1))
        free = [c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if c >= start]
        for name, peptide in zip(free, peptides):
            for number, res in enumerate(peptide, start=1):
                res.atoms.chainIDs = name
                res.resid = number
    if not hasattr(u.atoms, 'tempfactors'):  # so the function can be called twice on one universe
        u.add_TopologyAttr('tempfactors')
    protein = u.select_atoms('protein' + (f' or {extra_sel}' if extra_sel else ''))
    for residue, r_value in zip(protein.residues, rmsf):
        residue.atoms.tempfactors = r_value

    protein.write(pdb_path)
    if chains:
        add_ter_records(pdb_path)
    return pdb_path


def add_ter_records(pdb_path):
    """Insert a TER line after the last ATOM/HETATM of each chain (column 22) of a pdb file (MDAnalysis writes none)."""
    with open(pdb_path) as handle:
        lines = handle.read().splitlines()
    out = []
    for i, line in enumerate(lines):
        out.append(line)
        if line.startswith(('ATOM', 'HETATM')):
            following = next((l for l in lines[i + 1:] if l.startswith(('ATOM', 'HETATM', 'END'))), 'END')
            if following.startswith('END') or following[21] != line[21]:
                out.append('TER')
    with open(pdb_path, 'w') as handle:
        handle.write('\n'.join(out) + '\n')
