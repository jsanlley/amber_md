"""
Load the processed production replicas of a model with MDAnalysis (README "Output layout": processed/prod/).

The loader takes explicit paths: the dry topology and one dry trajectory per replica. amber_md_paths() finds
them in a model folder processed by the amber_md run scripts; a project whose trajectories have another layout
(e.g. older simulations) builds the same (topology, [replica trajectories]) pair itself, so nothing has to be
moved or renamed to be analyzed.

    from traj_analysis import load
    top, reps = load.amber_md_paths('/path/to/model/md')
    ref, rep_list = load.make_universe(top, reps)     # ref = frame 0 of replica 1
    chains = load.protomer_chains(nres=306, n_protomers=2)
    time_ns = load.frames_to_ns(len(rep_list[0].trajectory))

Ported from the TRJ-01 trajectory-analysis notebook (replica_paths, make_universe, make_combined_universe,
common_frames, frames_to_ns); the chain ranges replace its hard-coded resid 1-306 / 307-612.
Needs MDAnalysis and numpy.
"""

import re
from pathlib import Path

import numpy as np
import MDAnalysis as mda


# ps between two frames of the processed production trajectories: PROD_WRITE_PS (100) x PROD_PROCESS_STRIDE (10)
# in config/defaults.conf. The same for the older MPro trajectories (every 10th of the 100 ps frames).
PS_PER_FRAME = 1000


def amber_md_paths(model_dir, system=None):
    """
    Dry topology and replica trajectories of a model folder processed by amber_md:
        <model_dir>/processed/<system>_dry.prmtop
        <model_dir>/processed/prod/trajectories/<system>_rep<N>_prod_aligned_dry.nc
    system : the SYSTEM_NAME; None = taken from the only *_dry.prmtop in processed/
    Returns (topology, [trajectory of replica 1, 2, ...]), replicas sorted by number.
    """
    processed = Path(model_dir) / 'processed'
    if system is None:
        prmtops = sorted(processed.glob('*_dry.prmtop'))
        if len(prmtops) != 1:
            raise FileNotFoundError(f'expected one *_dry.prmtop in {processed}, found {len(prmtops)}: give system=')
        system = prmtops[0].name[:-len('_dry.prmtop')]
    top = processed / f'{system}_dry.prmtop'
    if not top.exists():
        raise FileNotFoundError(top)

    # replica number from the file name, so rep10 comes after rep9
    pattern = re.compile(rf'{re.escape(system)}_rep(\d+)_prod_aligned_dry\.nc$')
    found = {}
    for nc in (processed / 'prod' / 'trajectories').glob(f'{system}_rep*_prod_aligned_dry.nc'):
        match = pattern.match(nc.name)
        if match:
            found[int(match.group(1))] = nc
    if not found:
        raise FileNotFoundError(f'no {system}_rep<N>_prod_aligned_dry.nc in {processed}/prod/trajectories')
    return str(top), [str(found[n]) for n in sorted(found)]


def make_universe(top, reps):
    """One Universe per replica, and the reference: frame 0 of replica 1 (a Universe of its own)."""
    rep_list = [mda.Universe(top, r) for r in reps]
    ref = mda.Universe(top, reps[0])
    return ref, rep_list


def make_combined_universe(top, reps):
    """The replicas chained into one trajectory (used for PCA)."""
    return mda.Universe(top, list(reps))


def common_frames(rep_list, label=''):
    """
    Number of frames shared by all replicas: arrays of shape (replicas, frames) need the same length.
    Prints a note when the replicas differ (the shorter ones then set the length).
    """
    lengths = [len(rep.trajectory) for rep in rep_list]
    n = min(lengths)
    if len(set(lengths)) > 1:
        prefix = f'{label}: ' if label else ''
        print(f'{prefix}replicas have {lengths} frames; the first {n} are used')
    return n


def frames_to_ns(n_frames, ps_per_frame=PS_PER_FRAME):
    """Time axis in ns: time_ns = frame * ps_per_frame / 1000."""
    return np.arange(n_frames) * ps_per_frame / 1000


def protomer_chains(nres, n_protomers=1, names='ABCDEFGH'):
    """
    Residue range of each protomer, numbered consecutively as in the dry topology (Amber drops chain IDs):
    protomer_chains(306, 2) -> [('A', 1, 306), ('B', 307, 612)]. nres = NRES of the system config.
    Ligand residues numbered after the protein do not shift these ranges.
    """
    return [(names[i], i * nres + 1, (i + 1) * nres) for i in range(n_protomers)]
