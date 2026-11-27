"""
Main Entry Point for RotaryDryerDesigner v4.2 (Continuous Coffee Bean Rotary Dryer).
Launches the desktop GUI by default, or runs headless CLI verification with --cli.
"""

import sys
from core.config import DryerParams
from core.solver_1d import run_axial_solver, run_rating_solver
from core.sensitivity import run_tornado_analysis


def run_cli_benchmark() -> None:
    params = DryerParams()
    res_co = run_axial_solver(params, flow_mode="co-current")
    res_ct = run_axial_solver(params, flow_mode="counter-current")
    res_rt = run_rating_solver(params, D_i_fixed=3.190, L_drum_fixed=10.90)
    tornado = run_tornado_analysis(params)

    print("=== ROTARY DRYER DESIGNER v4.2 CLI BENCHMARK (ARABICA COFFEE) ===")
    print(f"Design Co-Current      : D_i={res_co['geom']['D_i']:.4f} m, L_req={res_co['L_req']:.4f} m, "
          f"t_res={res_co['t_res_hr']:.2f} h, Ts,max={res_co['T_s_max']:.2f} C, "
          f"Tg,out={res_co['T_g_out']:.2f} C, RH_out={res_co['RH_out']*100:.2f}%, Status={res_co['guardrail']['status']}")
    print(f"Design Counter-Current : D_i={res_ct['geom']['D_i']:.4f} m, L_req={res_ct['L_req']:.4f} m, "
          f"t_res={res_ct['t_res_hr']:.2f} h, Ts,max={res_ct['T_s_max']:.2f} C, "
          f"Tg,out={res_ct['T_g_out']:.2f} C, RH_out={res_ct['RH_out']*100:.2f}%, Status={res_ct['guardrail']['status']}")
    print(f"Rating Fixed Drum      : D_i={res_rt['D_i']:.3f} m, L={res_rt['L_drum']:.2f} m, "
          f"MC_out={res_rt['MC_out_wb_actual']*100:.2f}% w.b., SNI={res_rt['SNI_compliant']}, Status={res_rt['guardrail']['status']}")
    print("\\nTop 3 Tornado Sensitivity Parameters (±20% OAT):")
    for idx, r in enumerate(tornado[:3], start=1):
        print(f"  {idx}. {r['label']}: swing = {r['total_swing_pct']:.2f}%")


if __name__ == "__main__":
    if "--cli" in sys.argv:
        run_cli_benchmark()
    else:
        import tkinter as tk
        from ui.gui import RotaryDryerGUI

        root = tk.Tk()
        app = RotaryDryerGUI(root)
        root.mainloop()
