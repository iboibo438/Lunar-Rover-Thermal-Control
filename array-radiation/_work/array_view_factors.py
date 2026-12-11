from math import pi
import numpy as np
from numpy.polynomial.legendre import leggauss


def quadrature(function, low, high, order):
    nodes, weights = leggauss(order)
    radius = (high - low) / 2
    offsets = (high + low) / 2 + radius * nodes
    return radius * np.dot(weights, function(offsets))


def projected_exchange(width, wall_height, back_height, separation, order):
    def kernel(offset):
        distance = np.sqrt(separation**2 + offset**2)
        return separation**2 * width * np.arctan(width / distance) / (pi * distance**3)

    overhang = back_height - wall_height
    rising = quadrature(lambda d: (wall_height + d)*kernel(d), -wall_height, 0, order)
    full = quadrature(lambda d: wall_height*kernel(d), 0, overhang, order)
    falling = quadrature(lambda d: (back_height - d)*kernel(d), overhang, back_height, order)
    return rising + full + falling


for face, width, back, gap in [("Side",1.0,.8,.011), ("Aft",.8,1.0,.013)]:
    exchange = projected_exchange(width, .6, back, gap, 128)
    assert abs(exchange - projected_exchange(width, .6, back, gap, 256)) < 1e-10
    wall_area, back_area = width*.6, width*back
    forward, reverse = exchange/wall_area, exchange/back_area
    assert 0 < forward < 1 and 0 < reverse < 1
    assert abs(wall_area*forward - back_area*reverse) < 1e-12
    print(face, f"{exchange:.12f}", f"{forward:.12f}", f"{reverse:.12f}")
