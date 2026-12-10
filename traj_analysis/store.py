"""
Reuse of saved results: an analysis' arrays are loaded when they are already on disk, and computed (then saved)
only when they are not, so that rerunning a notebook does not recompute the same thing over and over.

Saved results are matched by FILE NAME ONLY. A parameter that is not part of a file name (fit or atom selections,
region ranges, NRES, PS_PER_FRAME, ...) is not seen: after changing one, name that analysis in `recompute`.

Every array computed here gets a line in <out_dir>/provenance.tsv (file, analysis, system, date, amber_md version),
so each result keeps the version that produced it even when later runs only reuse it.
"""

import datetime
import os
import subprocess

import numpy as np

AMBER_MD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the amber_md repository
PROVENANCE = 'provenance.tsv'

_log = []   # (analysis, label, status) of every call since the last reset_log(), for versions.txt


def amber_md_version():
    """Short commit of the amber_md repository, with -dirty when it has uncommitted changes ('unknown' without git)."""
    try:
        commit = subprocess.run(['git', '-C', AMBER_MD, 'rev-parse', '--short', 'HEAD'],
                                capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(['git', '-C', AMBER_MD, 'status', '--porcelain', '--untracked-files=no'],
                               capture_output=True, text=True, check=True).stdout.strip()
        return commit + ('-dirty' if dirty else '')
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def wants_recompute(analysis, recompute):
    """True when `recompute` is True (everything) or names this analysis."""
    return recompute is True or analysis in (recompute or ())


def find_saved(files, out_dir, reuse_from=()):
    """The first folder (out_dir, then each reuse_from folder) that holds every file of `files`; None if none does."""
    for folder in [out_dir, *reuse_from]:
        if all(os.path.exists(os.path.join(folder, rel)) for rel in files.values()):
            return folder
    return None


def _write_provenance(out_dir, files, analysis, label):
    path = os.path.join(out_dir, PROVENANCE)
    new = not os.path.exists(path)
    stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    version = amber_md_version()
    with open(path, 'a') as handle:
        if new:
            handle.write('file\tanalysis\tsystem\tdate\tamber_md\n')
        for rel in files.values():
            handle.write(f'{rel}\t{analysis}\t{label}\t{stamp}\t{version}\n')


def load_or_compute(analysis, files, compute, out_dir, reuse_from=(), recompute=(), label=''):
    """
    The arrays of one analysis of one system, reused from disk when possible.

    analysis   : name used by `recompute` (e.g. 'rmsd', 'rmsf', 'distances', 'pca')
    files      : {key: path relative to out_dir} of every array this call returns
    compute    : function with no arguments returning {key: array} (at least the keys of `files`)
    out_dir    : the persistent results folder; computed arrays are saved here
    reuse_from : further read-only folders searched after out_dir (e.g. promoted results under data/);
                 reused files are read in place, not copied
    recompute  : list of analyses to compute even when saved, or True for every analysis
    label      : system label, for the printout and provenance.tsv

    Returns {key: array} with the keys of `files`. A set that is only partly on disk is computed again as a whole.
    """
    folder = None if wants_recompute(analysis, recompute) else find_saved(files, out_dir, reuse_from)
    if folder is not None:
        result = {key: np.load(os.path.join(folder, rel)) for key, rel in files.items()}
        same = os.path.abspath(folder) == os.path.abspath(out_dir)
        status = 'reused' if same else f'reused from {folder}'
    else:
        computed = compute()
        missing = [key for key in files if key not in computed]
        if missing:
            raise KeyError(f'{analysis} {label}: compute() returned no {missing}')
        result = {key: computed[key] for key in files}
        for key, rel in files.items():
            path = os.path.join(out_dir, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            np.save(path, result[key])
        _write_provenance(out_dir, files, analysis, label)
        status = 'computed'
    print(f'{analysis:<10} {label:<22} {status} ({len(files)} files)')
    _log.append((analysis, label, status))
    return result


def reset_log():
    """Forget the calls recorded so far (the notebook calls this at the start of a run)."""
    _log.clear()


def summary():
    """Lines 'analysis  system  status' of every call since the last reset_log(), for versions.txt."""
    return [f'{analysis}\t{label}\t{status}' for analysis, label, status in _log]
