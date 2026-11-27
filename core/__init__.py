"""
Numerical Simulation Engine for RotaryDryerDesigner v4.2 (Continuous Coffee Bean Rotary Dryer).
Supports Design Mode (required drum length L_req), Rating Mode (fixed drum dimensions D_i, L_drum),
non-linear laboratory curve fitting (Page–Arrhenius), JSON persistence, and Excel/CSV/PDF reporting.
"""

from .config import DryerParams
from .solver_1d import solve_preliminary_sizing, run_axial_solver, run_rating_solver
from .kinetics import (
    fit_thin_layer_models,
    fit_arrhenius_from_lab_curves,
    load_experimental_drying_csv,
)
from .sensitivity import run_parameter_sweep, run_tornado_analysis
from .exporter import (
    export_to_excel,
    export_to_csv,
    export_to_pdf,
    save_material_profile,
    load_material_profile,
    save_project_case,
    load_project_case,
)
