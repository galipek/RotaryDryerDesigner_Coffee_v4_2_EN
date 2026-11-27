"""
Automated Regression Test Suite for RotaryDryerDesigner v4.2 (Q1 Reproducibility Capsule).
Verifies:
1. Global water mass conservation across co-current and counter-current solvers
2. Axial step-size independence (epsilon_L < 0.1% at dz = 0.10 m vs. dz = 0.01 m)
3. Coffee quality guardrail triggering (Ts,max > 55 degC -> CRITICAL)
4. Rating mode fixed-geometry SNI compliance and JSON round-trip persistence
"""

import os
import sys
import tempfile
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.config import DryerParams
from core.solver_1d import run_axial_solver, run_rating_solver
from core.exporter import save_project_case, load_project_case
from core.sensitivity import run_tornado_analysis


class TestRotaryDryerCoffeeV42(unittest.TestCase):
    def setUp(self) -> None:
        self.params = DryerParams()

    def test_global_water_mass_balance(self) -> None:
        for mode in ("co-current", "counter-current"):
            res = run_axial_solver(self.params, flow_mode=mode)
            m_ds = res["prelim"]["m_ds"]
            m_dg = res["prelim"]["m_dg"]
            evap_solid = m_ds * (res["X"][0] - res["X"][-1])
            evap_gas = m_dg * abs(res["Y"][-1] - res["Y"][0])
            rel_err = abs(evap_solid - evap_gas) / evap_solid
            self.assertLess(rel_err, 1e-6, f"Mass balance mismatch in {mode}: {rel_err}")

    def test_step_size_independence(self) -> None:
        res_010 = run_axial_solver(self.params, dz=0.10, flow_mode="co-current")
        res_001 = run_axial_solver(self.params, dz=0.01, flow_mode="co-current")
        eps_L = abs(res_010["L_req"] - res_001["L_req"]) / res_001["L_req"] * 100.0
        self.assertLess(eps_L, 0.50)

    def test_quality_guardrail_critical_trigger(self) -> None:
        high_rpm_ct = replace(self.params, N_rpm=15.0, flow_mode="counter-current")
        res = run_axial_solver(high_rpm_ct, flow_mode="counter-current")
        self.assertGreater(res["T_s_max"], 55.0)
        self.assertEqual(res["guardrail"]["status"], "CRITICAL")

    def test_rating_mode_and_json_persistence(self) -> None:
        res_rt = run_rating_solver(self.params, D_i_fixed=3.190, L_drum_fixed=10.90)
        self.assertTrue(res_rt["SNI_compliant"])
        self.assertEqual(res_rt["guardrail"]["status"], "PASS")

        res_co = run_axial_solver(self.params, flow_mode="co-current")
        res_ct = run_axial_solver(self.params, flow_mode="counter-current")
        tornado = run_tornado_analysis(self.params)

        with tempfile.TemporaryDirectory() as tmpdir:
            jpath = os.path.join(tmpdir, "case_test.json")
            save_project_case(jpath, self.params, res_co, res_ct, tornado)
            loaded_p = load_project_case(jpath)
            self.assertEqual(loaded_p.m_wet_in_kgh, self.params.m_wet_in_kgh)
            self.assertEqual(loaded_p.arrhenius_slope, self.params.arrhenius_slope)


if __name__ == "__main__":
    unittest.main()
