"""
Plots of the traj_analysis results: RMSD, RMSF, correlated motions, distances, PCA and free energy.

Every function draws one figure and returns it (None when there is nothing to draw); nothing is saved here:
the notebook saves with fig.savefig(path, bbox_inches='tight', dpi=300). Systems are labelled
(ligand, state), and the multi-panel figures take their panels from the ligands and states given, so a
project that looks at other combinations gets the panels it needs. Colors are arguments: `colors` maps a
ligand to a color; comparisons against a reference system draw the reference in `reference_color`.

    from traj_analysis import plots
    fig = plots.rmsd_grid(rmsd_data, ligands, states)
    fig.savefig(out / 'rmsd_grid.png', bbox_inches='tight', dpi=300)

Ported from the plotting cells of the TRJ-01 notebook (same figure sizes, labels, limits and colors).
Needs numpy, scipy, matplotlib and seaborn.
"""

import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import gaussian_kde

from traj_analysis import pca
from traj_analysis.load import PS_PER_FRAME, frames_to_ns

CHAIN_COLORS = ['darkblue', 'skyblue']              # chain A, chain B
REPLICA_COLORS = ['darkblue', 'blue', 'skyblue']    # replicas 1-3 (more replicas: shades of blue)


def system_title(ligand, state):
    return f'{ligand.capitalize()} {state.capitalize()}'


def replica_colors(n):
    return REPLICA_COLORS[:n] if n <= len(REPLICA_COLORS) else list(plt.cm.Blues(np.linspace(0.4, 1, n)))


def chain_mean_key(d):
    """'mean' (mean of the chains) for a dimer's results, 'global' for a monomer's."""
    return 'mean' if 'mean' in d else 'global'


# ---- RMSD ----

def per_chain_rmsd(result, chains, ligand, state, ps_per_frame=PS_PER_FRAME):
    """Replica-mean RMSD of each chain against time, with the mean of the whole-protein RMSD (rmsd.get_per_rep_rmsd)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    mean = result['global'].mean()
    for (name, _, _), color in zip(chains, CHAIN_COLORS):
        chain_mean = np.mean(result[name], axis=0)
        ax.plot(frames_to_ns(len(chain_mean), ps_per_frame), chain_mean, label=f'chain {name}', color=color)
    ax.axhline(mean, color='black', linestyle='--', label=f'mean ({mean:.3f}Å) ')
    ax.set_title(f'{system_title(ligand, state)} per-chain RMSD')
    ax.set_ylabel('RMSD (Å)')
    ax.set_xlabel('Time (ns)')
    ax.legend()
    ax.set_ylim(0, 5)
    return fig


def per_replica_rmsd(rep_rmsd, ligand, state, ps_per_frame=PS_PER_FRAME):
    """RMSD of each replica against time, with the overall mean; rep_rmsd (replicas, frames)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    mean = rep_rmsd.mean()
    x = frames_to_ns(rep_rmsd.shape[1], ps_per_frame)
    for i, (rep, color) in enumerate(zip(rep_rmsd, replica_colors(len(rep_rmsd)))):
        ax.plot(x, rep, label=f'rep {i + 1}', color=color)
    ax.axhline(mean, color='black', linestyle='--', label=f'mean ({mean:.3f}Å) ')
    ax.set_title(f'{system_title(ligand, state)} per-replica RMSD')
    ax.set_ylabel('RMSD (Å)')
    ax.set_xlabel('Time (ns)')
    ax.legend()
    ax.set_ylim(0, 12)
    return fig


def pair_rmsd(reference_rmsd, rmsd, reference, ligand, state, color, reference_color='black', ps_per_frame=PS_PER_FRAME):
    """Replica-mean RMSD of a system against the reference system of the same state; arrays (replicas, frames)."""
    mean_reference, mean_ligand = np.mean(reference_rmsd, axis=0), np.mean(rmsd, axis=0)
    mean_rmsd = np.concatenate([mean_reference, mean_ligand], axis=0).mean()
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(frames_to_ns(len(mean_reference), ps_per_frame), mean_reference, label=reference.capitalize(), color=reference_color)
    ax.plot(frames_to_ns(len(mean_ligand), ps_per_frame), mean_ligand, label=ligand.capitalize(), color=color)
    ax.axhline(mean_rmsd, color='black', linestyle='--', label=f'mean ({mean_rmsd:.3f}Å) ')
    ax.set_title(f'{reference.capitalize()} vs. {system_title(ligand, state)} Mean RMSD')
    ax.set_ylabel('RMSD (Å)')
    ax.set_xlabel('Time (ns)')
    ax.legend()
    ax.set_ylim(0, 12)
    return fig


def rmsd_grid(rmsd_data, ligands, states, ps_per_frame=PS_PER_FRAME):
    """
    One row per state, one column per ligand: each replica and their mean (monomers: whole protein; dimers:
    mean of the chains). rmsd_data[(ligand, state)] = rmsd.get_per_rep_rmsd result. A ligand without that
    state leaves its panel empty.
    """
    fig, axs = plt.subplots(len(states), len(ligands), figsize=(7.5 * len(ligands), 5 * len(states)),
                            sharey=True, sharex=True, squeeze=False)
    fig.subplots_adjust(hspace=0.5)
    for row, state in enumerate(states):
        for col, ligand in enumerate(ligands):
            ax = axs[row, col]
            if (ligand, state) not in rmsd_data:
                ax.axis('off')
                continue
            d = rmsd_data[(ligand, state)]
            arr = d[chain_mean_key(d)]
            x = frames_to_ns(arr.shape[1], ps_per_frame)
            for i, rep in enumerate(arr):
                ax.plot(x, rep, label=f'Run {i + 1}')
            ax.plot(x, np.mean(arr, axis=0), label='mean', color='black')
            ax.set_title(f'{ligand} {state}'.capitalize(), fontsize=20)
            ax.set_xlabel('Time (ns)', fontsize=16)
            ax.set_ylabel('RMSD (Å)', fontsize=16)
            ax.tick_params(labelsize=12)
            ax.legend(loc='upper left', fontsize=14)
    axs[0, 0].set_ylim(0, 15)
    fig.set_dpi(300)
    return fig


def rmsd_per_chain_by_ligand(rmsd_data, ligands, state, ps_per_frame=PS_PER_FRAME, monomer='monomer'):
    """
    Monomer vs chain A vs chain B (replica means), one panel per ligand that has both its monomer and `state`.
    Returns None when no ligand has both.
    """
    ligands = [l for l in ligands if (l, monomer) in rmsd_data and (l, state) in rmsd_data]
    if not ligands:
        return None
    fig, axs = plt.subplots(1, len(ligands), figsize=(4.5 * len(ligands), 4), sharey=True, squeeze=False)
    for ax, ligand in zip(axs[0], ligands):
        m_rmsd, d = rmsd_data[(ligand, monomer)]['global'], rmsd_data[(ligand, state)]
        ax.plot(frames_to_ns(m_rmsd.shape[1], ps_per_frame), np.mean(m_rmsd, axis=0), label='monomer')
        for name in [k for k in d if k not in ('global', 'mean')]:
            ax.plot(frames_to_ns(d[name].shape[1], ps_per_frame), np.mean(d[name], axis=0), label=f'chain {name}')
        ax.set_title(ligand.capitalize())
        ax.set_xlabel('Time (ns)', fontsize=16)
        ax.set_ylabel('RMSD (Å)', fontsize=16)
        ax.legend(fontsize=14)
        ax.tick_params(labelsize=12)
    fig.suptitle(f'Monomer vs. {state} chains')
    axs[0, 0].set_ylim(0, 15)
    fig.set_dpi(300)
    return fig


# ---- RMSF ----

def per_chain_rmsf(result, chains, ligand, state):
    """Replica-mean RMSF of each chain by residue (rmsf.get_per_rep_rmsf)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for (name, _, _), color in zip(chains, CHAIN_COLORS):
        chain_mean = np.mean(result[name], axis=0)
        ax.plot(np.arange(1, len(chain_mean) + 1), chain_mean, label=f'chain {name}', color=color)
    ax.set_title(f'{system_title(ligand, state)} per-chain RMSF')
    ax.set_ylabel('RMSF (Å)')
    ax.set_xlabel('Residue')
    ax.legend()
    ax.set_ylim(0, 5)
    return fig


def pair_rmsf(reference_mean, mean, reference_label, ligand, state, color, reference_color='black', ratio=False):
    """
    Replica-mean RMSF of a system and of the reference by residue, or (ratio=True) their ratio
    mean / reference_mean with a line at 1 (< 1: stabilized, > 1: destabilized).
    """
    residues = np.arange(1, len(mean) + 1)
    fig, ax = plt.subplots(figsize=(10, 5))
    if ratio:
        ax.plot(residues, mean / reference_mean, label=f'{ligand.capitalize()}/{reference_label}', color=color)
        ax.axhline(1, color='grey', linestyle='--')
        ax.set_ylim(0, 2)
    else:
        ax.plot(residues, reference_mean, label=reference_label, color=reference_color)
        ax.plot(residues, mean, label=ligand.capitalize(), color=color)
        ax.set_ylim(0, 5)
    ax.set_title(f'{reference_label} vs. {system_title(ligand, state)} Mean RMSF' + (' ratio' if ratio else ''))
    ax.set_ylabel('RMSF ratio' if ratio else 'RMSF (Å)')
    ax.set_xlabel('Residues')
    ax.legend()
    return fig


def rmsf_overlay(curves, colors, state):
    """Several systems of one state on one plot: curves = {label: replica-mean RMSF by residue}, colors = {label: color}."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for label, values in curves.items():
        ax.plot(np.arange(1, len(values) + 1), values, label=label, color=colors[label])
    ax.set_title(f'Per-residue RMSF, {state}')
    ax.set_xlabel('Residue')
    ax.set_ylabel('RMSF (Å)')
    ax.set_ylim(0, 5)
    ax.legend()
    return fig


# ---- correlated motions ----

def correl_mat(data, chains, ligand, state):
    """Heatmap of a residue correlation matrix (e.g. WISP's corr_md.dat): the whole matrix for one protomer, one panel per chain for a dimer."""
    if len(chains) == 1:
        fig, ax = plt.subplots(figsize=(10, 8))
        sns.heatmap(data, cmap='bwr_r', ax=ax)
        ax.set_title(f'{system_title(ligand, state)} Correlated Motion')
        ax.set_ylabel('Residues')
        ax.set_xlabel('Residues')
        return fig
    fig, axs = plt.subplots(1, len(chains), figsize=(5 * len(chains), 4))
    for ax, (name, first, last) in zip(axs, chains):
        sns.heatmap(data[first - 1:last, first - 1:last], cmap='bwr_r', ax=ax)
        ax.set_title(f'Chain {name}')
        ax.set_xlabel('Residues')
    axs[0].set_ylabel('Residues')
    fig.suptitle(f'{system_title(ligand, state)} Correlated Motion', fontsize=16, y=1.05)
    return fig


# ---- distances ----

def distance_comparisons(dist_by_ligand, colors, reference, reference_color='black'):
    """
    Comparison types for one pair and state: [(name, {ligand: array}, {ligand: color}), ...].
    'all_ligands': every ligand in its color; '<reference>_vs_<ligand>': the reference (reference_color) against one ligand.
    """
    comparisons = [('all_ligands', dist_by_ligand, colors)]
    if reference in dist_by_ligand:
        for ligand, arr in dist_by_ligand.items():
            if ligand != reference:
                comparisons.append((f'{reference}_vs_{ligand}', {reference: dist_by_ligand[reference], ligand: arr},
                                    {reference: reference_color, ligand: colors[ligand]}))
    return comparisons


def distance_timeseries(dist_by_ligand, colors, state, label, comparison, ps_per_frame=PS_PER_FRAME):
    """Replica-mean distance against time, one line per system; distance axis 0-20 Å."""
    fig, ax = plt.subplots(figsize=(10, 4))
    for ligand, arr in dist_by_ligand.items():
        ax.plot(frames_to_ns(arr.shape[1], ps_per_frame), arr.mean(axis=0), label=ligand, color=colors[ligand])
    ax.set_title(f'{label} ({state}), {comparison.replace("_", " ")}')
    ax.set_xlabel('Time (ns)')
    ax.set_ylabel('Distance (Å)')
    ax.set_ylim(0, 20)
    ax.legend()
    return fig


def distance_distribution(dist_by_ligand, colors, state, label, comparison, bandwidth=0.25):
    """
    Probability density of the distance over all replicas and frames: gaussian KDE (bandwidth factor 0.25),
    line plus shaded area; the x axis reaches the largest distance (at least 20 Å).
    """
    data = {ligand: np.asarray(arr).ravel() for ligand, arr in dist_by_ligand.items()}
    xmax = max(20, max(d.max() for d in data.values()))
    xs = np.linspace(0, xmax, 300)
    fig, ax = plt.subplots(figsize=(8, 5))
    for ligand, values in data.items():
        density = gaussian_kde(values, bw_method=bandwidth)(xs)
        ax.plot(xs, density, label=ligand, linewidth=2.5, alpha=0.9, color=colors[ligand])
        ax.fill_between(xs, 0, density, color=colors[ligand], alpha=0.2)
    ax.set_title(f'{label} ({state}), {comparison.replace("_", " ")}')
    ax.set_xlabel('Distance (Å)')
    ax.set_ylabel('Probability density')
    ax.set_xlim(0, xmax)
    ax.grid(axis='y', linestyle='--', alpha=0.5)
    ax.legend()
    return fig


# ---- PCA ----

def pca_scatter(panels, suptitle):
    """PC0 vs PC1, one panel per (title, projections), colored by frame (replicas chained)."""
    fig, axs = plt.subplots(1, len(panels), figsize=(5 * len(panels), 4), squeeze=False, sharex=True, sharey=True)
    for ax, (title, space) in zip(axs[0], panels):
        sc = ax.scatter(space[:, 0], space[:, 1], c=np.arange(len(space)), s=2, cmap='viridis')
        ax.set_title(title)
        ax.set_xlabel('PC0')
    axs[0, 0].set_ylabel('PC1')
    fig.colorbar(sc, ax=axs, label='frame (chained replicas)')
    fig.suptitle(suptitle)
    return fig


def pca_free_energy(panels, suptitle, T=310, gridsize=50):
    """
    Free energy on the PC0-PC1 plane (pca.free_energy, kcal/mol) with density contours, one panel per
    (title, projections). Returns (fig, [(centers, F) per panel]) so the notebook can save the maps.
    """
    fig, axs = plt.subplots(1, len(panels), figsize=(5 * len(panels), 4), squeeze=False, sharex=True, sharey=True)
    maps = []
    for ax, (title, space) in zip(axs[0], panels):
        centers, F, im = pca.free_energy(space, T=T, gridsize=gridsize, ax=ax)
        maps.append((centers, F))
        sns.kdeplot(x=space[:, 0], y=space[:, 1], color='k', common_norm=True, ax=ax)
        ax.set_title(title)
        ax.set_xlabel('PC0')
    axs[0, 0].set_ylabel('PC1')
    fig.colorbar(im, ax=axs, label='F (kcal/mol)')
    fig.suptitle(suptitle)
    return fig, maps
