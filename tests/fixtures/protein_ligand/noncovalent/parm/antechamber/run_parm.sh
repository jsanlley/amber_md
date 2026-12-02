#!/bin/bash

echo 'Running antechamber...'
antechamber -i LIG.pdb -fi pdb -o LIG.mol2 -fo mol2 -c bcc -s 0 -nc 0 -rn LIG -at gaff
wait

echo 'Running parmchk2...'
parmchk2 -i LIG.mol2 -f mol2 -o LIG.frcmod
echo 'Done!'
