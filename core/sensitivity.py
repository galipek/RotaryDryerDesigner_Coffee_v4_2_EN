"""
Sensitivity Analysis Module:
1. Mechanical Parameter Sweeps (N_rpm and C_gs) comparing Co-Current vs. Counter-Current
2. One-at-a-Time (±20% OAT) Sensitivity Analysis for Tornado Diagrams
"""

from dataclasses import replace
from typing import Dict, List
from .config import DryerParams
from .solver_1d import run_axial_solver


def run_parameter_sweep(params: DryerParams) -> Dict[str, List[Dict]]:
    """Execute parameter sweeps over drum rotational speed N_rpm and flight coefficient C_gs."""
    sweep_n_results = []
    for n_val in params.sweep_N_rpm:
        for mode in ("co-current", "counter-current"):
            p_mod = replace(params, N_rpm=float(n_val), flow_mode=mode)
            res = run_axial_solver(p_mod)
            sweep_n_results.append({
                "N_rpm": float(n_val),
                "flow_mode": mode,
                "phi_eff": res["geom"]["phi_eff"],
                "h_gs": res["conv"]["h_gs"],
                "L_req": res["L_req"],
                "t_res_hr": res["t_res_hr"],
                "T_s_max": res["T_s_max"],
                "status": res["guardrail"]["status"],
            })

    sweep_cgs_results = []
    for c_val in params.sweep_C_gs:
        for mode in ("co-current", "counter-current"):
            p_mod = replace(params, C_gs=float(c_val), flow_mode=mode)
            res = run_axial_solver(p_mod)
            sweep_cgs_results.append({
                "C_gs": float(c_val),
                "flow_mode": mode,
                "phi_eff": res["geom"]["phi_eff"],
                "h_gs": res["conv"]["h_gs"],
                "L_req": res["L_req"],
                "t_res_hr": res["t_res_hr"],
                "T_s_max": res["T_s_max"],
                "status": res["guardrail"]["status"],
            })

    return {
        "sweep_N_rpm": sweep_n_results,
        "sweep_C_gs": sweep_cgs_results,
    }


def run_tornado_analysis(params: DryerParams, perturbation: float = 0.20) -> List[Dict]:
    """Execute One-at-a-Time (±20% OAT) sensitivity ranking on required drum length L_req."""
    base_res = run_axial_solver(params)
    L_base = base_res["L_req"]

    target_fields = [
        ("MC_in_wb", "Initial Moisture (MC_in,wb)"),
        ("drum_slope_deg", "Drum Slope (theta)"),
        ("v_g", "Gas Velocity (v_g)"),
        ("m_wet_in_kgh", "Wet Feed Rate (m_wet,in)"),
        ("T_g_in", "Inlet Gas Temp (T_g,in)"),
        ("C_gs", "Flight Coeff. (C_gs)"),
        ("N_rpm", "Drum Speed (N_rpm)"),
        ("f_loss", "Heat Loss (f_loss)"),
    ]

    records = []
    for attr_name, label in target_fields:
        base_val = float(getattr(params, attr_name))
        low_val = base_val * (1.0 - perturbation)
        high_val = base_val * (1.0 + perturbation)

        if attr_name == "MC_in_wb":
            high_val = min(high_val, 0.85)

        res_low = run_axial_solver(replace(params, **{attr_name: low_val}))
        res_high = run_axial_solver(replace(params, **{attr_name: high_val}))

        L_low = res_low["L_req"]
        L_high = res_high["L_req"]
        delta_low_pct = ((L_low - L_base) / L_base) * 100.0
        delta_high_pct = ((L_high - L_base) / L_base) * 100.0
        total_swing_pct = abs(delta_high_pct - delta_low_pct)

        records.append({
            "param": attr_name,
            "label": label,
            "val_low": low_val,
            "val_base": base_val,
            "val_high": high_val,
            "L_low": L_low,
            "L_high": L_high,
            "delta_low_pct": delta_low_pct,
            "delta_high_pct": delta_high_pct,
            "total_swing_pct": total_swing_pct,
            "Ts_max_low": res_low["T_s_max"],
            "Ts_max_high": res_high["T_s_max"],
            "RH_out_low": res_low["RH_out"],
            "RH_out_high": res_high["RH_out"],
        })

    records.sort(key=lambda r: r["total_swing_pct"], reverse=True)
    return records
