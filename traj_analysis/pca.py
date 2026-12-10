"""
Principal component analysis of residue regions (CA atoms) over the chained replicas, and the free energy on
the PC0-PC1 plane.

    from traj_analysis import load, pca
    u = load.make_combined_universe(*load.amber_md_paths(model_dir))   # replicas chained, already aligned
    regions = {'backbone': [(1, 306)], 'domain3': [(201, 306)], 'interface': [(1, 14), (109, 172), (290, 306)]}
    offset = 306                                                        # chain B: ranges shifted by NRES
    spaces = pca.calc_pca(u, {r: pca.region_selection(ranges, offset) for r, ranges in regions.items()})
    centers, F, _ = pca.free_energy(spaces['backbone'])                 # kcal/mol at 310 K

Regions are lists of (first, last) residue ranges in one protomer's numbering; each region is its own PCA
(regions are never combined). A dictionary of named loops ({'lid': [39, 55], ...}) becomes ranges with
selection_dict_to_ranges. PCA is fitted per Universe, so PC axes are not comparable between systems.

Ported from the TRJ-01 notebook (merge_ranges, selection_dict_to_ranges, region_selection, region_label,
calc_pca, and the free-energy hexbin from the mutant pca.ipynb, cell 13); the notebook read the ranges from
MPro dictionaries, here they are arguments.
Needs MDAnalysis, numpy, scipy and matplotlib (the free energy is binned by matplotlib's hexbin, as in the notebook).
"""

import numpy as np
import scipy.constants as sp_const
import matplotlib.pyplot as plt
from MDAnalysis.analysis import pca


def merge_ranges(ranges):
    """Merge overlapping or adjacent (start, stop) ranges: [(110, 131), (131, 146)] -> [(110, 146)]."""
    merged = []
    for a, b in sorted(tuple(r) for r in ranges):
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [tuple(r) for r in merged]


def selection_dict_to_ranges(selection_dict):
    """
    Ranges of one dictionary of named regions. A value with two numbers is a (start, stop) range; a longer
    value is a list of single residues. The dictionary's own entries are merged.
    """
    ranges = []
    for values in selection_dict.values():
        ranges += [tuple(values)] if len(values) == 2 else [(r, r) for r in values]
    return merge_ranges(ranges)


def region_selection(ranges, offset=0, atoms='name CA'):
    """
    'resid <a>-<b> ... and name CA' for ranges shifted by offset (chain B: offset = NRES).
    By residue number, like the RMSD and RMSF selections, so a covalent residue inside the chain (NRM, which
    MDAnalysis does not count as protein) is part of its region; the TRJ-01 notebook prefixed 'protein and',
    which left the NRM CA out of every PCA of a nirm system.
    """
    resids = ' '.join(f'{a + offset}-{b + offset}' for a, b in ranges)
    return f'resid {resids} and {atoms}'


def region_label(title, ranges):
    """'Domain III (res 201-306)': a title with the ranges, for plot titles."""
    return f'{title} (res ' + ', '.join(f'{a}-{b}' for a, b in ranges) + ')'


def calc_pca(u, sel_dict, variance=0.95):
    """
    PCA of each selection of sel_dict ({name: selection}) over the whole trajectory of u (MDAnalysis PCA,
    coordinates used as they are: the processed trajectories are already aligned).
    Keeps the number of components that explains `variance` of the motion (at least 2, for PC0 vs PC1).
    Returns {name: projections (frames, components)}.
    """
    # create dictionary to store pca results per selection
    pca_dict = {}

    # iterate over selections and calculate pca for each, appending to dictionary
    for key, selection in sel_dict.items():
        print(key, selection)
        PSF_pca = pca.PCA(u, select=selection)
        PSF_pca.run()
        # +1: the index of the first value above `variance` is one less than the number of components
        n_pcs = max(int(np.where(PSF_pca.cumulated_variance > variance)[0][0]) + 1, 2)
        atomgroup = u.select_atoms(selection)
        pca_space = PSF_pca.transform(atomgroup, n_components=n_pcs)

        pca_dict[key] = pca_space

    return pca_dict


def free_energy(space, T=310, gridsize=50, ax=None, cmap='hsv'):
    """
    Free energy on the PC0-PC1 plane, F = -kT ln(N/N_tot) in kcal/mol, on matplotlib's hexagonal bins.

    space    : projections (frames, components); columns 0 and 1 are used
    T        : temperature in K
    gridsize : hexagonal bins across the x axis
    ax       : axes to draw on; None = compute on a figure that is closed again (nothing shown)
    Returns (bin centers (bins, 2), F (bins,), the hexbin collection, for a colorbar).
    The colour scale runs from 0 to the F of a bin holding a single frame.
    """
    tot = len(space)
    count = [1] * tot

    def reduce_C_function(x):
        return -sp_const.k * T * sp_const.Avogadro * np.log(np.sum(x) / tot) / 4.184 / 1000   # kcal/mol

    vmax = -sp_const.k * T * sp_const.Avogadro * np.log(1 / tot) / 4.184 / 1000   # a bin with one frame
    own_figure = ax is None
    if own_figure:
        fig, ax = plt.subplots()
    im = ax.hexbin(space[:, 0], space[:, 1], C=count, reduce_C_function=reduce_C_function,
                   mincnt=1, gridsize=gridsize, cmap=cmap, vmin=0, vmax=vmax)
    centers, F = np.asarray(im.get_offsets()), np.asarray(im.get_array())
    if own_figure:
        plt.close(fig)
    return centers, F, im
