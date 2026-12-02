import os

"""

Starting with a pdb file in a given directory, create the necessary directories to
store the outputs from different stages in the preparation state into their respective directories.

Calls on template input xml file generated separately

For every system, the directories are organized as follows
system_file
        build
            pdb # Maestro protein prep protocol output (eventually integrate to openmm, also leave copy of job file)
            antechamber # ligand parametrization output files (leave copy of input script)
            tleap # system solvation and other necessary files (leave copy of input script)
            qmrebind
                work_dir_qmrebind
        prep
            key pdb, pqr files and input xml (copy of)
            work_dir_qmrebind qmrebind output directory with reparametrized ligand
            root # directory for running hidr and seekr runs 
"""

def make_nested_file(path):
    """
    Create a series of directories
    """
    try:
        os.makedirs(path, exist_ok=True)
        print(f"Nested directories created: {path}")
    except Exception as e:
        print(f"Error creating directories {path}: {e}")


if __name__ == "__main__":
    # Define file names
    system_name = "./tests/system"
    build_file = system_name + "/build"
    prep_file = system_name + "/prep"

    # Create parent directory with nested directories
    make_nested_file(build_file)
    make_nested_file(prep_file)

    # Create subdirectories within build_file
    build_list = ["pdb", "antechamber", "tleap", "qmrebind"]

    for name in build_list:
        if name == 'pdb':
            nested_name = build_file + '/' + name + '/maestro'
        else:
            nested_name = build_file + '/' + name
        make_nested_file(nested_name)

    prep_file = "./system_file/prep"
