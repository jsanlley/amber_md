# water_analysis — GIST with cpptraj (planned)

Grid Inhomogeneous Solvation Theory (GIST) analysis of the water around a protein or binding site,
run with the `gist` action of cpptraj (AmberTools) on production trajectories made by this repository.

Status: nothing written yet. To be built here:
- a cpptraj input generator for `gist` (grid center/size around a selection, frames, reference density);
- a run script for one model folder (reads `processed/prod/`, writes its outputs into the model folder, not the repository);
- a short guide to reading the outputs (solvation energy and entropy grids, `.dx` files for visualization).

Environment: the Miniforge install in `~/conda` (with mamba); see the workspace LOG.
