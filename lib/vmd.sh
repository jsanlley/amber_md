#!/bin/bash

# Shared pieces of the VMD files written by viz/make_vmd.sh (one model) and
# viz/make_vmd_project.sh (every model of a project). Source it after lib/common.sh.
# The style follows Javier's saved sessions (projects/vmd-visualization-files): the JSH material
# and display block of vmd_clean.py's header, and the molecule/representation blocks of
# mpro-nirm-vmd/mpro_nirm_dry.vmd, without the save_state boilerplate (clipplanes, all materials,
# macros, viewpoints).
#
#   vmd_header <writer> <vmd_dir>          comment header, '$here' (the .vmd file's folder, written
#                                          as an absolute path), the JSH material, the display
#                                          settings, and the Tcl procs amber_md_reps (draws the
#                                          representations) and amber_md_covalent_ss (secondary
#                                          structure of covalent-ligand systems, see below)
#   vmd_processed_dir <md_dir>             the model's processed/ folder (PROCESSED, which is
#                                          relative to a stage folder), as an absolute path
#   vmd_model_blocks <md_dir> <stage> <vmd_dir> <colorid|cycle>
#                                          the molecule blocks of one model (load_config first):
#                                          equil = one molecule, prod = one molecule per replica.
#                                          cycle = one VIZ_COLORS entry per molecule. Returns 1
#                                          (message on stderr) when the stage has no trajectories.
#   vmd_relpath <path> <dir>               path relative to dir, symlinks kept as they are (so a
#                                          project's md/<model> links stay in the path)

vmd_relpath() {
    realpath -s -m --relative-to="$2" "$1"
}

vmd_header() {
    local writer=$1 vmd_dir=$2
    cat << EOF
# Written by amber_md/$writer. Regenerate rather than edit: the next run overwrites this file.
# Open with:  vmd -e <this file>     (module load vmd/1.9.4a57)
# Files are loaded by paths relative to 'here', this file's folder. It is written out in full
# because 'vmd -e' (and File > Load Visualization State) runs the file line by line with 'play',
# where [info script] is empty. After moving the folder, regenerate or edit this one line.

set here {$vmd_dir}

EOF
    cat << 'EOF'
# --- material JSH (from vmd_clean.py) --------------------------------------------
if {[lsearch [material list] JSH] == -1} { material add JSH }
material change ambient      JSH 0.200000
material change diffuse      JSH 0.890000
material change specular     JSH 0.970000
material change shininess    JSH 1.000000
material change mirror       JSH 0.000000
material change opacity      JSH 1.000000
material change outline      JSH 0.000000
material change outlinewidth JSH 0.000000
material change transmode    JSH 0.000000

# --- display ----------------------------------------------------------------------
display projection   Orthographic
display depthcue     on
display cuemode      Linear
display cuestart     0.500000
display cueend       10.000000
display cuedensity   0.320000
display shadows      on
display ambientocclusion on
display aoambient    0.800000
display aodirect     0.300000

# --- representations of the top molecule ---------------------------------------------
# colorid   ColorID of the protein cartoon
# ligand    residue name drawn as licorice (empty: apo)
# residues  resids drawn as licorice, heavy atoms (empty: none)
proc amber_md_reps {colorid {ligand ""} {residues ""}} {
    mol delrep 0 top

    # protein
    mol representation NewCartoon 0.300000 12.000000 4.500000 0
    mol color ColorID $colorid
    mol selection {protein}
    mol material JSH
    mol addrep top
    mol smoothrep top 0 10
    set rep 1

    # ligand (the covalent custom residue is also part of the cartoon)
    if {$ligand ne ""} {
        mol representation Licorice 0.300000 12.000000 12.000000
        mol color Name
        mol selection "resname $ligand"
        mol material JSH
        mol addrep top
        mol smoothrep top $rep 10
        incr rep
    }

    # highlighted residues (VIZ_RESIDUES)
    if {$residues ne ""} {
        mol representation Licorice 0.300000 12.000000 12.000000
        mol color Type
        mol selection "resid $residues and noh"
        mol material JSH
        mol addrep top
        mol smoothrep top $rep 10
    }
}

# --- secondary structure of covalent-ligand systems ---------------------------------
# VMD's Stride refuses a residue with too many atoms ("too many atoms in residue NRM 145"; the
# covalent custom residue holds the cysteine plus the whole ligand, e.g. 78 atoms for NRM), and
# then the whole molecule gets no secondary structure. Here frame 0 of the protein, each
# <ligand> residue cut to its cysteine atoms and named CYS, goes to a temporary pdb, loaded as a
# temporary molecule so Stride runs on it; its secondary structure is copied onto the full
# molecule residue by residue (same residues, same order), and the copy is deleted. The ligand
# rep is unchanged. As for any molecule, the structure is not recalculated per frame.
# ligand  residue name of the covalent custom residue (LIGAND_NAME)
proc amber_md_covalent_ss {ligand} {
    set mol [molinfo top]
    set cys {N H CA HA CB HB2 HB3 SG C O}

    # frame 0 of the protein, the covalent residues cut to their cysteine atoms, named CYS
    set lig [atomselect $mol "resname $ligand" frame 0]
    set resids [lsort -integer -unique [$lig get resid]]
    set sel [atomselect $mol "(protein and not resname $ligand) or (resname $ligand and name $cys)" frame 0]
    set tmpdir [expr {[info exists ::env(TMPDIR)] ? $::env(TMPDIR) : "/tmp"}]
    set tmp [file join $tmpdir amber_md_ss_[pid]_$mol.pdb]
    $lig set resname CYS
    $sel writepdb $tmp
    $lig set resname $ligand
    $sel delete
    $lig delete

    # Stride on the copy
    set copy [mol new $tmp type pdb waitfor all]
    mol ssrecalc $copy
    set cca [atomselect $copy "name CA"]
    set ss [$cca get structure]
    $cca delete
    mol delete $copy
    file delete $tmp
    mol top $mol

    # copy onto the full molecule, residue by residue
    set fca [atomselect $mol "((protein and not resname $ligand) or resname $ligand) and name CA"]
    set residues [$fca get residue]
    $fca delete
    if {[llength $residues] != [llength $ss]} {
        puts "amber_md: [molinfo $mol get name]: [llength $residues] residues, [llength $ss] in the Stride copy; secondary structure not set"
        return
    }
    foreach r $residues s $ss { set by($r) $s }
    set all [atomselect $mol "residue $residues"]
    set values {}
    foreach r [$all get residue] { lappend values $by($r) }
    $all set structure $values
    $all delete

    set helix 0; set strand 0
    foreach s $ss {
        switch -- $s {
            H - G - I { incr helix }
            E - B     { incr strand }
        }
    }
    puts "amber_md: [molinfo $mol get name]: secondary structure from a copy with $ligand (resid $resids) cut to CYS: $helix helix, $strand strand of [llength $ss] residues"
}

EOF
}

vmd_processed_dir() {
    local md_dir=$1
    case $PROCESSED in
        /*) realpath -s -m "$PROCESSED" ;;
        *)  realpath -s -m "$md_dir/prep/equil/$PROCESSED" ;;   # PROCESSED is relative to a stage folder
    esac
}

# _vmd_molecule <name> <prmtop> <nc> <colorid> <vmd_dir>
_vmd_molecule() {
    local name=$1 prmtop=$2 nc=$3 colorid=$4 vmd_dir=$5
    local ligand=""
    [[ $LIGAND_MODE != none ]] && ligand=$LIGAND_NAME
    echo "# $name"
    echo "mol new [file join \$here $(vmd_relpath "$prmtop" "$vmd_dir")] type parm7 first 0 last -1 step 1 filebonds 1 autobonds 1 waitfor all"
    echo "mol addfile [file join \$here $(vmd_relpath "$nc" "$vmd_dir")] type netcdf first 0 last -1 step 1 filebonds 1 autobonds 1 waitfor all"
    echo "mol rename top $name"
    [[ $LIGAND_MODE == covalent ]] && echo "amber_md_covalent_ss $LIGAND_NAME"
    echo "amber_md_reps $colorid {$ligand} {${VIZ_RESIDUES:-}}"
    echo
}

vmd_model_blocks() {
    local md_dir=$1 stage=$2 vmd_dir=$3 color=$4
    local processed prmtop s=$SYSTEM_NAME
    processed=$(vmd_processed_dir "$md_dir")
    case $DRY_PRMTOP in
        /*) prmtop=$DRY_PRMTOP ;;
        *)  prmtop=$(realpath -s -m "$md_dir/prep/equil/$DRY_PRMTOP") ;;
    esac
    local -a colors
    read -r -a colors <<< "$VIZ_COLORS"
    [[ ${#colors[@]} -gt 0 ]] || colors=(6)

    if [[ ! -f $prmtop ]]; then
        echo "$s: no dry topology yet ($prmtop)" >&2
        return 1
    fi

    case $stage in
        equil)
            local nc=$processed/equil/trajectories/${s}_equil_aligned_dry.nc
            if [[ ! -f $nc ]]; then
                echo "$s: no equilibration trajectory yet ($nc)" >&2
                return 1
            fi
            [[ $color == cycle ]] && color=${colors[0]}
            _vmd_molecule "${s}_equil" "$prmtop" "$nc" "$color" "$vmd_dir"
            ;;
        prod)
            # replica numbers from the file names, in numeric order
            local f n i=0
            local -a reps=()
            for f in "$processed/prod/trajectories/${s}"_rep*_prod_aligned_dry.nc; do
                [[ -f $f ]] || continue
                n=${f##*/}
                n=${n#"${s}"_rep}
                n=${n%_prod_aligned_dry.nc}
                [[ $n =~ ^[0-9]+$ ]] && reps+=("$n")
            done
            if [[ ${#reps[@]} -eq 0 ]]; then
                echo "$s: no production trajectories yet ($processed/prod/trajectories)" >&2
                return 1
            fi
            local c
            for n in $(printf '%s\n' "${reps[@]}" | sort -n); do
                c=$color
                [[ $color == cycle ]] && c=${colors[$((i % ${#colors[@]}))]}
                _vmd_molecule "${s}_rep$n" "$prmtop" \
                    "$processed/prod/trajectories/${s}_rep${n}_prod_aligned_dry.nc" "$c" "$vmd_dir"
                i=$((i + 1))
            done
            ;;
        *)
            echo "stage must be equil or prod: $stage" >&2
            return 1
            ;;
    esac
}
