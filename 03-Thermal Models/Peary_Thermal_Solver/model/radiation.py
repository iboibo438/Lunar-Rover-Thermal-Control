"""Face exchange areas, view factors, and solar projection."""

from __future__ import annotations

from math import pi
from typing import TYPE_CHECKING

import numpy as np

from .constants import SURFACE_NAMES
from .geometry import FacePair, Geometry

if TYPE_CHECKING:
    from .thermal_network import Network


def pair_half_exchange(pair: FacePair) -> tuple[float,float]:
    """Return upward and downward pieces of A*F for rays from M to A."""
    nodes, weights = np.polynomial.legendre.leggauss(128)
    w, h, p, g = pair.width_m,pair.cover_height_m,pair.back_height_m,pair.gap_m
    if not (0 < g and 0 < h < p and 0 < pair.exchange_area_m2):
        raise ValueError("Invalid v0.4 aligned parallel-plate geometry.")
    # Integrate lateral separation analytically. Then integrate over vertical
    # separation, with its rectangle-overlap weight, using Gauss-Legendre.
    def integral(lower,upper,depth):
        radius=(upper-lower)/2
        u=(upper+lower)/2+radius*nodes
        distance=np.sqrt(g*g+u*u)
        kernel=g*g*w*np.arctan(w/distance)/(pi*distance**3)
        return float(radius*(weights@(depth(u)*kernel)))
    up=integral(-h,0,lambda u:h+u)
    down=integral(0,p-h,lambda u:h)+integral(p-h,p,lambda u:p-u)
    if abs(up+down-pair.exchange_area_m2)>1e-6:
        raise ValueError("The Array Radiation exchange area needs updating for this geometry.")
    return up,down


def view_factors(geo: Geometry) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    peers = np.zeros((len(geo.area),len(geo.area)))
    ground=(1-geo.normal[:,2])/2
    for pair in geo.pairs:
        m,a=pair.cover,pair.back
        up,down=pair_half_exchange(pair)
        peers[m,a]=pair.exchange_area_m2/geo.area[m]
        peers[a,m]=pair.exchange_area_m2/geo.area[a]
        ground[m]=.5-down/geo.area[m]
        ground[a]=.5-up/geo.area[a]
    space=1-ground-peers.sum(axis=1)
    exchange=geo.area[:,None]*peers
    if (np.min(ground)<0 or np.min(space)<0 or not np.allclose(exchange,exchange.T,atol=1e-12)
            or not np.allclose(ground+space+peers.sum(axis=1),1,atol=1e-12)):
        raise ValueError("Face view factors fail nonnegativity, reciprocity or closure.")
    return peers,ground,space


def sunlight_projection(geo: Geometry, sun: np.ndarray, chassis_projection: float) -> np.ndarray:
    projection=np.maximum(0,geo.normal@sun)
    for pair in geo.pairs:
        for face,height,opposite_height in [(pair.cover,pair.cover_height_m,pair.back_height_m),
                                           (pair.back,pair.back_height_m,pair.cover_height_m)]:
            mu=projection[face]
            if mu<=0:
                continue
            # Shadow of the facing plate projected onto this plate.
            distance=pair.gap_m/mu
            shift_lateral=distance*sun[pair.in_plane_axis]
            shift_up=distance*sun[2]
            overlap_w=max(0,pair.width_m-abs(shift_lateral))
            overlap_h=max(0,min(0,-shift_up)-max(-height,-opposite_height-shift_up))
            projection[face]*=1-overlap_w*overlap_h/geo.area[face]
    projection[-1]=chassis_projection
    return projection


def view_rows(network: Network):
    for i,name in enumerate(SURFACE_NAMES):
        yield {"face":name,"area_m2":float(network.areas[i]),
               "solar_absorptance":float(network.alpha[i]),"IR_emittance":float(network.eps[i]),
               "F_ground":float(network.ground[i]),"F_space":float(network.space[i]),
               "F_rover_total":float(network.peers[i].sum()),
               **{f"F_to_{name}":float(network.peers[i,j]) for j,name in enumerate(SURFACE_NAMES)}}
