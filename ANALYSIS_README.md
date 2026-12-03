# Downstream analyses (planned, not implemented)
The amber_md scripts prepare, simulate and process simulations (README.md). The analyses below are separate
workflows, written later. They start from what amber_md leaves in each model folder, mainly `processed/prod/`:
- `processed/<system>_dry.prmtop`: topology of the dry files (water and ions removed, ligand kept);
- `processed/prod/trajectories/`: `<system>_rep<N>_prod_aligned_dry.nc` (autoimaged, fitted to the first frame);
- `processed/prod/pdb/`: first/last/average and multi-model pdbs of each replica.
(`processed/equil/` holds the same for equilibration, for visualization and a quick inspection.)

## Clustering (MDANCE)
Moved from README.md (model folder layout and Workflow Part 2) and `make_filetree.sh`, which no longer creates
`processed/clustered/`. Clustering of the trajectories into the conformations that best represent the ensemble.
Layout it used in the model folder:
```
processed/clustered/   # MDANCE output
├── kmeans/            # conventional
└── mdance-nani/
```
- Cluster the trajectories (MDANCE).

## Network analysis (WISP)
Moved from README.md (model folder layout and Workflow Part 2) and `make_filetree.sh`, which no longer creates
these folders. Layout it used in the model folder:
```
network/ # network analysis using WISP (project dependent)
├── distmat/           # distance coefficient matrix
├── covarmat/          # covariance coefficient matrix
├── mimat/             # mutual information matrix
└── wisp/              # WISP inputs and outputs
    ├── node-usage.csv
    ├── edge-usage.csv
    ├── critical-edges.csv
    ├── hub-nodes.csv
    ├── output.txt
    └── input.py
```
- Calculate the networks (`run_wisp.py`).

## Pocket volumes
Moved from README.md (Workflow Part 2: "calculate pocket volumes").
- Calculate pocket volumes over the processed trajectories.
