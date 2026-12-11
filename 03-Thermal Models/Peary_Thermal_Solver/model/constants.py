"""Physical constants and shared node and surface ordering."""

K0 = 273.15
SIGMA = 5.670374419e-8
B, E, W, R, C, A = range(6)
N_HARDWARE = 6
NODE_NAMES = ("B", "E", "W", "R", "C", "A", "M_top", "M_bottom", "M_forward",
              "M_aft", "M_port", "M_starboard")
N_NODES = len(NODE_NAMES)
SURFACE_NAMES = (*NODE_NAMES[6:], "R1", "R2", "R3", "R4", "A_port_front",
                 "A_starboard_front", "A_aft_front", "A_port_back",
                 "A_starboard_back", "A_aft_back", "C_group")
SOLAR_CELLS = slice(10, 13)
