"""
RMSD of each production replica against a reference, per protomer and for the whole protein.

    from traj_analysis import load, rmsd
    ref, rep_list = load.make_universe(*load.amber_md_paths(model_dir))
    chains = load.protomer_chains(nres=306, n_protomers=2)
    result = rmsd.get_per_rep_rmsd(rep_list, ref, chains)
    result['global'], result['A'], result['B'], result['mean']     # each (replicas, frames), in Å

Default: superposition on the protein backbone, RMSD of the CA atoms (the convention of the TRJ-01 notebook,
from which get_per_rep_rmsd is ported; the notebook took (ligand, state) and saved the arrays itself, here the
chains are an argument and the caller saves). The amber_md run scripts write a different quantity,
heavy-atom RMSD (processed/prod/rmsd/dat/); the two are not interchangeable.
Needs MDAnalysis and numpy.
"""

import numpy as np
from MDAnalysis.analysis import rms

from traj_analysis.load import common_frames


def resid_selection(first, last, atoms='name CA'):
    """'resid <first>-<last> and <atoms>' (atoms=None: all atoms of the range)."""
    return f'resid {first}-{last}' + (f' and {atoms}' if atoms else '')


def get_per_rep_rmsd(rep_list, ref, chains, fit='backbone', atoms='name CA', stop=None, label=''):
    """
    RMSD of each replica against ref, after superposition of every frame on `fit`.

    rep_list : one Universe per replica (load.make_universe)
    ref      : the reference Universe at its current frame (load.make_universe: frame 0 of replica 1)
    chains   : [(name, first resid, last resid), ...] (load.protomer_chains)
    fit      : superposition selection (default 'backbone')
    atoms    : atoms measured in each range (default 'name CA')
    stop     : last frame (exclusive); None = all frames shared by the replicas
    label    : name printed when the replicas differ in length

    Returns {'global': (replicas, frames)} for one protomer; with several, also one entry per chain
    ('A', 'B', ...) and 'mean', the mean of the chains (used to compare dimers with each other).
    'global' covers resid <first of the first chain>-<last of the last chain>.
    All replicas are cut to the shortest one (arrays of shape (replicas, frames) need the same length).
    """
    n_frames = common_frames(rep_list, label)
    stop = n_frames if stop is None else min(stop, n_frames)

    # Calculate the RMSD for a given list of trajectories and the reference:
    def get_rmsd(sel):
        rmsd_list = []  # append rmsd's here
        for rep in rep_list:  # iterate over replicas
            R = rms.RMSD(rep, ref, select=fit, groupselections=[sel])
            R.run(start=0, stop=stop)
            rmsd_list.append(R.results.rmsd[:, 3])  # column 3 = the group selection
        return np.array(rmsd_list)  # (replicas, frames)

    result = {'global': get_rmsd(resid_selection(chains[0][1], chains[-1][2], atoms))}
    if len(chains) > 1:
        for name, first, last in chains:
            result[name] = get_rmsd(resid_selection(first, last, atoms))
        result['mean'] = np.mean([result[name] for name, _, _ in chains], axis=0)
    return result
