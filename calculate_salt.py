import argparse
from scipy import constants
import numpy

# Construct the argument parser
ap = argparse.ArgumentParser()

# Add the arguments to the parser
ap.add_argument("-v", "--volume", required=True,
   help="Volume in Å^3")
ap.add_argument("-c", "--concentration", required=True,
   help="Target Conc. in mmol")

args = vars(ap.parse_args())

volume = float(args['volume'])
conc = float(args['concentration'])

#convert volume to liters
vol_liters = volume / (10**27)

#convert concentration to atoms/L
conc_atoms = (conc / (10**3)) * constants.Avogadro

conc_ions = vol_liters * conc_atoms
print(conc_ions)

