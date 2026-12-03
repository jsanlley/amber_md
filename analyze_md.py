#!/usr/bin/env python
"""
Plot the cpptraj data files of the MD stages (README "Workflow": process_<stage>.cpptraj).

Every stage's processing writes its data files to <stage>/dat (min, heat, equil, prod/N), and
equil/prod also to model/processed/{equil,prod}/{rmsd,rmsf}/dat. This script reads each dat/**/*.dat and
writes a plot with the same name to the matching plots/ folder (.png): one subplot per data
column, stacked, against the first column (Nstep, Time, Frame or Res).

    min        dat/minN_energy.dat                  EPtot, GMAX, RMS per minimization round
    heat       dat/<sys>_{rheat,heat}_temp.dat      TEMP
               dat/<sys>_{rheat,heat}_energy.dat    Etot, EPtot, EKtot
    equil      dat/<sys>_{requil,equil}_{temp,press,dens,energy}.dat
    prod       dat/<sys>_prodN_{temp,press,dens,energy}.dat
    processed  equil/rmsd/dat/<sys>_equil_rmsd.dat, prod/rmsd/dat/<sys>_rep<N>_prod_rmsd.dat
               (heavy-atom RMSD) -> rmsd/plots/
               equil/rmsf/dat/<sys>_equil_rmsf.dat, prod/rmsf/dat/<sys>_rep<N>_prod_rmsf.dat
               (backbone RMSF by residue) -> rmsf/plots/

Each run script calls it at the end, after the processing (run_min.sh, run_heat.sh,
run_equil.sh and run_prod.sh, these two also on processed/<stage>/rmsd and processed/<stage>/rmsf).
Needs numpy and matplotlib only (e.g. the python of amber/22).

Usage: analyze_md.py [--ylim KEY=MIN:MAX ...] [dir ...]
    dir      folder(s) holding dat/ (a stage folder or processed/<stage>/{rmsd,rmsf}; default: the current directory)
    --ylim   fixed y-axis range for one quantity, by its data set name (TEMP, PRESS, Density, Etot,
             EPtot, EKtot, GMAX, RMS, rmsd_heavy, rmsf), e.g. --ylim TEMP=300:320 --ylim rmsf=0:4;
             MIN or MAX may be left empty (PRESS=:500). Repeat it for several quantities; the
             others keep the automatic range. The run scripts pass PLOT_YLIM from the config.
"""

import argparse
import glob
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')  # no display: write the plots to files only
import matplotlib.pyplot as plt

# y-axis labels by the data set name cpptraj gives (<tag>_<set>, e.g. min1_EPtot, heat_TEMP)
units = {
    'EPtot': 'EPtot (kcal/mol)',
    'Etot': 'Etot (kcal/mol)',
    'EKtot': 'EKtot (kcal/mol)',
    'GMAX': 'GMAX (kcal/mol/Å)',
    'RMS': 'RMS gradient (kcal/mol/Å)',
    'TEMP': 'Temperature (K)',
    'PRESS': 'Pressure (bar)',
    'Density': 'Density (g/cc)',
    'VOLUME': 'Volume (Å³)',
    'rmsd_heavy': 'Heavy-atom RMSD (Å)',
    'rmsf': 'Backbone RMSF (Å)',
}

# x-axis labels by the first column of the data file
x_labels = {
    '#Nstep': 'Step',
    '#Time': 'Time (ps)',
    '#Frame': 'Frame',
    '#Res': 'Residue',
}


def read_dat(path):
    '''
    Read a cpptraj data file: a '#' header line with the column names, then numeric columns.
    Return the column names and the data as a 2D array (rows = records), or None if empty.
    '''
    with open(path) as f:
        header = f.readline().split()
    data = np.loadtxt(path, comments='#', ndmin=2)
    if data.size == 0:
        return header, None
    return header, data


def matches(name, key):
    '''
    True if a data set name is the quantity key, with or without its tag (min1_EPtot ~ EPtot).
    '''
    return name == key or name.endswith('_' + key)


def y_label(name):
    '''
    Axis label for a data set: the set name without its tag (min1_EPtot -> EPtot), with units.
    '''
    for key, label in units.items():
        if matches(name, key):
            return label
    return name


def parse_ylim(items):
    '''
    Parse --ylim KEY=MIN:MAX items into {KEY: (min or None, max or None)}.
    '''
    ylims = {}
    for item in items or []:
        try:
            key, limits = item.split('=', 1)
            low, high = limits.split(':', 1)
            ylims[key] = (float(low) if low else None, float(high) if high else None)
        except ValueError:
            sys.exit(f'--ylim expects KEY=MIN:MAX (e.g. TEMP=300:320), got: {item}')
    return ylims


def y_range(name, ylims):
    '''
    The fixed y range for a data set from --ylim, or None (automatic range).
    '''
    for key, limits in ylims.items():
        if matches(name, key):
            return limits
    return None


def plot_dat(path, plot_dir, ylims=None):
    '''
    Plot one data file: one subplot per data column against the first column, with the y range
    fixed for the quantities in ylims (parse_ylim). The plot is written to plot_dir as
    <name>.png. Return the plot path.
    '''
    header, data = read_dat(path)
    if data is None:
        print(f'skipped (no data): {path}')
        return None

    names = header[1:]
    n = len(names)
    fig, axes = plt.subplots(n, 1, figsize=(8, 2.5 * n + 0.5), sharex=True, squeeze=False)
    axes = axes.flatten()

    x = data[:, 0]
    for idx, name in enumerate(names):
        axes[idx].plot(x, data[:, idx + 1], color='black', linewidth=1)
        axes[idx].set_ylabel(y_label(name))
        axes[idx].grid(True, alpha=0.3)
        limits = y_range(name, ylims or {})
        if limits:
            axes[idx].set_ylim(*limits)  # None keeps that end automatic

    # Only show the x-axis label on the bottom subplot
    axes[-1].set_xlabel(x_labels.get(header[0], header[0].lstrip('#')))
    axes[0].set_title(os.path.basename(path))

    plt.tight_layout()
    name = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(plot_dir, name + '.png')
    plt.savefig(out, dpi=150)
    plt.close(fig)
    return out


def main():
    parser = argparse.ArgumentParser(description='Plot the dat/*.dat files of MD stages.')
    parser.add_argument('stage_dirs', nargs='*', default=['.'],
                        help='folder(s) holding dat/: a stage folder or processed/<stage>/{rmsd,rmsf} '
                             '(default: current directory)')
    parser.add_argument('--ylim', action='append', metavar='KEY=MIN:MAX',
                        help='fixed y range for one quantity (repeatable), e.g. TEMP=300:320')
    args = parser.parse_args()
    ylims = parse_ylim(args.ylim)

    status = 0
    for stage_dir in args.stage_dirs:
        dat_dir = os.path.join(stage_dir, 'dat')
        dat_files = sorted(glob.glob(os.path.join(dat_dir, '**', '*.dat'), recursive=True))
        if not dat_files:
            print(f'no dat/*.dat files in {stage_dir}', file=sys.stderr)
            status = 1
            continue
        for path in dat_files:
            # plots kept apart from the data files, in the same subfolder (dat/rmsd -> plots/rmsd)
            sub = os.path.relpath(os.path.dirname(path), dat_dir)
            plot_dir = os.path.normpath(os.path.join(stage_dir, 'plots', sub))
            os.makedirs(plot_dir, exist_ok=True)
            out = plot_dat(path, plot_dir, ylims)
            if out:
                print(f'plot written: {out}')
    return status


if __name__ == '__main__':
    sys.exit(main())
