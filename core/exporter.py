"""
Reporting and Persistence Module (v4.2):
- Multi-sheet Excel Workbook Export (.XLSX via OpenPyXL)
- Structured Axial Profile Export (.CSV)
- Material Library & Project Case Serialization (.JSON)
- Automated Multi-Page Engineering PDF Report Generator (.PDF via PdfPages)
"""

import csv
import json
from dataclasses import asdict
from datetime import datetime
from typing import Dict, List
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from matplotlib.figure import Figure
from matplotlib.backends.backend_pdf import PdfPages

from .config import DryerParams


def export_to_excel(
    filepath: str,
    res_co: Dict,
    res_counter: Dict,
    tornado_records: List[Dict],
    sweep_data: Dict,
) -> None:
    """Export design comparison, 1D axial profiles, Tornado sensitivity, and sweeps to Excel."""
    wb = Workbook()
    header_fill = PatternFill(start_color="0F2C59", end_color="0F2C59", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Sheet 1: Design Summary
    ws1 = wb.active
    ws1.title = "Design_Summary"
    headers_1 = ["Parameter", "Unit", "Co-Current", "Counter-Current", "Difference (Counter - Co)"]
    ws1.append(headers_1)
    for cell in ws1[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    rows_1 = [
        ("Quality Guardrail Status", "-", res_co["guardrail"]["status"], res_counter["guardrail"]["status"], "-"),
        ("Axial Numerical Solver", "-", res_co["solver_name"], res_counter["solver_name"], "-"),
        ("Dynamic Filling Degree (phi_eff)", "-", round(res_co["geom"]["phi_eff"], 4), round(res_counter["geom"]["phi_eff"], 4), round(res_counter["geom"]["phi_eff"] - res_co["geom"]["phi_eff"], 4)),
        ("Inner Drum Diameter (D_i)", "m", round(res_co["geom"]["D_i"], 4), round(res_counter["geom"]["D_i"], 4), round(res_counter["geom"]["D_i"] - res_co["geom"]["D_i"], 4)),
        ("Required Drum Length (L_req)", "m", round(res_co["L_req"], 4), round(res_counter["L_req"], 4), round(res_counter["L_req"] - res_co["L_req"], 4)),
        ("Length-to-Diameter Ratio (L_req / D_i)", "-", round(res_co["L_over_D"], 2), round(res_counter["L_over_D"], 2), round(res_counter["L_over_D"] - res_co["L_over_D"], 2)),
        ("Solid Residence Time (t_res)", "h", round(res_co["t_res_hr"], 2), round(res_counter["t_res_hr"], 2), round(res_counter["t_res_hr"] - res_co["t_res_hr"], 2)),
        ("Outlet Coffee Bean Temp (T_s,out)", "degC", round(res_co["T_s_out"], 2), round(res_counter["T_s_out"], 2), round(res_counter["T_s_out"] - res_co["T_s_out"], 2)),
        ("Peak Coffee Bean Temp (T_s,max)", "degC", round(res_co["T_s_max"], 2), round(res_counter["T_s_max"], 2), round(res_counter["T_s_max"] - res_co["T_s_max"], 2)),
        ("Exhaust Gas Temp (T_g,out)", "degC", round(res_co["T_g_out"], 2), round(res_counter["T_g_out"], 2), round(res_counter["T_g_out"] - res_co["T_g_out"], 2)),
        ("Exhaust Relative Humidity (RH_out)", "%", round(res_co["RH_out"] * 100, 2), round(res_counter["RH_out"] * 100, 2), round((res_counter["RH_out"] - res_co["RH_out"]) * 100, 2)),
        ("Final Equilibrium Moisture (X_e,out)", "kg/kg d.b.", round(res_co["X_e_out"], 4), round(res_counter["X_e_out"], 4), round(res_counter["X_e_out"] - res_co["X_e_out"], 4)),
        ("Axial Thermal Efficiency", "%", round(res_co["eta_th"], 2), round(res_counter["eta_th"], 2), round(res_counter["eta_th"] - res_co["eta_th"], 2)),
    ]
    for r in rows_1:
        ws1.append(list(r))

    # Sheet 2: Co-Current Axial Profile
    ws2 = wb.create_sheet("Profile_CoCurrent")
    ws2.append(["z (m)", "X (kg/kg db)", "X_e (kg/kg db)", "Y (kg/kg da)", "T_s (degC)", "T_g (degC)", "T_w (degC)", "RH (%)"])
    for i in range(len(res_co["z"])):
        ws2.append([
            round(float(res_co["z"][i]), 4),
            round(float(res_co["X"][i]), 5),
            round(float(res_co["X_e"][i]), 5),
            round(float(res_co["Y"][i]), 5),
            round(float(res_co["T_s"][i]), 3),
            round(float(res_co["T_g"][i]), 3),
            round(float(res_co["T_w"][i]), 3),
            round(float(res_co["RH"][i] * 100.0), 3),
        ])

    # Sheet 3: Counter-Current Axial Profile
    ws3 = wb.create_sheet("Profile_CounterCurrent")
    ws3.append(["z (m)", "X (kg/kg db)", "X_e (kg/kg db)", "Y (kg/kg da)", "T_s (degC)", "T_g (degC)", "T_w (degC)", "RH (%)"])
    for i in range(len(res_counter["z"])):
        ws3.append([
            round(float(res_counter["z"][i]), 4),
            round(float(res_counter["X"][i]), 5),
            round(float(res_counter["X_e"][i]), 5),
            round(float(res_counter["Y"][i]), 5),
            round(float(res_counter["T_s"][i]), 3),
            round(float(res_counter["T_g"][i]), 3),
            round(float(res_counter["T_w"][i]), 3),
            round(float(res_counter["RH"][i] * 100.0), 3),
        ])

    # Sheet 4: Tornado Sensitivity
    ws4 = wb.create_sheet("Tornado_Sensitivity")
    ws4.append(["Rank", "Parameter", "-20% Value", "Baseline", "+20% Value", "L(-20%) (m)", "L(+20%) (m)", "Delta L(-20%) (%)", "Delta L(+20%) (%)", "Total Swing (%)"])
    for idx, rec in enumerate(tornado_records, start=1):
        ws4.append([
            idx, rec["label"], round(rec["val_low"], 4), round(rec["val_base"], 4), round(rec["val_high"], 4),
            round(rec["L_low"], 3), round(rec["L_high"], 3),
            round(rec["delta_low_pct"], 2), round(rec["delta_high_pct"], 2), round(rec["total_swing_pct"], 2),
        ])

    # Sheet 5: Parameter Sweeps
    ws5 = wb.create_sheet("Parameter_Sweeps")
    ws5.append(["Sweep Type", "Parameter Value", "Flow Mode", "phi_eff", "h_gs (W/m2K)", "L_req (m)", "t_res (h)", "T_s,max (degC)", "Guardrail Status"])
    for item in sweep_data.get("sweep_N_rpm", []):
        ws5.append(["N_rpm (RPM)", item["N_rpm"], item["flow_mode"], round(item["phi_eff"], 4), round(item["h_gs"], 2), round(item["L_req"], 2), round(item["t_res_hr"], 2), round(item["T_s_max"], 2), item["status"]])
    for item in sweep_data.get("sweep_C_gs", []):
        ws5.append(["C_gs (-)", item["C_gs"], item["flow_mode"], round(item["phi_eff"], 4), round(item["h_gs"], 2), round(item["L_req"], 2), round(item["t_res_hr"], 2), round(item["T_s_max"], 2), item["status"]])

    wb.save(filepath)


def export_to_csv(filepath: str, active_res: Dict) -> None:
    """Export 1D axial profile of the active simulation mode to a structured CSV file."""
    with open(filepath, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["z_m", "X_db", "X_e_db", "Y_da", "T_s_C", "T_g_C", "T_w_C", "RH_pct"])
        for i in range(len(active_res["z"])):
            writer.writerow([
                f"{active_res['z'][i]:.4f}",
                f"{active_res['X'][i]:.6f}",
                f"{active_res['X_e'][i]:.6f}",
                f"{active_res['Y'][i]:.6f}",
                f"{active_res['T_s'][i]:.4f}",
                f"{active_res['T_g'][i]:.4f}",
                f"{active_res['T_w'][i]:.4f}",
                f"{active_res['RH'][i]*100.0:.4f}",
            ])


def save_material_profile(filepath: str, params: DryerParams) -> None:
    """Save thermophysical, kinetic, and sorption parameters of a coffee variety to JSON."""
    profile = {
        "material_name": params.material_name,
        "rho_s": params.rho_s,
        "C_ps": params.C_ps,
        "k_s": params.k_s,
        "T_s_limit_C": params.T_s_limit_C,
        "v_g_carryover": params.v_g_carryover,
        "arrhenius_slope": params.arrhenius_slope,
        "arrhenius_intercept": params.arrhenius_intercept,
        "n_P": params.n_P,
        "A_H": params.A_H,
        "B_H": params.B_H,
        "C_H": params.C_H,
    }
    with open(filepath, mode="w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)


def load_material_profile(filepath: str, base_params: DryerParams) -> DryerParams:
    """Load a coffee material profile from JSON and return an updated DryerParams instance."""
    with open(filepath, mode="r", encoding="utf-8") as f:
        data = json.load(f)
    merged = asdict(base_params)
    for k, v in data.items():
        if k in merged:
            merged[k] = v
    return DryerParams(**merged)


def save_project_case(
    filepath: str,
    params: DryerParams,
    res_co: Dict,
    res_counter: Dict,
    tornado_records: List[Dict],
) -> None:
    """Serialize complete project parameters and simulation summary metrics to JSON."""
    payload = {
        "software": "RotaryDryerDesigner_Coffee_v4.2_EN",
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "parameters": asdict(params),
        "summary": {
            "co_current": {
                "D_i": res_co["geom"]["D_i"],
                "L_req": res_co["L_req"],
                "t_res_hr": res_co["t_res_hr"],
                "T_s_max": res_co["T_s_max"],
                "T_g_out": res_co["T_g_out"],
                "RH_out": res_co["RH_out"],
                "status": res_co["guardrail"]["status"],
            },
            "counter_current": {
                "D_i": res_counter["geom"]["D_i"],
                "L_req": res_counter["L_req"],
                "t_res_hr": res_counter["t_res_hr"],
                "T_s_max": res_counter["T_s_max"],
                "T_g_out": res_counter["T_g_out"],
                "RH_out": res_counter["RH_out"],
                "status": res_counter["guardrail"]["status"],
            },
            "tornado_top3": [
                {"label": r["label"], "total_swing_pct": r["total_swing_pct"]}
                for r in tornado_records[:3]
            ],
        },
    }
    with open(filepath, mode="w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def load_project_case(filepath: str) -> DryerParams:
    """Restore simulation parameters from a saved JSON project file."""
    with open(filepath, mode="r", encoding="utf-8") as f:
        payload = json.load(f)
    return DryerParams(**payload["parameters"])


def export_to_pdf(
    filepath: str,
    params: DryerParams,
    res_co: Dict,
    res_counter: Dict,
    tornado_records: List[Dict],
) -> None:
    """
    Generate an automated multi-page A4 engineering PDF report (PdfPages)
    containing design comparison tables, 1D axial profiles, and Tornado sensitivity charts.
    """
    with PdfPages(filepath) as pdf:
        # Page 1: Executive Summary & Comparison Table
        fig1 = Figure(figsize=(8.27, 11.69), dpi=150)
        ax = fig1.add_subplot(1, 1, 1)
        ax.axis("off")

        ax.text(0.05, 0.95, "1D AXIAL ROTARY DRYER DESIGN & SIMULATION REPORT", fontsize=13.5, fontweight="bold", color="#0F2C59")
        ax.text(0.05, 0.925, f"RotaryDryerDesigner v4.2 — {params.material_name}", fontsize=10.5, color="#1D4ED8")
        ax.text(
            0.05, 0.905,
            f"Wet Feed: {params.m_wet_in_kgh:.1f} kg/h | MC: {params.MC_in_wb*100:.1f}% -> {params.MC_out_wb*100:.1f}% w.b. | Tg,in: {params.T_g_in:.1f} °C",
            fontsize=9, color="#334155",
        )

        table_data = [
            ["Performance & Design Metric", "Co-Current", "Counter-Current"],
            ["Quality Guardrail Status", res_co["guardrail"]["status"], res_counter["guardrail"]["status"]],
            ["Dynamic Filling Degree (phi_eff)", f"{res_co['geom']['phi_eff']:.4f}", f"{res_counter['geom']['phi_eff']:.4f}"],
            ["Inner Drum Diameter D_i [m]", f"{res_co['geom']['D_i']:.4f}", f"{res_counter['geom']['D_i']:.4f}"],
            ["Required Drum Length L_req [m]", f"{res_co['L_req']:.4f}", f"{res_counter['L_req']:.4f}"],
            ["Solid Residence Time t_res [h]", f"{res_co['t_res_hr']:.2f}", f"{res_counter['t_res_hr']:.2f}"],
            ["Peak Coffee Temperature Ts,max [°C]", f"{res_co['T_s_max']:.2f}", f"{res_counter['T_s_max']:.2f}"],
            ["Exhaust Gas Temperature Tg,out [°C]", f"{res_co['T_g_out']:.2f}", f"{res_counter['T_g_out']:.2f}"],
            ["Exhaust Relative Humidity [%]", f"{res_co['RH_out']*100:.2f}%", f"{res_counter['RH_out']*100:.2f}%"],
            ["Axial Thermal Efficiency [%]", f"{res_co['eta_th']:.2f}%", f"{res_counter['eta_th']:.2f}%"],
        ]
        tbl = ax.table(cellText=table_data[1:], colLabels=table_data[0], loc="center", bbox=[0.05, 0.42, 0.90, 0.43])
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        for (row, _), cell in tbl.get_celld().items():
            if row == 0:
                cell.set_facecolor("#0F2C59")
                cell.get_text().set_color("white")
                cell.get_text().set_weight("bold")
            elif row % 2 == 0:
                cell.set_facecolor("#F1F5F9")

        ax.text(0.05, 0.36, "Top 3 Tornado Sensitivity Drivers (±20% OAT):", fontsize=10.5, fontweight="bold", color="#0F2C59")
        for idx, rec in enumerate(tornado_records[:3], start=1):
            ax.text(
                0.07, 0.36 - idx * 0.03,
                f"{idx}. {rec['label']}: Swing = {rec['total_swing_pct']:.2f}% (L: {rec['L_low']:.2f} m – {rec['L_high']:.2f} m)",
                fontsize=9, color="#1E293B",
            )

        pdf.savefig(fig1)

        # Page 2: Axial Temperature Profiles & Tornado Chart
        fig2 = Figure(figsize=(8.27, 11.69), dpi=150)
        ax1 = fig2.add_subplot(2, 1, 1)
        ax1.plot(res_co["z"], res_co["T_g"], "r-", label="Gas Tg (Co-Current)")
        ax1.plot(res_counter["z"], res_counter["T_g"], "r--", label="Gas Tg (Counter-Current)")
        ax1.plot(res_co["z"], res_co["T_s"], "b-", linewidth=2, label="Coffee Beans Ts (Co-Current)")
        ax1.plot(res_counter["z"], res_counter["T_s"], "g-", linewidth=2, label="Coffee Beans Ts (Counter-Current)")
        ax1.axhline(params.T_s_limit_C, color="#D97706", linestyle=":", label=f"Quality Limit ({params.T_s_limit_C:.0f} °C)")
        ax1.set_title("Axial Temperature Profiles of Drying Gas and Coffee Beans", fontweight="bold")
        ax1.set_xlabel("Axial Position z (m)")
        ax1.set_ylabel("Temperature (°C)")
        ax1.grid(True, alpha=0.3)
        ax1.legend(fontsize=8)

        ax2 = fig2.add_subplot(2, 1, 2)
        labels = [r["label"] for r in reversed(tornado_records)]
        y_pos = np.arange(len(labels))
        ax2.barh(y_pos, [r["delta_low_pct"] for r in reversed(tornado_records)], color="#2563EB", height=0.55, label="-20% Perturbation")
        ax2.barh(y_pos, [r["delta_high_pct"] for r in reversed(tornado_records)], color="#DC2626", height=0.55, label="+20% Perturbation")
        ax2.axvline(0.0, color="black", linewidth=0.8)
        ax2.set_yticks(y_pos)
        ax2.set_yticklabels(labels, fontsize=8)
        ax2.set_title("Tornado Sensitivity Diagram (±20% OAT) on Required Length L_req", fontweight="bold")
        ax2.set_xlabel("Change in Required Dryer Length (%)")
        ax2.grid(True, axis="x", alpha=0.3)
        ax2.legend(fontsize=8)

        fig2.tight_layout(pad=3.0)
        pdf.savefig(fig2)
