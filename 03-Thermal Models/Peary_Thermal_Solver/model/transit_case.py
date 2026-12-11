"""TRANS sensitivity across lunar surface shadow entry and recovery."""

from __future__ import annotations

from .case_support import Case, model_with_case_properties


def build_transition_case(model, hours, modes, basis, level):
    """Replay the surface mission with workbook H9 blanket effective emittance."""
    rated = model.power_W
    trans_mli = basis["transition_warm_box_mli_eff"]
    return Case("mission_trans_mli_sensitivity", model_with_case_properties(model, warm_box_mli_eff=trans_mli),
                      hours, modes, rated, "Same 360 mission records with blanket emittance from Case Matrix H9",
                      level, f"Nominal surfaces with warm-box MLI effective emittance {trans_mli:g}")
