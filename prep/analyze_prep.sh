#!/bin/bash
# cpptraj analysis input scripts for analyzing differnet runs (min, heat equil)
# could also be written into the rest of the protocol but for prep at least its better (and more straightforward to have like that anyway)
    cat > min/analyze_min.in << EOF
    mkdir min/dat
    readdata $1_min1.mdout
    writedata dat/min1_energy.dat min1.out[ENERGY] min1.out[GMAX] min1.out[RMS] # energy over steps
    readdata $1_min2.mdout
    writedata dat/min2_energy.dat min2.out[ENERGY] min2.out[GMAX] min2.out[RMS] # energy over steps
    readdata $1_min3.mdout
    writedata dat/min3_energy.dat min3.out[ENERGY] min3.out[GMAX] min3.out[RMS] # energy over steps
    readdata $1_min4.mdout
    writedata dat/min4_energy.dat min4.out[ENERGY] min4.out[GMAX] min4.out[RMS] # energy over steps
    readdata $1_min5.mdout
    writedata dat/min5_energy.dat min5.out[ENERGY] min5.out[GMAX] min5.out[RMS] # energy over steps
    run
    /
EOF

    cat > heat/analyze_heat.in << EOF
    mkdir heat/dat
    parm $1_solvated.prmtop
    trajin $1_rheat.nc
    autoimage
    readdata $1_rheat.mdout name rheat_data
    list datasets
    writedata dat/$1_solvated_rheat_temp.dat rheat_data[TEMP(K)]
    writedata dat/$1_solvated_rheat_press.dat rheat_data[PRESS]
    writedata dat/$1_solvated_rheat_dens.dat rheat_data[Density]
    run
    /
EOF

    cat > equil/analyze_equil.in << EOF
    mkdir equil/dat
    parm $1_solvated.prmtop
    trajin $1_requil.nc
    autoimage
    rms solute :1-*&!@H= reference out dat/rmsd_equil.dat
    /
EOF

module load amber
cpptraj -i analyze_min.in
cpptraj -i analyze_heat.in
cpptraj -i analyze_equil.in
