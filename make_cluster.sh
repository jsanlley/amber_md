#!/bin/bash

# Write the scripts that move a model folder to the cluster for production and bring the results
# back (README "Workflow", step 6). Preparation (min, heat, equil) runs on the workstation; the
# production replicas run on the cluster (SLURM, e.g. Delta), from a copy of only the files
# production needs, in the same layout:
#
#   sync_cluster.sh push|pull      (model folder; run on the workstation)
#       push   to CLUSTER_HOST:CLUSTER_DIR/<project>/<model directory>/md/ (the local layout
#              projects/<project>/<model directory>/md, so models never collide), only:
#                parm/tleap/<system>_solvated.prmtop   (TOPOLOGY)
#                prep/equil/<system>_equil.rst         (start of production)
#                prep/prod/submit_prod.sh
#                prep/prod/<N>/{prod.mdin,run_prod.slurm,process_prod.cpptraj}   (every replica)
#       pull   back from there: processed/ (dry prmtop, aligned trajectories, pdbs, RMSD/RMSF)
#              and prep/prod/ without the raw trajectories (*.nc stay on the cluster): mdout,
#              info, restart, dat/ and the job logs; then plot them locally (analyze_md.py; the
#              cluster jobs do not plot)
#   prep/prod/submit_prod.sh [--from S] [N ...]   (run on the cluster, from prep/prod)
#       sbatch run_prod.slurm in every numbered replica folder (or only N ...), one job per
#       SEGMENT, named <SCHED_JOB_NAME>_rep<N>_seg<S>. The segments of a replica are chained
#       with --dependency=afterok, so segment S+1 starts only when S has finished successfully
#       and continues its coordinates, velocities and clock: one continuous trajectory per
#       replica, in jobs that each fit the wallclock. Replicas are independent and run in
#       parallel. --from S resumes a chain that stopped, from segment S.
#
# rsync never deletes (no --delete): push keeps what is already on the cluster, pull keeps the
# local files. run_prod.slurm reads and writes by relative paths, so the copy runs unchanged.
# The ssh login (keys, passwords, Duo) is the user's own; nothing here stores credentials.
#
# Generates only; nothing is copied or submitted.
#
# Usage: make_cluster.sh <system.conf>   (run from the model directory; make_md.sh calls it)

set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source "$here/lib/common.sh"
source "$here/lib/process.sh"

[[ $# -eq 1 ]] || { echo "Usage: $0 <system.conf>" >&2; exit 2; }
conf=$(realpath "$1")
load_config "$conf"

# processed/ as seen from the model folder (PROCESSED is relative to a stage folder)
[[ $PROCESSED == ../../* ]] ||
    die "PROCESSED=$PROCESSED is not inside the model folder (../../...): sync_cluster.sh only copies the model folder"
processed=${PROCESSED#../../}
# the topology, likewise (TOPOLOGY is relative to a stage folder)
[[ $TOPOLOGY == ../../* ]] ||
    die "TOPOLOGY=$TOPOLOGY is not inside the model folder (../../...): sync_cluster.sh only copies from the model folder"
topology=${TOPOLOGY#../../}.prmtop
equil_rst=prep/equil/${SYSTEM_NAME}_equil.rst

# sync_cluster.sh (model folder)
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "# Copy this model folder to the cluster (push) and the production results back (pull)."
    echo "# Written by amber_md/make_cluster.sh from $conf"
    echo "# (CLUSTER_HOST, CLUSTER_DIR); regenerate with make_md.sh --force after changing them."
    echo "#   ./sync_cluster.sh push   the files production needs -> \$host:\$dir/<project>/<model directory>/md/"
    echo "#   ./sync_cluster.sh pull   $processed/ and prep/prod/ (without *.nc) <- cluster, then the plots"
    echo
    echo "set -euo pipefail"
    echo
    echo "host='$CLUSTER_HOST'"
    echo "dir='$CLUSTER_DIR'"
    echo
    echo "# What production reads and runs (paths relative to this folder; replica files listed at push)"
    echo "topology='$topology'"
    echo "equil_rst='$equil_rst'"
    cat << 'EOF'

cd "$(dirname "$0")"
if [[ -z $host || -z $dir ]]; then
    echo "CLUSTER_HOST and CLUSTER_DIR are not set: set them in the system config and run make_md.sh --force" >&2
    exit 2
fi
# same layout as here: <dir>/<project>/<model directory>/<model folder>
model_dir=$(dirname "$PWD")
remote=$dir/$(basename "$(dirname "$model_dir")")/$(basename "$model_dir")/$(basename "$PWD")

case "${1:-}" in
    push)
        for f in "$topology" "$equil_rst"; do
            [[ -f $f ]] || { echo "missing $f: run parametrization and preparation first" >&2; exit 2; }
        done
        files=("$topology" "$equil_rst" prep/prod/submit_prod.sh)
        for rep in prep/prod/[0-9]*/; do
            files+=("${rep}prod.mdin" "${rep}run_prod.slurm" "${rep}process_prod.cpptraj")
        done
        echo "Copying the production files to $host:$remote ..."
        ssh "$host" "mkdir -p '$remote'"
        rsync -avR "${files[@]}" "$host:$remote/"    # -R: keep the relative paths
        echo "Done. On the cluster: cd $remote/prep/prod && ./submit_prod.sh"
        ;;
    pull)
        echo "Copying the production results from $host:$remote ..."
        rsync -av --exclude='*.nc' "$host:$remote/prep/prod/" prep/prod/   # raw trajectories stay there
EOF
    echo "        rsync -av \"\$host:\$remote/$processed/\" $processed/"
    echo "$LOCAL_ENV_SETUP" | sed 's/^/        /'
    echo "        echo 'Plotting ...'"
    echo "        $(plot_line) prep/prod/[0-9]* $processed/prod/rmsd $processed/prod/rmsf ||"
    echo "            echo 'some folders had no data files to plot (replicas not run yet?)' >&2"
    cat << 'EOF'
        echo 'Done!'
        ;;
    *)
        echo "Usage: $0 push|pull" >&2
        exit 2
        ;;
esac
EOF
} > sync_cluster.sh
chmod +x sync_cluster.sh

# prep/prod/submit_prod.sh (on the cluster)
mkdir -p prep/prod
{
    echo "#!/bin/bash"
    echo
    source_guard
    echo
    echo "# Submit one SLURM job per production SEGMENT: run_prod.slurm in every numbered replica"
    echo "# folder here (1, 2, ...), or only in the ones given. The segments of a replica are"
    echo "# chained with --dependency=afterok, so segment S+1 starts only when S finished"
    echo "# successfully and continues its coordinates, velocities and clock: one continuous"
    echo "# trajectory per replica, in jobs that each fit the wallclock. Replicas are independent"
    echo "# of each other (different Langevin seeds, ig = -1) and run in parallel."
    echo "#   ./submit_prod.sh              every replica folder, segments 1-SEGMENTS"
    echo "#   ./submit_prod.sh 2 3          only replicas 2 and 3"
    echo "#   ./submit_prod.sh --from 3 1   replica 1, segments 3-SEGMENTS (resume a stopped chain)"
    echo "# Make replicas first by copying the first one: cp -r 1 2"
    echo
    echo "set -euo pipefail"
    echo "cd \"\$(dirname \"\$0\")\""
    echo
    echo "job_name='$SCHED_JOB_NAME'"
    echo "segments=$PROD_ACTIVE_SEGMENTS      # chain length per replica (PROD_ACTIVE_SEGMENTS)"
    cat << 'EOF'

from=1
if [[ ${1:-} == --from ]]; then
    [[ $# -ge 2 ]] || { echo "--from needs a segment number" >&2; exit 2; }
    from=$2
    shift 2
fi
[[ $from =~ ^[0-9]+$ && $from -ge 1 && $from -le $segments ]] ||
    { echo "--from must be a segment number in 1-$segments" >&2; exit 2; }

if [[ $# -gt 0 ]]; then
    reps=("$@")
else
    reps=()
    for d in [0-9]*/; do reps+=("${d%/}"); done
fi
[[ ${#reps[@]} -gt 0 ]] || { echo "no replica folders (1, 2, ...) in $PWD" >&2; exit 2; }

for rep in "${reps[@]}"; do
    [[ -f $rep/run_prod.slurm ]] || { echo "no $rep/run_prod.slurm" >&2; exit 2; }
    dep=''
    for ((seg = from; seg <= segments; seg++)); do
        args=(--parsable -J "${job_name}_rep${rep}_seg${seg}")
        [[ -n $dep ]] && args+=(--dependency=afterok:"$dep")
        dep=$(cd "$rep" && sbatch "${args[@]}" run_prod.slurm "$seg")
        dep=${dep%%;*}      # --parsable prints 'jobid' or 'jobid;cluster'
        echo "replica $rep segment $seg: job $dep"
    done
done
EOF
} > prep/prod/submit_prod.sh
chmod +x prep/prod/submit_prod.sh

echo "cluster scripts written: sync_cluster.sh, prep/prod/submit_prod.sh"
[[ -n $CLUSTER_HOST && -n $CLUSTER_DIR ]] ||
    echo "  (set CLUSTER_HOST and CLUSTER_DIR in the config to use sync_cluster.sh)"
