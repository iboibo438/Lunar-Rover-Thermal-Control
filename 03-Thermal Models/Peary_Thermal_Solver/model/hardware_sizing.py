"""Compatibility imports for the original combined hardware-sizing module."""

from .heater_sizing import PatchSizing, fixed_resistance_patch_power, size_patch
from .radiator_sizing import radiator_heat_flow, radiator_panel_areas

__all__ = [
    "PatchSizing",
    "fixed_resistance_patch_power",
    "radiator_heat_flow",
    "radiator_panel_areas",
    "size_patch",
]
