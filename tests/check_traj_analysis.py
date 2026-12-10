#!/usr/bin/env python
"""
Check the traj_analysis modules against the TRJ-01 trajectory-analysis notebook they were ported from:
one check per piece, PASS/FAIL per system: load, rmsd, rmsf, distances, pca (PCA projections and free energy). From rmsd on, a piece compares with the notebook's saved arrays (--baseline).
The store piece (reuse of saved results) needs no data: it runs once, on synthetic arrays in the temporary folder.

Usage: check_traj_analysis.py <data_dir> [--baseline DIR] [--systems SYS,...] [--only PIECE,...] [--template-out DIR]
  data_dir    trajectories in the notebook's layout: <data_dir>/<ligand folder>/<system>/ holding
              <system>_dry.prmtop and <system>_prod_aligned_dry_{1,2,3}.nc
  --baseline  the notebook's output folder (OUT) from a run on the same systems (needed from the rmsd check on)
  --systems   <ligand folder>/<system>, comma separated (default: the MPro test set below)
  --template-out  output folder (OUT) of the template notebook traj_analysis/trajectory_analysis.ipynb run on the same
              systems: every array and pdb it wrote is compared with the baseline file of the same name
              (with --only template, nothing else runs)
  --only      run these pieces only (default: all): load, rmsd, rmsf, distances, pca, store (rmsd to pca need --baseline;
              the rmsf ratios combine systems, e.g. nirm dimer / apo dimer, so give all the systems they need)
Exit status: 0 = all PASS, 1 = a FAIL, 2 = bad arguments

The load check does not need the baseline: it builds a temporary model folder with the amber_md layout
(processed/<system>_dry.prmtop, processed/prod/trajectories/<system>_rep<N>_prod_aligned_dry.nc) as symlinks
to the given trajectories, finds them with load.amber_md_paths, and compares what load returns with the
notebook's own loading (one Universe per replica, reference = frame 0 of replica 1). Nothing is written
outside the temporary folder.

Run with the Python of the analysis environment (MDAnalysis, numpy), e.g.
    ~/conda/envs/mpro-legacy/bin/python tests/check_traj_analysis.py <project>/data/md
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import MDAnalysis as mda

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from traj_analysis import load, rmsd, rmsf, distances, pca, store  # noqa: E402

DEFAULT_SYSTEMS = ['mpro_apo/mpro_apo_monomer', 'mpro_apo/mpro_apo_dimer', 'mpro_nirm/mpro_nirm_dimer']
N_REPLICAS = 3
NRES = 306          # residues per protomer of the test systems
PAIRS = [(41, 145), (129, 290), (166, 1, True), (4, 290, True)]   # the notebook's PAIRS (INTERCHAIN = False)
LETTERS = {'NRM': 'C'}   # covalent Cys145 + nirmatrelvir, labelled C145 as in the notebook
# the notebook's default PCA_REGIONS and their ranges (active_site_loops: utils.selections, merged by selection_dict_to_ranges)
PCA_RANGES = {'backbone': [(1, 306)], 'domain3': [(201, 306)],
              'active_site_loops': [(1, 20), (39, 55), (110, 200), (290, 306)],
              'interface': [(1, 14), (109, 172), (290, 306)]}

results = []        # (status, piece, system, message)
rmsf_store = {}     # baseline prefix -> (ref, replica means, chains), for the cross-system RMSF checks


def report(ok, piece, system, message):
    status = 'PASS' if ok else 'FAIL'
    results.append((status, piece, system, message))
    print(f'{status}  {piece:<6} {system:<28} {message}')


def notebook_paths(system_dir):
    """The notebook's replica_paths (cell 5) without its project-specific replica-1 override."""
    name = system_dir.name
    top = system_dir / f'{name}_dry.prmtop'
    reps = [system_dir / f'{name}_prod_aligned_dry_{r}.nc' for r in range(1, N_REPLICAS + 1)]
    return str(top), [str(r) for r in reps]


def amber_md_tree(tmp, name, top, reps, rep_numbers=None):
    """A model folder with the amber_md processed/ layout, made of symlinks to top and reps."""
    model = Path(tmp) / f'{name}_model' / 'md'
    traj_dir = model / 'processed' / 'prod' / 'trajectories'
    traj_dir.mkdir(parents=True)
    os.symlink(os.path.abspath(top), model / 'processed' / f'{name}_dry.prmtop')   # absolute: data_dir may be given relative
    for n, rep in zip(rep_numbers or range(1, len(reps) + 1), reps):
        os.symlink(os.path.abspath(rep), traj_dir / f'{name}_rep{n}_prod_aligned_dry.nc')
    return model


def check_load(system_dir, tmp, baseline):
    """load.py against the notebook's loading, through an amber_md-layout folder."""
    name = system_dir.name
    nb_top, nb_reps = notebook_paths(system_dir)

    # amber_md_paths finds the same files, in replica order, with the system taken from the prmtop name
    model = amber_md_tree(tmp, name, nb_top, nb_reps)
    top, reps = load.amber_md_paths(model)
    same_files = (os.path.realpath(top) == os.path.realpath(nb_top)
                  and [os.path.realpath(r) for r in reps] == [os.path.realpath(r) for r in nb_reps])
    report(same_files, 'load', name, f'amber_md_paths -> {len(reps)} replicas, same files as the notebook')

    # replicas numbered 1, 2, 10 come back in that order (numeric, not alphabetical)
    order_model = amber_md_tree(tmp, f'{name}_order', nb_top, [nb_reps[0], nb_reps[1], nb_reps[2]], [1, 2, 10])
    _, order_reps = load.amber_md_paths(order_model, system=f'{name}_order')
    order = [Path(r).name.split('_rep')[1].split('_')[0] for r in order_reps]
    report(order == ['1', '2', '10'], 'load', name, f'replica order {order}')

    # make_universe equals the notebook's universes: atoms, frames, coordinates of the first and last frames
    ref, rep_list = load.make_universe(top, reps)
    nb_ref = mda.Universe(nb_top, nb_reps[0])
    nb_list = [mda.Universe(nb_top, r) for r in nb_reps]
    ok, notes = True, []
    for i, (rep, nb_rep) in enumerate(zip(rep_list, nb_list), start=1):
        if rep.atoms.n_atoms != nb_rep.atoms.n_atoms or len(rep.trajectory) != len(nb_rep.trajectory):
            ok = False
            notes.append(f'rep {i}: atoms/frames differ')
            continue
        for frame in (0, len(rep.trajectory) - 1):
            rep.trajectory[frame]
            nb_rep.trajectory[frame]
            if not np.array_equal(rep.atoms.positions, nb_rep.atoms.positions):
                ok = False
                notes.append(f'rep {i} frame {frame}: coordinates differ')
    ref.trajectory[0]
    nb_ref.trajectory[0]
    ok = ok and np.array_equal(ref.atoms.positions, nb_ref.atoms.positions)
    frames = [len(rep.trajectory) for rep in rep_list]
    report(ok, 'load', name, f'make_universe: {rep_list[0].atoms.n_atoms} atoms, frames {frames}; ' + ('; '.join(notes) or 'first/last frames identical'))

    # make_combined_universe chains the replicas; common_frames is the shortest replica
    combined = load.make_combined_universe(top, reps)
    report(len(combined.trajectory) == sum(frames), 'load', name, f'make_combined_universe: {len(combined.trajectory)} frames')
    report(load.common_frames(rep_list, name) == min(frames), 'load', name, f'common_frames: {min(frames)}')

    # frames_to_ns as the notebook (PS_PER_FRAME = 1000)
    report(np.array_equal(load.frames_to_ns(frames[0]), np.arange(frames[0]) * 1000 / 1000), 'load', name,
           f'frames_to_ns: 0 .. {load.frames_to_ns(frames[0])[-1]:g} ns')

    # protomer_chains reproduces resid 1-306 / 307-612 (dimers) and 1-306 (monomers): 306 CA atoms per chain
    n_protomers = 1 if name.endswith('monomer') else 2
    chains = load.protomer_chains(NRES, n_protomers)
    expected = [('A', 1, 306)] if n_protomers == 1 else [('A', 1, 306), ('B', 307, 612)]
    n_ca = [len(ref.select_atoms(f'resid {first}-{last} and name CA')) for _, first, last in chains]
    report(chains == expected and n_ca == [NRES] * n_protomers, 'load', name, f'protomer_chains {chains}: CA per chain {n_ca}')


def baseline_prefix(system_dir):
    """File name prefix of a system in the notebook's output: mpro_apo_dimer -> apo_dimer."""
    name = system_dir.name
    return name[len('mpro_'):] if name.startswith('mpro_') else name


RMSF_ATOL = 1e-4    # Å; rmsf.py aligns once instead of the notebook's repeated fits: chains (and ratios) within this
# Å; RMSD, distances and whole-protein RMSF against the notebook baseline. The notebook computed them on coordinates its
# RMSF step had already rotated in memory (distances always follow it; RMSD/RMSF when the kernel held aligned replicas),
# so the baseline carries float32 rounding of ~1e-6 Å that the modules, working on unrotated coordinates, do not.
BASELINE_ATOL = 1e-5

def compare_npy(piece, system, path, array, atol=None):
    """PASS when array equals the saved baseline array exactly, or (atol given) within atol; the largest difference is reported."""
    if not path.exists():
        report(False, piece, system, f'baseline missing: {path.name}')
        return
    saved = np.load(path)
    if saved.shape == array.shape and np.array_equal(saved, array):
        report(True, piece, system, f'{path.name} {array.shape} identical')
    elif atol is not None and saved.shape == array.shape and np.allclose(saved, array, rtol=0, atol=atol):
        report(True, piece, system, f'{path.name} {array.shape} within {atol:g}: max |difference| {np.abs(saved - array).max():.3g}')
    elif saved.shape != array.shape:
        report(False, piece, system, f'{path.name}: shape {array.shape}, baseline {saved.shape}')
    else:
        report(False, piece, system, f'{path.name}: max |difference| {np.abs(saved - array).max():.3g}')


def check_rmsd(system_dir, tmp, baseline):
    """rmsd.get_per_rep_rmsd against the notebook's rmsd/*.npy (backbone fit, CA RMSD; whole protein, chains, A/B mean)."""
    if baseline is None:
        report(False, 'rmsd', system_dir.name, 'needs --baseline')
        return
    name, prefix = system_dir.name, baseline_prefix(system_dir)
    ref, rep_list = load.make_universe(*notebook_paths(system_dir))
    n_protomers = 1 if name.endswith('monomer') else 2
    result = rmsd.get_per_rep_rmsd(rep_list, ref, load.protomer_chains(NRES, n_protomers), label=name)
    # notebook file names: <prefix>_global_rmsd_global.npy, and for dimers _chain_a/_chain_b/_chain_mean_rmsd.npy
    files = {'global': f'{prefix}_global_rmsd_global.npy'}
    if n_protomers > 1:
        files.update({'A': f'{prefix}_chain_a_rmsd.npy', 'B': f'{prefix}_chain_b_rmsd.npy', 'mean': f'{prefix}_chain_mean_rmsd.npy'})
    if sorted(result) != sorted(files):
        report(False, 'rmsd', name, f'keys {sorted(result)}, expected {sorted(files)}')
    for key, file_name in files.items():
        if key in result:
            compare_npy('rmsd', name, Path(baseline) / 'rmsd' / file_name, result[key], atol=BASELINE_ATOL)


def compare_text(piece, system, path, new_path, bfactor_atol=None):
    """
    PASS when the written file equals the saved baseline file, line by line. With bfactor_atol, pdb lines that
    differ only in the B-factor column (columns 61-66, two decimals) pass when the values differ by at most bfactor_atol.
    """
    if not path.exists():
        report(False, piece, system, f'baseline missing: {path.name}')
        return
    saved, new = path.read_text().splitlines(), Path(new_path).read_text().splitlines()
    differing = [(a, b) for a, b in zip(saved, new) if a != b]
    n_bad = abs(len(saved) - len(new))
    for a, b in differing:
        same_rest = a[:60] == b[:60] and a[66:] == b[66:]
        if not (bfactor_atol is not None and same_rest and abs(float(a[60:66]) - float(b[60:66])) <= bfactor_atol + 1e-9):
            n_bad += 1
    if n_bad:
        report(False, piece, system, f'{path.name}: {n_bad} lines differ')
    elif differing:
        report(True, piece, system, f'{path.name}: {len(differing)} B-factors differ by the last digit, rest identical')
    else:
        report(True, piece, system, f'{path.name}: identical')


def chain_pdb_as_legacy(pdb, out_dir, nres=NRES):
    """
    A pdb written with chains (chain IDs, numbers within each chain, TER records) turned back into the notebook's
    layout (chain X, topology numbering, no TER), written to out_dir/<name>.legacy.pdb, so compare_text can compare it
    with the baseline. Also returns what the per-chain file holds: {chain: TER count after it}, and the lines of
    NRM residues (to show NRM 145 of chain B where the topology has 451).
    """
    pdb = Path(pdb)
    lines, out, ters, nrm = pdb.read_text().splitlines(), [], {}, []
    for line in lines:
        if line == 'TER':
            ters[last_chain] = ters.get(last_chain, 0) + 1
            continue
        if line.startswith(('ATOM', 'HETATM')):
            last_chain = line[21]
            if line[17:20] == 'NRM' and line[12:16].strip() == 'CA':
                nrm.append(f'NRM {line[21]} {int(line[22:26])}')
            number = int(line[22:26]) + (ord(line[21]) - ord('A')) * nres
            line = f'{line[:21]}X{number:4d}{line[26:]}'
        out.append(line)
    legacy = Path(out_dir) / f'{pdb.stem}.legacy.pdb'
    legacy.write_text('\n'.join(out) + '\n')
    return legacy, ters, nrm


def check_rmsf(system_dir, tmp, baseline):
    """rmsf.get_per_rep_rmsf against the notebook's rmsf/*.npy, and the replica-mean B-factor pdb."""
    if baseline is None:
        report(False, 'rmsf', system_dir.name, 'needs --baseline')
        return
    name, prefix = system_dir.name, baseline_prefix(system_dir)
    ref, rep_list = load.make_universe(*notebook_paths(system_dir))
    chains = load.protomer_chains(NRES, 1 if name.endswith('monomer') else 2)
    result = rmsf.get_per_rep_rmsf(rep_list, ref, chains)
    # notebook file names: <prefix>_global_rmsf.npy, and for dimers _chain_a/_chain_b_rmsf.npy
    files = {'global': f'{prefix}_global_rmsf.npy'}
    if len(chains) > 1:
        files.update({'A': f'{prefix}_chain_a_rmsf.npy', 'B': f'{prefix}_chain_b_rmsf.npy'})
    if sorted(result) != sorted(files):
        report(False, 'rmsf', name, f'keys {sorted(result)}, expected {sorted(files)}')
    for key, file_name in files.items():
        if key in result:   # 'global' within BASELINE_ATOL; the chains are measured after fewer fits than in the notebook
            compare_npy('rmsf', name, Path(baseline) / 'rmsf' / file_name, result[key], atol=BASELINE_ATOL if key == 'global' else RMSF_ATOL)

    # B-factor pdb of the replica mean (dimers: chain A then chain B), as the notebook writes it
    mean = rmsf.replica_mean(result, chains)
    values = mean['global'] if len(chains) == 1 else np.concatenate([mean[c] for c, _, _ in chains])
    pdb = Path(tmp) / f'{prefix}_rmsf_bfactor.pdb'
    rmsf.save_rmsf_pdb(ref, str(pdb), values, extra_sel='resname NRM', chains=chains)
    legacy, ters, nrm = chain_pdb_as_legacy(pdb, tmp)
    names = [c for c, _, _ in chains]
    report(sorted(ters) == names and all(n == 1 for n in ters.values()), 'rmsf', name,
           f'pdb chains {names}, one TER after each: {ters}' + (f'; {", ".join(nrm)}' if nrm else ''))
    compare_text('rmsf', name, Path(baseline) / 'rmsf' / 'bfactor_pdb' / pdb.name, legacy, bfactor_atol=0.01)
    rmsf_store[prefix] = (ref, mean, chains)


def check_rmsf_ratios(tmp, baseline):
    """
    The notebook's RMSF ratios (cell 24) for the systems checked: dimer/monomer of the same ligand, bound/apo
    monomer, bound/apo dimer chain by chain (and its B-factor pdb). dimer_asym ratios need the ligand chain,
    which the project decides, so they are not checked here.
    """
    if baseline is None:
        return
    ratio_dir = Path(baseline) / 'rmsf' / 'ratios'
    computed = {}
    for prefix, (ref, mean, chains) in rmsf_store.items():
        ligand, state = prefix.split('_', 1)
        mono, apo_mono, apo_dim = rmsf_store.get(f'{ligand}_monomer'), rmsf_store.get('apo_monomer'), rmsf_store.get('apo_dimer')
        if state == 'monomer' and ligand != 'apo' and apo_mono:
            computed[f'{prefix}_bound_apo'] = (ref, mean['global'] / apo_mono[1]['global'])
        if state == 'dimer':
            if mono:
                computed[f'{prefix}_dimer_monomer'] = (ref, rmsf.chain_ratio(mean['A'], mean['B'], mono[1]['global'], mono[1]['global']))
            if ligand != 'apo' and apo_dim:
                computed[f'{prefix}_bound_apo'] = (ref, rmsf.chain_ratio(mean['A'], mean['B'], apo_dim[1]['A'], apo_dim[1]['B']))
    chains = load.protomer_chains(NRES, 2)
    for key, (ref, arr) in computed.items():
        compare_npy('ratio', key, ratio_dir / f'{key}_rmsf_ratio.npy', arr, atol=RMSF_ATOL)
        if key.endswith('dimer_bound_apo'):
            pdb = Path(tmp) / f'{key}_ratio_bfactor.pdb'
            rmsf.save_rmsf_pdb(ref, str(pdb), np.concatenate([arr[:, 0], arr[:, 1]]), extra_sel='resname NRM', chains=chains)
            legacy, _, _ = chain_pdb_as_legacy(pdb, tmp)
            compare_text('ratio', key, Path(baseline) / 'rmsf' / 'bfactor_pdb' / pdb.name, legacy, bfactor_atol=0.01)
    not_checked = sorted(f.name for f in ratio_dir.glob('*_rmsf_ratio.npy') if f.name[:-len('_rmsf_ratio.npy')] not in computed)
    if not_checked:
        print(f'      (baseline ratios not checked: {", ".join(not_checked)})')


def check_distances(system_dir, tmp, baseline):
    """distances.get_distances against the notebook's distances/<label>/<prefix>_<label>.npy: same labels, arrays within BASELINE_ATOL."""
    if baseline is None:
        report(False, 'dist', system_dir.name, 'needs --baseline')
        return
    name, prefix = system_dir.name, baseline_prefix(system_dir)
    ref, rep_list = load.make_universe(*notebook_paths(system_dir))
    chains = load.protomer_chains(NRES, 1 if name.endswith('monomer') else 2)
    dist = distances.get_distances(rep_list, PAIRS, chains, names=LETTERS, label=name)
    dist_dir = Path(baseline) / 'distances'
    expected = sorted(d.name for d in dist_dir.iterdir() if (d / f'{prefix}_{d.name}.npy').exists())
    found = sorted(distances.safe_label(lab) for lab in dist)
    report(found == expected, 'dist', name, f'labels {found}' + ('' if found == expected else f', baseline {expected}'))
    for lab, arr in dist.items():
        safe = distances.safe_label(lab)
        compare_npy('dist', name, dist_dir / safe / f'{prefix}_{safe}.npy', arr, atol=BASELINE_ATOL)


def compare_pca(system, path, space):
    """PASS when the projections equal the baseline, exactly or up to the sign of each component (an eigenvector's sign is arbitrary)."""
    if not path.exists():
        report(False, 'pca', system, f'baseline missing: {path.name}')
        return
    saved = np.load(path)
    if saved.shape != space.shape:
        report(False, 'pca', system, f'{path.name}: shape {space.shape}, baseline {saved.shape} (number of PCs differs?)')
    elif np.array_equal(saved, space):
        report(True, 'pca', system, f'{path.name} {space.shape} identical')
    elif np.allclose(np.abs(saved), np.abs(space), rtol=0, atol=1e-6):
        report(True, 'pca', system, f'{path.name} {space.shape} equal up to the sign of a component')
    else:
        report(False, 'pca', system, f'{path.name}: max |difference| of |values| {np.abs(np.abs(saved) - np.abs(space)).max():.3g}')


def check_pca(system_dir, tmp, baseline):
    """pca.calc_pca and pca.free_energy against the notebook's pca/*_pca.npy and pca/free_energy/*.npz."""
    if baseline is None:
        report(False, 'pca', system_dir.name, 'needs --baseline')
        return
    name, prefix = system_dir.name, baseline_prefix(system_dir)
    u = load.make_combined_universe(*notebook_paths(system_dir))
    chains = [('monomer', 0)] if name.endswith('monomer') else [('A', 0), ('B', NRES)]
    for chain, offset in chains:
        # region_selection now selects by residue number (the NRM CA of nirm systems is included); the notebook's
        # baseline was made with 'protein and ...', so calc_pca is compared on that selection
        spaces = pca.calc_pca(u, {region: 'protein and ' + pca.region_selection(ranges, offset) for region, ranges in PCA_RANGES.items()})
        n_ca = len(u.select_atoms(pca.region_selection([(1, NRES)], offset)))
        report(n_ca == NRES, 'pca', name, f'chain {chain}: region_selection of residues 1-{NRES} has {n_ca} CA atoms')
        for region, space in spaces.items():
            compare_pca(name, Path(baseline) / 'pca' / f'{prefix}_{chain}_{region}_pca.npy', space)
            # free energy: the notebook names monomers <ligand>_<state>_<region>, dimers <ligand>_<state>_<chain>_<region>
            stem = f'{prefix}_{region}' if chain == 'monomer' else f'{prefix}_{chain}_{region}'
            npz = Path(baseline) / 'pca' / 'free_energy' / f'{stem}_free_energy.npz'
            if not npz.exists():
                report(False, 'fe', name, f'baseline missing: {npz.name}')
                continue
            centers, F, _ = pca.free_energy(space)
            saved = np.load(npz)
            same = (saved['centers'].shape == centers.shape and np.array_equal(saved['centers'], centers)
                    and saved['F'].shape == F.shape and np.array_equal(saved['F'], F) and float(saved['temperature']) == 310)
            report(same, 'fe', name, f'{npz.name}: {len(F)} bins ' + ('identical' if same else 'differ'))


def check_store(tmp):
    """
    store.load_or_compute on synthetic arrays: computed when missing, reused when saved (compute not called, same arrays),
    RECOMPUTE by name or True, a partly saved set computed again, REUSE_FROM read in place, provenance.tsv written.
    """
    out, promoted = Path(tmp) / 'store' / 'out', Path(tmp) / 'store' / 'promoted'
    calls = []
    def compute():
        calls.append(1)
        return {'global': np.arange(6.).reshape(2, 3), 'A': np.ones((2, 3)), 'unsaved': np.zeros(1)}
    files = {'global': 'rmsd/x_global.npy', 'A': 'rmsd/x_chain_a.npy'}
    run = lambda recompute=(), reuse_from=(), f=files: store.load_or_compute('rmsd', f, compute, str(out), reuse_from, recompute, label='x')

    first = run()
    report(len(calls) == 1 and sorted(first) == ['A', 'global'] and all((out / rel).exists() for rel in files.values()),
           'store', 'synthetic', 'missing: computed, saved, only the keys of files returned')
    second = run()
    report(len(calls) == 1 and all(np.array_equal(first[k], second[k]) for k in files), 'store', 'synthetic', 'saved: reused, compute not called, same arrays')
    run(recompute=['pca'])
    report(len(calls) == 1, 'store', 'synthetic', 'RECOMPUTE naming another analysis: reused')
    run(recompute=['rmsd'])
    run(recompute=True)
    report(len(calls) == 3, 'store', 'synthetic', 'RECOMPUTE by name and True: computed')
    (out / files['A']).unlink()
    run()
    report(len(calls) == 4 and (out / files['A']).exists(), 'store', 'synthetic', 'partly saved set: computed again as a whole')
    (promoted / 'rmsd').mkdir(parents=True)
    np.save(promoted / 'rmsd' / 'y_global.npy', np.full(4, 7.))
    reused = run(reuse_from=[str(promoted)], f={'global': 'rmsd/y_global.npy'})
    report(len(calls) == 4 and reused['global'][0] == 7 and not (out / 'rmsd' / 'y_global.npy').exists(),
           'store', 'synthetic', 'REUSE_FROM: read in place, nothing copied to OUT')
    lines = (out / store.PROVENANCE).read_text().splitlines()
    report(lines[0].startswith('file\t') and len(lines) == 1 + 2 * 4, 'store', 'synthetic', f'provenance.tsv: {len(lines) - 1} lines (2 files x 4 computes)')


PIECES = {'load': check_load, 'rmsd': check_rmsd, 'rmsf': check_rmsf, 'distances': check_distances, 'pca': check_pca}
CROSS_SYSTEM = {'rmsf': check_rmsf_ratios}   # run once, after every system
STANDALONE = {'store': check_store}           # need no data, run once


COVALENT_LIGANDS = ('nirm_',)   # systems with a covalent residue in the chain (NRM): their PCA now includes its CA

def check_template(template_out, baseline, tmp):
    """
    Every .npy/.npz/.pdb the template wrote (rmsd, rmsf, corrmat, distances, pca) against the baseline file of the same
    relative path, as in the module checks (pdbs are mapped back from chain A/B numbering first): RMSF chains and ratios within RMSF_ATOL; RMSD, distances and whole-protein
    RMSF within BASELINE_ATOL; B-factor pdbs (B-factor column) within 0.01; PCA projections up to the sign of a
    component; the rest (correlation maps, free energy) exact.
    Files of systems the baseline does not have (the template may run more systems), and files the baseline lacks
    (e.g. a ratio that needs a system the baseline did not run), are listed, not checked.
    """
    template_out, baseline = Path(template_out), Path(baseline)
    files = sorted(f for sub in ('rmsd', 'rmsf', 'corrmat', 'distances', 'pca') for f in (template_out / sub).rglob('*')
                   if f.suffix in ('.npy', '.npz', '.pdb'))
    if not files:
        report(False, 'tmpl', str(template_out), 'no arrays or pdbs found')
        return

    # systems as <ligand>_<state> prefixes, from the whole-protein RMSD files; longest first, so that
    # nirm_dimer_asym_... is not taken for nirm_dimer
    def systems_in(folder):
        return {f.name[:-len('_global_rmsd_global.npy')] for f in (folder / 'rmsd').glob('*_global_rmsd_global.npy')}
    template_systems = sorted(systems_in(template_out), key=len, reverse=True)
    baseline_systems = systems_in(baseline)
    not_checked = {}
    no_baseline = []
    by_design = []
    checked = 0
    for f in files:
        rel = f.relative_to(template_out)
        system = next((sys_ for sys_ in template_systems if f.name.startswith(sys_ + '_')), None)
        if system is None:   # a file name that matches no system points to a naming bug
            report(False, 'tmpl', str(rel.parent), f'{rel.name}: no system prefix')
            continue
        if system not in baseline_systems:
            not_checked[system] = not_checked.get(system, 0) + 1
            continue
        saved = baseline / rel
        if not saved.exists():
            no_baseline.append(str(rel))
            continue
        if rel.parts[0] == 'pca' and system.startswith(COVALENT_LIGANDS):
            by_design.append(str(rel))
            continue
        checked += 1
        if f.suffix == '.pdb':
            legacy, _, _ = chain_pdb_as_legacy(f, tmp)
            compare_text('tmpl', str(rel.parent), saved, legacy, bfactor_atol=0.01)
        elif f.suffix == '.npz':
            a, b = np.load(saved), np.load(f)
            same = all(np.array_equal(a[k], b[k]) for k in ('centers', 'F', 'temperature'))
            report(same, 'tmpl', str(rel.parent), f'{rel.name}: ' + ('identical' if same else 'differs'))
        elif rel.parts[0] == 'pca':
            compare_pca(str(rel.parent), saved, np.load(f))
        else:
            if rel.parts[0] == 'rmsf' and ('_chain_' in rel.name or rel.parts[1] == 'ratios'):
                atol = RMSF_ATOL
            elif rel.parts[0] in ('rmsd', 'rmsf', 'distances'):
                atol = BASELINE_ATOL
            else:
                atol = None
            compare_npy('tmpl', str(rel.parent), saved, np.load(f), atol=atol)
    print(f'      ({checked} files compared; systems without a baseline, not checked: '
          + (', '.join(f'{k} ({n} files)' for k, n in sorted(not_checked.items(), key=lambda kv: str(kv[0]))) or 'none') + ')')
    if no_baseline:
        print(f'      (not in the baseline, not checked: {", ".join(no_baseline)})')
    if by_design:
        print(f'      (differ from the notebook baseline by design, NRM CA now in the PCA; not checked: {len(by_design)} files of '
              + ', '.join(sorted({Path(r).name.split("_")[0] for r in by_design})) + ' systems)')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('data_dir')
    parser.add_argument('--baseline')
    parser.add_argument('--systems', default=','.join(DEFAULT_SYSTEMS))
    parser.add_argument('--only', default=','.join([*PIECES, *STANDALONE]))
    parser.add_argument('--template-out')
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    pieces = [p for p in args.only.split(',') if p != 'template']
    unknown = [p for p in pieces if p not in PIECES and p not in STANDALONE]
    standalone = [p for p in pieces if p in STANDALONE]
    pieces = [p for p in pieces if p in PIECES]
    if not data_dir.is_dir() or unknown:
        print(f'not a directory: {data_dir}' if not data_dir.is_dir() else f'unknown piece(s): {unknown}', file=sys.stderr)
        return 2
    if args.baseline and not Path(args.baseline).is_dir():
        print(f'not a directory: {args.baseline}', file=sys.stderr)
        return 2

    if args.template_out:
        if not args.baseline or not Path(args.template_out).is_dir():
            print('--template-out needs an existing folder and --baseline', file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix='check_template_') as tmp:
            check_template(args.template_out, args.baseline, tmp)

    with tempfile.TemporaryDirectory(prefix='check_traj_analysis_') as tmp:
        for piece in standalone:
            try:
                STANDALONE[piece](tmp)
            except Exception as error:
                report(False, piece, 'synthetic', f'{type(error).__name__}: {error}')
        for system in (args.systems.split(',') if pieces else []):
            system_dir = data_dir / system
            if not system_dir.is_dir():
                report(False, '-', system, f'not found: {system_dir}')
                continue
            for piece in pieces:
                try:
                    PIECES[piece](system_dir, tmp, args.baseline)
                except Exception as error:   # a crash is a FAIL of that piece, the others still run
                    report(False, piece, system_dir.name, f'{type(error).__name__}: {error}')
        for piece in pieces:
            if piece in CROSS_SYSTEM:
                try:
                    CROSS_SYSTEM[piece](tmp, args.baseline)
                except Exception as error:
                    report(False, piece, 'ratios', f'{type(error).__name__}: {error}')

    n_fail = sum(status == 'FAIL' for status, *_ in results)
    print(f'\n{len(results) - n_fail} PASS, {n_fail} FAIL')
    return 1 if n_fail else 0


if __name__ == '__main__':
    sys.exit(main())
