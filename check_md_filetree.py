import os
import shutil

path = '/net/gpfs-amarolab/jsanlleyhernandez/mpro_md'
systems = ['mpro_apo','mpro_ens','mpro_nirm','mpro_nat']
states = ['monomer','dimer','dimer_asym']
md_files = {'parm':['tleap','antechamber'],
         'prep':['min','heat','equil'],
         'prod':['1','2','3']}

for system in systems:
    system_path = os.path.join(path,system)
    for state in states:
        if system == 'mpro_apo' and state == 'dimer_asym': continue
        state_path = os.path.join(system_path,system+'_'+state)

    for root, dirs, files in os.walk(state_path):
        if bool(files) == False: continue
        else: print(root)