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
argument and the caller saves. get_per_rep_rmsf repeats the notebook's calls in the same order, so the
output equals the notebook's to the last bit (see its docstring). The amber_md run scripts write backbone
RMSF by residue (processed/prod/rmsf/dat/), a different quantity.
Needs MDAnalysis and numpy.
"""

import numpy as np
from MDAnalysis.analysis import align, rms

from traj_analysis.rmsd import resid_selection


def get_per_rep_rmsf(rep_list, ref, chains, fit='backbone and name CA', atoms='name CA'):
    """
    RMSF of each replica by residue, after aligning the trajectory on `fit` to ref.

    rep_list : one Universe per replica (load.make_universe)
    ref      : the reference Universe at its current frame (load.make_universe: frame 0 of replica 1)
    chains   : [(name, first resid, last resid), ...] (load.protomer_chains)
    fit      : alignment selection (default 'backbone and name CA')
    atoms    : atoms measured in each range (default 'name CA', one value per residue)

    Returns {'global': (replicas, residues)} for one protomer; with several, also one entry per chain
    ('A', 'B', ...). 'global' covers resid <first of the first chain>-<last of the last chain>.

    Faithful port of the notebook, with two side effects kept on purpose (to be revisited in a separate change):
    - AlignTraj(in_memory=True) loads each replica into memory and replaces its coordinates with the aligned
      ones: the Universes in rep_list are modified (distances are not affected; RMSD is computed on its own fit).
    - AverageStructure(...).run() looks unused, but once a replica is in memory it re-fits the in-memory
      coordinates again, so each selection after the first (the chains) is measured after one more fit.
    """
    # Calculate the RMSF for a given replica
    def calc_rmsf(rep, ref, sel):
        align.AverageStructure(rep, ref, select=fit, ref_frame=0).run()
        align.AlignTraj(rep, ref, select=fit, in_memory=True).run()
        c_alphas = rep.select_atoms(sel)
        R = rms.RMSF(c_alphas).run()
        return R.results.rmsf

    def get_rmsf(sel):
        rmsf_list = []  # append rmsf's here
        for rep in rep_list:  # iterate over replicas
            rmsf_list.append(calc_rmsf(rep, ref, sel))
        return np.array(rmsf_list)  # (replicas, residues)

    # same order as the notebook: whole protein first, then each chain
    result = {'global': get_rmsf(resid_selection(chains[0][1], chains[-1][2], atoms))}
    if len(chains) > 1:
        for name, first, last in chains:
            result[name] = get_rmsf(resid_selection(first, last, atoms))
    return result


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


def save_rmsf_pdb(u, pdb_path, rmsf, extra_sel=None):
    """
    Write the protein of u with one value per residue (e.g. RMSF or an RMSF ratio) as the B-factor of its atoms.

    rmsf      : one value per residue, in the order of the protein residues
    extra_sel : residues inside the chain that MDAnalysis does not count as protein, e.g. a covalent ligand
                residue ('resname NRM', Cys145 + nirmatrelvir in MPro). Without it, every value after that
                residue lands one residue too early.
    """
    if not hasattr(u.atoms, 'tempfactors'):  # so the function can be called twice on one universe
        u.add_TopologyAttr('tempfactors')
    protein = u.select_atoms('protein' + (f' or {extra_sel}' if extra_sel else ''))
    for residue, r_value in zip(protein.residues, rmsf):
        residue.atoms.tempfactors = r_value

    return protein.write(pdb_path)
