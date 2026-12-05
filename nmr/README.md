# nmr — small molecules with NOE restraints (planned)

Modeling small molecules in AMBER with distance restraints from NMR NOE data
(`nmropt=1` with a `DISANG` restraint file), to generate conformations consistent with the measured NOEs.

Status: nothing written yet. To be built here:
- conversion of an NOE list (atom pairs, upper/lower bounds) into an AMBER restraint file;
- input generation for restrained minimization and MD (reusing the ligand parametrization in `parm/`);
- checks of restraint violations (energies and distances from the outputs) and conformer clustering.

Reference: the Amber manual (`learning/tutorials/amber/Amber24.pdf` on GPFS), NMR restraints chapter (`nmropt`, `&wt`, `DISANG`, `makeDIST_RST`). No NOE example exists in the workspace yet.
