#!/usr/bin/env python
"""
Run the amber_md protocol (min -> heat -> equil -> prod) with OpenMM instead of pmemd.cuda.

This is the OpenMM counterpart of the generated run scripts:
    prep/run_prep.sh  ->  prep/min/run_min.sh, prep/heat/run_heat.sh, prep/equil/run_equil.sh
    prod/1/run_prod.sh
Every step below mirrors one mdin file (min1..min5, rheat, heat, requil, equil, prod), with the
same restraint masks, weights, lengths and output frequencies. It reads the tleap topology the
parm stage built (parm/tleap/<sys>_solvated.prmtop/.inpcrd), so the force field is the same.

==========================================================================================
TUTORIAL: running a system from a tleap topology to production, step by step
==========================================================================================

Step 0. What you need
    - A solvated AMBER topology and coordinates from tleap (saveamberparm), e.g.
          <sys>_solvated.prmtop   <sys>_solvated.inpcrd
      (in amber_md these come from parm/run_parm.sh; any tleap build works).
    - A Python environment with OpenMM >= 8 and numpy. On this workstation:
          conda activate biochemcore-tutorial
      Elsewhere, for example:
          conda create -n openmm -c conda-forge python=3.11 openmm numpy
          conda activate openmm
    - A GPU is strongly recommended (CUDA). Check what OpenMM can use:
          python -m openmm.testInstallation
      It lists the platforms (Reference, CPU, CUDA, OpenCL) and whether their forces agree.

Step 1. Set up the model folder
    The script runs from a "model folder" and expects the topology two levels down, in
    parm/tleap/. Create it and put the script next to it:
          mkdir -p my_system/parm/tleap
          cp <sys>_solvated.prmtop <sys>_solvated.inpcrd my_system/parm/tleap/
          cp run_md_openmm.py my_system/
          cd my_system
    (If your files live somewhere else, change PRMTOP and INPCRD in the PARAMETERS block
    instead of copying them.)

Step 2. Edit the PARAMETERS block (top of this file)
    Required for every new system:
      SYSTEM_NAME   the <sys> part of the file names (prmtop, inpcrd, and every output)
      NRES          number of protein residues; the protein masks are ':1-NRES'
      LIGAND_MASK   the ligand residue (min4 restrains its heavy atoms), e.g. ':307'. With no
                    ligand, set it to any protein residue or remove the min4 step from STAGES.
    Residue numbers are 1-based in prmtop order (as in cpptraj/AMBER masks), not the PDB
    numbering: check them with  cpptraj -p <prmtop>  then  resinfo  if unsure.
    Often changed:
      TEMP                    target temperature (default 310 K)
      STAGES                  lengths (nstlim, via ps_to_steps(<ps>)) and output frequencies
                              (ntpr = log, ntwx = raw trajectory) of every step; the defaults
                              are short test lengths (2 ps heat/equil, 1 ns production)
      ALIGNED_WRITE_PS        ps between frames of the aligned trajectories, per stage
      PROD_ACTIVE_SEGMENTS    number of production segments run back to back
      PLATFORM                None = fastest available; or "CUDA", "OpenCL", "CPU"
    Leave the rest (cutoff, timestep, Langevin friction, barostat) as is unless you know why
    to change it: they reproduce the AMBER mdin files.

Step 3. Check the setup before running anything
          python run_md_openmm.py --help
    Then check that the masks select what you expect (no simulation is run):
          python -c "
          import run_md_openmm as r
          from openmm.app import AmberPrmtopFile
          top = AmberPrmtopFile(r.PRMTOP).topology
          for m in [':1-%d' % r.NRES, r.LIGAND_MASK + ' & !@H=', r.FIT_MASK]:
              print(m, len(r.amber_mask(top, m)), 'atoms')"
    ':1-NRES' should give all protein atoms, the ligand mask only the ligand's heavy atoms,
    and FIT_MASK one CA per residue. A count of 0 means a wrong NRES or LIGAND_MASK.

Step 4. Minimization
          python run_md_openmm.py min
    Five rounds: strong -> no restraints (min1..min5). Check:
      - openmm_md/prep/min/<sys>_min*.log   EPtot should drop in every round and be
        negative and large in magnitude at the end of min5
      - openmm_md/prep/min/<sys>_minimized.pdb   open it in PyMOL/VMD: the protein looks
        intact, the ligand is still in place

Step 5. Heating (NVT)
          python run_md_openmm.py heat
    rheat (protein restrained, from 0 K) then heat (unrestrained). The screen shows
    progress, temperature and speed (ns/day). Check:
      - openmm_md/prep/heat/<sys>_heat.log   "Temperature (K)" settles around TEMP
      - <sys>_heated.pdb   still intact

Step 6. Equilibration (NPT)
          python run_md_openmm.py equil
    requil (restrained) then equil (unrestrained), at 1 bar. Check:
      - <sys>_equil.log   "Density (g/mL)" levels off near 1.0 and "Box Volume" stops
        drifting; the temperature stays around TEMP
      - <sys>_equil_aligned.dcd   load it with the prmtop (Step 8); the protein should not
        drift or unfold
    If density or volume is still drifting, lengthen equil (nstlim in STAGES) and rerun
    this stage before going on.

Step 7. Production (NPT)
          python run_md_openmm.py prod
    Runs PROD_ACTIVE_SEGMENTS segments (prod1, prod2, ...), each continuing the last. For
    long runs, start it so that it survives logging out, e.g.
          nohup python run_md_openmm.py prod > prod.out 2>&1 &
    or in a batch job (SLURM; adjust partition/account/time to your cluster):
          #!/bin/bash
          #SBATCH --gpus=1 --cpus-per-task=4 --mem=16g --time=24:00:00
          conda activate <env>
          cd <model folder>
          python run_md_openmm.py prod
    The remaining time is printed in the log/screen output as the run goes.

Step 8. Look at the results
    Every trajectory is read together with the prmtop, for example
      cpptraj:      parm parm/tleap/<sys>_solvated.prmtop
                    trajin openmm_md/prod/1/<sys>_prod1_aligned.dcd
      VMD:          vmd parm/tleap/<sys>_solvated.prmtop openmm_md/prod/1/<sys>_prod1_aligned.dcd
      MDAnalysis:   mda.Universe("parm/tleap/<sys>_solvated.prmtop",
                                 "openmm_md/prod/1/<sys>_prod1_aligned.dcd")
    Use the *_aligned.dcd files for analysis (protein centered and fitted); the plain .dcd
    files are the raw (wrapped) trajectories at the ntwx frequency.

Running stages and rerunning
    python run_md_openmm.py                  all stages in order
    python run_md_openmm.py heat equil       several stages; they must be consecutive
    Each stage starts from the last State XML of the stage before it, so heat needs min
    to have run, and so on. Rerunning a stage overwrites its outputs (and the stages after
    it still hold results from the old run: rerun them too).

Troubleshooting
    "... starts from <file>, which does not exist"   run the previous stage first
    "Particle coordinate is NaN" / energy blows up    the structure is not minimized well
        enough or has a bad contact: check min5's EPtot and the minimized pdb; more min5
        iterations (maxcyc) or a fixed input structure
    "There is no registered Platform called CUDA"     no GPU or CUDA driver visible: set
        PLATFORM = None (or "CPU" for a small test), or run on a GPU node
    unknown/unsupported mask                         amber_mask handles ':res', '@names',
        '@H=' wildcards, '!' and '&' only (no '|' or parentheses)

==========================================================================================

Outputs go to openmm_md/ (same sub-layout as the AMBER run: prep/{min,heat,equil}, prod/1), so the
AMBER and OpenMM runs of the same model can sit side by side:
    <sys>_<step>.xml   OpenMM State (positions, velocities, box): the .rst of the next step
    <sys>_<step>.log   thermo data, CSV (the mdout equivalent: step, time, energies, T, volume, density)
    <sys>_<step>.dcd   trajectory, wrapped into the box (iwrap=1); cpptraj reads it with the prmtop
    <sys>_<step>_aligned.dcd   imaged and fitted trajectory (autoimage + rms fit FIT_MASK, as
                       cpptraj_align in lib/process.sh) every ALIGNED_WRITE_PS of the stage
    <sys>_{minimized,heated,equilibrated}.pdb   snapshots at the end of min, heat and equil

Differences from pmemd that cannot be matched one to one (see the notes in the PARAMETERS block):
    - minimizer: OpenMM uses L-BFGS (AMBER: steepest descent -> conjugate gradient)
    - barostat:  Monte Carlo barostat (AMBER barostat=1 is Berendsen)
    - integrator: LangevinMiddleIntegrator, same temperature and collision frequency (ntt=3, gamma_ln)
"""

# Import all the packages we need
import argparse
import os
import sys
import time

import numpy as np
from openmm import *
from openmm.app import *
import openmm.unit as unit

############
#PARAMETERS#
############

# System (same names as the system config: SYSTEM_NAME, NRES, LIGAND_MASK)
SYSTEM_NAME = "mpro_nirm_monomer"
NRES = 306                    # protein residues -> ':1-306' masks
LIGAND_MASK = ":145"          # covalent ligand residue
FIT_MASK = f":1-{NRES}@CA"    # alignment mask of the aligned trajectories (lib/common.sh default)

# Topology and starting coordinates from the parm stage (relative to the model folder)
PRMTOP = f"parm/tleap/{SYSTEM_NAME}_solvated.prmtop"
INPCRD = f"parm/tleap/{SYSTEM_NAME}_solvated.inpcrd"

# Output root, laid out like the AMBER run (prep/min, prep/heat, prep/equil, prod/1)
OUT_ROOT = "openmm_md"

# Shared MD settings (defaults.conf: TEMP, DT; mdin: cut, gamma_ln, nscm)
TEMP = 310.0 * unit.kelvin                    # temp0
DT = 0.002 * unit.picoseconds                 # dt (needs H-bond constraints, ntc=2)
CUTOFF = 1.0 * unit.nanometer                 # cut=10.0 Å, PME beyond it
GAMMA_LN = 5.0 / unit.picosecond              # Langevin collision frequency
PRESSURE = 1.0 * unit.bar                     # pres0 (AMBER default)
BAROSTAT_FREQ = 25                            # steps between Monte Carlo volume moves
NSCM = 1000                                   # steps between center-of-mass motion removal

# AMBER restraint_wt is in kcal/mol/Å^2 and the energy is wt*(dx)^2 (no 1/2):
# 1 kcal/mol/Å^2 = 418.4 kJ/mol/nm^2
KCAL_A2_TO_KJ_NM2 = 418.4

# requil, equil and prod continue the previous run, velocities included (irest=1, ntx=5 in the
# AMBER generators). False = start them with zero velocities instead (pmemd's irest=0 behavior).
CARRY_VELOCITIES = True

# Platform: None lets OpenMM pick the fastest one (CUDA on a GPU node)
PLATFORM = None
PLATFORM_PROPERTIES = {"CUDA": {"Precision": "mixed"}}

# Aligned trajectories: one frame every ALIGNED_WRITE_PS (ps) per stage; None = not written.
# Every step of a stage is fitted to the same reference, the first aligned frame of the stage (prod:
# all segments together, as process_prod did with PROD_WRITE_PS 10 x PROD_PROCESS_STRIDE 10).
ALIGNED_WRITE_PS = {"heat": 0.2, "equil": 0.2, "prod": 100}

# Production: number of chained segments to run (PROD_ACTIVE_SEGMENTS), each continues the last
PROD_ACTIVE_SEGMENTS = 1


def ps_to_steps(ps):
    """Convert a time in ps to a number of MD steps with DT."""
    return int(round(ps / DT.value_in_unit(unit.picoseconds)))


# The protocol, one dict per mdin file.
#   kind:          "min" (imin=1) or "md" (imin=0)
#   maxcyc:        minimization steps (min only)
#   restraint_wt / restraintmask:  ntr=1 positional restraints to the step's starting coordinates
#                  (the run scripts pass -ref = -c)
#   ensemble:      "NVT" (ntb=1, ntp=0) or "NPT" (ntb=2, ntp=1)
#   tempi:         initial temperature in K (None = carry/keep the incoming velocities)
#   nstlim, ntpr, ntwx:  steps, as in the mdin
STAGES = {
    "min": {
        "folder": "prep/min",
        "steps": [
            # strong minimization on non hydrogen atoms
            {"name": "min1", "kind": "min", "maxcyc": 500,
             "restraint_wt": 100.0, "restraintmask": "!@H="},
            # moderate minimization on protein atoms
            {"name": "min2", "kind": "min", "maxcyc": 500,
             "restraint_wt": 50.0, "restraintmask": f":1-{NRES} & !@H="},
            # soft minimization on backbone heavy atoms
            {"name": "min3", "kind": "min", "maxcyc": 500,
             "restraint_wt": 10.0, "restraintmask": f":1-{NRES}@CA,N,C,O"},
            # soft minimization on ligand heavy atoms
            {"name": "min4", "kind": "min", "maxcyc": 500,
             "restraint_wt": 10.0, "restraintmask": f"{LIGAND_MASK} & !@H="},
            # unrestrained minimization
            {"name": "min5", "kind": "min", "maxcyc": 40000},
        ],
        "snapshot": "minimized",
    },
    "heat": {
        "folder": "prep/heat",
        "steps": [
            # restrained heating (NVT), starting from 0 K
            {"name": "rheat", "kind": "md", "ensemble": "NVT", "tempi": 0.0,
             "nstlim": ps_to_steps(2), "ntpr": ps_to_steps(0.2), "ntwx": ps_to_steps(0.2),
             "restraint_wt": 5.0, "restraintmask": f":1-{NRES}"},
            # unrestrained heating (NVT), velocities reassigned at temp0
            {"name": "heat", "kind": "md", "ensemble": "NVT", "tempi": TEMP.value_in_unit(unit.kelvin),
             "nstlim": ps_to_steps(2), "ntpr": ps_to_steps(0.2), "ntwx": ps_to_steps(0.2)},
        ],
        "snapshot": "heated",
    },
    "equil": {
        "folder": "prep/equil",
        "steps": [
            # restrained NPT equilibration
            {"name": "requil", "kind": "md", "ensemble": "NPT", "tempi": None,
             "nstlim": ps_to_steps(2), "ntpr": ps_to_steps(0.2), "ntwx": ps_to_steps(0.2),
             "restraint_wt": 5.0, "restraintmask": f":1-{NRES}"},
            # unrestrained NPT equilibration
            {"name": "equil", "kind": "md", "ensemble": "NPT", "tempi": None,
             "nstlim": ps_to_steps(2), "ntpr": ps_to_steps(0.2), "ntwx": ps_to_steps(0.2)},
        ],
        "snapshot": "equilibrated",
    },
    "prod": {
        "folder": "prod/1",
        "steps": [
            # NPT production, 1 ns per segment (prod1 .. prodN)
            {"name": f"prod{i}", "kind": "md", "ensemble": "NPT", "tempi": None,
             "nstlim": ps_to_steps(1000), "ntpr": ps_to_steps(100), "ntwx": ps_to_steps(10)}
            for i in range(1, PROD_ACTIVE_SEGMENTS + 1)
        ],
        "snapshot": None,
    },
}
STAGE_ORDER = ["min", "heat", "equil", "prod"]


#########
#HELPERS#
#########

def amber_mask(topology, mask):
    """
    Return the atom indices selected by an AMBER mask, for the subset of the mask syntax the
    amber_md mdin files use:
        :1-306          residues (1-based, in prmtop order; ranges and commas, e.g. :1-10,145)
        @CA,N,C,O       atom names
        @H=             atom names starting with H (the '=' wildcard)
        :1-306@CA,N     residues and atom names together
        !term           not
        term & term     and (no '|' or parentheses)
    Anything else raises ValueError, so a mask is never silently misread.
    """
    atoms = list(topology.atoms())

    def residue_set(spec):
        selected = set()
        for part in spec.split(","):
            if "-" in part:
                first, last = part.split("-")
                selected.update(range(int(first), int(last) + 1))
            else:
                selected.add(int(part))
        return selected

    def name_matches(name, specs):
        for spec in specs:
            if spec.endswith("="):
                if name.startswith(spec[:-1]):
                    return True
            elif name == spec:
                return True
        return False

    def term_selection(term):
        negate = term.startswith("!")
        term = term.lstrip("!").strip()
        residues, names = None, None
        if term.startswith(":"):
            res_part, _, name_part = term[1:].partition("@")
            residues = residue_set(res_part)
            names = name_part.split(",") if name_part else None
        elif term.startswith("@"):
            names = term[1:].split(",")
        else:
            raise ValueError(f"unsupported mask term '{term}' in '{mask}'")
        chosen = set()
        for atom in atoms:
            ok = residues is None or (atom.residue.index + 1) in residues
            ok = ok and (names is None or name_matches(atom.name, names))
            if ok:
                chosen.add(atom.index)
        if negate:
            chosen = set(range(len(atoms))) - chosen
        return chosen

    if "|" in mask or "(" in mask:
        raise ValueError(f"unsupported mask '{mask}': only '&' and '!' are handled")
    selection = set(range(len(atoms)))
    for term in mask.split("&"):
        selection &= term_selection(term.strip())
    return sorted(selection)


def add_restraints(system, topology, positions, mask, weight):
    """
    Harmonic positional restraints (ntr=1) on the atoms in mask, to positions (the -ref
    coordinates), with AMBER's energy form wt*(dx)^2. periodicdistance keeps the restraint correct
    when an atom is wrapped to the other side of the box.
    """
    force = CustomExternalForce("k*periodicdistance(x, y, z, x0, y0, z0)^2")
    force.addGlobalParameter("k", weight * KCAL_A2_TO_KJ_NM2)
    force.addPerParticleParameter("x0")
    force.addPerParticleParameter("y0")
    force.addPerParticleParameter("z0")
    indices = amber_mask(topology, mask)
    for i in indices:
        force.addParticle(i, positions[i].value_in_unit(unit.nanometers))
    system.addForce(force)
    return len(indices)


def make_system(prmtop, step):
    """Build the OpenMM system for one step: same force field and cutoffs, plus its ensemble."""
    system = prmtop.createSystem(
        nonbondedMethod=PME,          # particle mesh Ewald for long-range electrostatics
        nonbondedCutoff=CUTOFF,       # cut=10.0
        constraints=HBonds,           # ntc=2 / ntf=2 (SHAKE on bonds to H; water is rigid)
        rigidWater=True,
    )
    # nscm: remove center-of-mass motion every NSCM steps
    for force in system.getForces():
        if isinstance(force, CMMotionRemover):
            force.setFrequency(NSCM)
    if step.get("ensemble") == "NPT":
        system.addForce(MonteCarloBarostat(PRESSURE, TEMP, BAROSTAT_FREQ))
    return system


def make_simulation(prmtop, system):
    """Combine topology, system and a Langevin integrator (ntt=3) into a Simulation."""
    integrator = LangevinMiddleIntegrator(TEMP, GAMMA_LN, DT)
    if PLATFORM is None:
        return Simulation(prmtop.topology, system, integrator)
    platform = Platform.getPlatformByName(PLATFORM)
    properties = PLATFORM_PROPERTIES.get(PLATFORM, {})
    return Simulation(prmtop.topology, system, integrator, platform, properties)


def potential_energy(simulation):
    state = simulation.context.getState(getEnergy=True)
    return state.getPotentialEnergy().value_in_unit(unit.kilocalories_per_mole)


def write_pdb(simulation, filename):
    """Snapshot of the current coordinates (like the ambpdb/cpptraj snapshots of the AMBER run)."""
    state = simulation.context.getState(getPositions=True, enforcePeriodicBox=True)
    with open(filename, "w") as f:
        PDBFile.writeFile(simulation.topology, state.getPositions(), f, keepIds=True)


class AlignedDCDReporter:
    """
    Write an imaged, fitted trajectory while the simulation runs, as cpptraj_align does after it:
        autoimage    the fit atoms are centered in the box, and every other molecule is moved
                     (whole, by its center) to its periodic image nearest to them, so the solvent
                     surrounds the protein (truncated octahedron shell for an octahedral box)
        rms fit      each frame is superposed onto the reference on the fit atoms (Kabsch);
                     the reference is the first frame written, unless one is passed in
        trajout      DCD, readable by cpptraj/MDAnalysis with the prmtop
    """

    def __init__(self, filename, interval, fit_indices, reference=None):
        self._file = open(filename, "wb")
        self._interval = interval
        self._fit = np.array(fit_indices)
        self.reference = reference        # fit-atom coordinates (nm) frames are aligned to
        self._dcd = None
        self._molecule_of = None          # molecule index of every atom

    def describeNextReport(self, simulation):
        steps = self._interval - simulation.currentStep % self._interval
        # (steps, positions, velocities, forces, energies, enforcePeriodicBox): raw, unwrapped
        # positions, so every molecule comes whole and the imaging below decides where it goes
        return (steps, True, False, False, False, False)

    def report(self, simulation, state):
        pos = state.getPositions(asNumpy=True).value_in_unit(unit.nanometers)
        box = state.getPeriodicBoxVectors(asNumpy=True).value_in_unit(unit.nanometers)

        # autoimage: center the fit atoms in the box, then move each molecule (by its center) to
        # its periodic image nearest to them
        if self._molecule_of is None:
            self._molecule_of = np.empty(len(pos), dtype=int)
            for i, atoms in enumerate(simulation.context.getMolecules()):
                self._molecule_of[list(atoms)] = i
        box_center = box.sum(axis=0) / 2
        pos = pos + (box_center - pos[self._fit].mean(axis=0))
        n_mol = self._molecule_of.max() + 1
        centers = np.zeros((n_mol, 3))
        np.add.at(centers, self._molecule_of, pos)
        centers /= np.bincount(self._molecule_of, minlength=n_mol)[:, None]
        offset = centers - box_center
        for k in (2, 1, 0):           # into the reduced triclinic cell: c, b, then a
            offset -= np.outer(np.round(offset[:, k] / box[k][k]), box[k])
        # in a skewed (octahedral) cell that is not always the nearest image: check the 27
        # neighboring images and keep the shortest
        shifts = np.array([i * box[0] + j * box[1] + k * box[2]
                           for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)])
        candidates = offset[:, None, :] + shifts[None, :, :]
        nearest = np.argmin((candidates ** 2).sum(axis=2), axis=1)
        offset = candidates[np.arange(n_mol), nearest]
        pos = pos + (box_center + offset - centers)[self._molecule_of]

        # rms fit on the fit atoms (Kabsch), to the reference
        if self.reference is None:
            self.reference = pos[self._fit].copy()
        p_center = pos[self._fit].mean(axis=0)
        q_center = self.reference.mean(axis=0)
        u, _, vt = np.linalg.svd((pos[self._fit] - p_center).T @ (self.reference - q_center))
        d = np.sign(np.linalg.det(vt.T @ u.T))
        rotation = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
        pos = (pos - p_center) @ rotation.T + q_center

        if self._dcd is None:
            self._dcd = DCDFile(self._file, simulation.topology, simulation.integrator.getStepSize(),
                                simulation.currentStep, self._interval)
        self._dcd.writeModel(pos * unit.nanometers, periodicBoxVectors=box * unit.nanometers)

    def close(self):
        self._file.close()


############
#SIMULATION#
############

def run_step(prmtop, inpcrd, step, start, folder, aligned_ps=None, reference=None):
    """
    Run one mdin-equivalent step from start (a State XML, or None for the inpcrd). MD steps also
    write an aligned trajectory every aligned_ps (if given), fitted to reference (None = its own
    first frame). Returns the State XML, the simulation and the reference used.
    """
    name = f"{SYSTEM_NAME}_{step['name']}"
    print(f"Running {step['name']}", flush=True)
    t0 = time.time()

    system = make_system(prmtop, step)

    # Starting coordinates (-c): the inpcrd, or the previous step's State XML
    if start is None:
        positions, box, velocities = inpcrd.positions, inpcrd.boxVectors, None
    else:
        with open(start) as f:
            state = XmlSerializer.deserialize(f.read())
        positions = state.getPositions(asNumpy=True)
        box, velocities = state.getPeriodicBoxVectors(), state.getVelocities()

    # Restraints go to the same coordinates (-ref = -c in the run scripts)
    if "restraintmask" in step:
        n = add_restraints(system, prmtop.topology, positions,
                           step["restraintmask"], step["restraint_wt"])
        print(f"  restraints: {n} atoms, mask '{step['restraintmask']}', "
              f"{step['restraint_wt']} kcal/mol/Å^2", flush=True)

    simulation = make_simulation(prmtop, system)
    simulation.context.setPeriodicBoxVectors(*box)
    simulation.context.setPositions(positions)
    if velocities is not None:
        simulation.context.setVelocities(velocities)

    if step["kind"] == "min":
        e0 = potential_energy(simulation)
        simulation.minimizeEnergy(maxIterations=step["maxcyc"])
        e1 = potential_energy(simulation)
        # Minimization log (the mdout equivalent): energy before and after
        with open(os.path.join(folder, f"{name}.log"), "w") as f:
            f.write("step,EPtot_start(kcal/mol),EPtot_end(kcal/mol)\n")
            f.write(f"{step['name']},{e0:.4f},{e1:.4f}\n")
        print(f"  EPtot {e0:.1f} -> {e1:.1f} kcal/mol", flush=True)
    else:
        # Initial velocities: tempi, or carried from the previous step
        if step["tempi"] is not None:
            if step["tempi"] == 0.0:
                simulation.context.setVelocities([Vec3(0, 0, 0)] * system.getNumParticles())
            else:
                simulation.context.setVelocitiesToTemperature(step["tempi"] * unit.kelvin)
        elif not CARRY_VELOCITIES:
            simulation.context.setVelocities([Vec3(0, 0, 0)] * system.getNumParticles())

        # Reporters: trajectory (ntwx, wrapped like iwrap=1) and thermo log (ntpr)
        simulation.reporters.append(DCDReporter(os.path.join(folder, f"{name}.dcd"), step["ntwx"],
                                                enforcePeriodicBox=True))
        simulation.reporters.append(StateDataReporter(
            os.path.join(folder, f"{name}.log"), step["ntpr"], step=True, time=True,
            potentialEnergy=True, kineticEnergy=True, totalEnergy=True, temperature=True,
            volume=True, density=True))
        simulation.reporters.append(StateDataReporter(
            sys.stdout, step["ntpr"], step=True, temperature=True, density=True,
            progress=True, remainingTime=True, speed=True, totalSteps=step["nstlim"]))
        aligned = None
        if aligned_ps:
            aligned = AlignedDCDReporter(os.path.join(folder, f"{name}_aligned.dcd"),
                                         ps_to_steps(aligned_ps),
                                         amber_mask(prmtop.topology, FIT_MASK), reference)
            simulation.reporters.append(aligned)
        simulation.step(step["nstlim"])
        if aligned is not None:
            aligned.close()
            reference = aligned.reference

    # The .rst equivalent: positions, velocities and box for the next step
    out = os.path.join(folder, f"{name}.xml")
    simulation.saveState(out)
    print(f"  wrote {out} ({time.time() - t0:.0f} s)", flush=True)
    return out, simulation, reference


def previous_state(stage):
    """The State XML the first step of stage starts from (the last step of the stage before it)."""
    index = STAGE_ORDER.index(stage)
    if index == 0:
        return None
    before = STAGES[STAGE_ORDER[index - 1]]
    last = before["steps"][-1]["name"]
    path = os.path.join(OUT_ROOT, before["folder"], f"{SYSTEM_NAME}_{last}.xml")
    if not os.path.exists(path):
        sys.exit(f"{stage} starts from {path}, which does not exist: run "
                 f"{STAGE_ORDER[index - 1]} first")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip(),
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stages", nargs="*", metavar="stage",
                        help=f"stages to run: {' '.join(STAGE_ORDER)} (default: all)")
    args = parser.parse_args()
    for s in args.stages:
        if s not in STAGE_ORDER:
            parser.error(f"unknown stage '{s}' (choose from {' '.join(STAGE_ORDER)})")
    stages = [s for s in STAGE_ORDER if s in (args.stages or STAGE_ORDER)]
    # Each stage starts from the one before it, so the stages run must be consecutive
    first = STAGE_ORDER.index(stages[0])
    if stages != STAGE_ORDER[first:first + len(stages)]:
        parser.error(f"stages must be consecutive ({' '.join(STAGE_ORDER)}), got {' '.join(stages)}")

    # Turn the tleap files into OpenMM objects
    prmtop = AmberPrmtopFile(PRMTOP)
    inpcrd = AmberInpcrdFile(INPCRD)

    start = previous_state(stages[0])
    for stage in stages:
        folder = os.path.join(OUT_ROOT, STAGES[stage]["folder"])
        os.makedirs(folder, exist_ok=True)
        print(f"Running {stage}... ({folder})", flush=True)
        simulation, reference = None, None
        for step in STAGES[stage]["steps"]:
            start, simulation, reference = run_step(prmtop, inpcrd, step, start, folder,
                                                    ALIGNED_WRITE_PS.get(stage), reference)
        if STAGES[stage]["snapshot"]:
            pdb = os.path.join(folder, f"{SYSTEM_NAME}_{STAGES[stage]['snapshot']}.pdb")
            write_pdb(simulation, pdb)
            print(f"  wrote {pdb}", flush=True)
    print("Done!")


if __name__ == "__main__":
    main()
