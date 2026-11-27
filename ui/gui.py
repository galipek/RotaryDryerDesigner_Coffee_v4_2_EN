"""
Desktop Graphical User Interface (GUI) for RotaryDryerDesigner v4.2 (Tkinter + Matplotlib).
Features:
- Dual Simulation Modes: Design Mode (compute L_req) & Rating Mode (fixed D_i, L_drum)
- Laboratory Curve Fitting: Import coffee drying CSV & calibrate Page–Arrhenius parameters
- Structured Tab 3 (Numerical Report & Quality Guardrail):
  * Visual Status Banner Cards (Design Co-Current, Design Counter-Current, Rating Fixed Drum)
  * Clean Multi-Section ttk.Treeview Tables (Design Comparison, Rating Summary, Tornado Ranking, & Kinetic Diagnostics)
  * Formatted Monospace Log View with Horizontal + Vertical Scrollbars & Copy-to-Clipboard
- JSON Material Library & Project Case Persistence + Automated PDF, XLSX, and CSV Export
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Dict, List
import numpy as np

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from core.config import DryerParams
from core.kinetics import (
    generate_reference_kinetics_diagnostics,
    load_experimental_drying_csv,
    fit_arrhenius_from_lab_curves,
)
from core.solver_1d import run_axial_solver, run_rating_solver
from core.sensitivity import run_parameter_sweep, run_tornado_analysis
from core.exporter import (
    export_to_excel,
    export_to_csv,
    export_to_pdf,
    save_material_profile,
    load_material_profile,
    save_project_case,
    load_project_case,
)


class RotaryDryerGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("RotaryDryerDesigner v4.2 — Continuous Coffee Bean Rotary Dryer (Design/Rating, Lab Fit, JSON & PDF)")
        self.root.geometry("1480x900")

        self._configure_styles()

        self.params = DryerParams()
        self.res_co: Dict = {}
        self.res_counter: Dict = {}
        self.res_rating: Dict = {}
        self.tornado_records: List[Dict] = []
        self.sweep_data: Dict = {}
        self.lab_fit_result: Dict = {}
        self._last_report_text: str = ""

        self._build_layout()
        self.run_full_simulation()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Report.Treeview",
            font=("Segoe UI", 9),
            rowheight=24,
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground="#1E293B",
        )
        style.configure(
            "Report.Treeview.Heading",
            font=("Segoe UI", 9, "bold"),
            background="#0F2C59",
            foreground="#FFFFFF",
            relief="flat",
        )
        style.map("Report.Treeview.Heading", background=[("active", "#1D4ED8")])

    def _build_layout(self) -> None:
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        left_frame = ttk.Frame(paned, width=420)
        paned.add(left_frame, weight=0)

        right_frame = ttk.Frame(paned)
        paned.add(right_frame, weight=1)

        self._build_left_controls(left_frame)
        self._build_right_tabs(right_frame)

    def _build_left_controls(self, parent: ttk.Frame) -> None:
        nb_left = ttk.Notebook(parent)
        nb_left.pack(fill=tk.BOTH, expand=True)

        tab_main = ttk.Frame(nb_left, padding=8)
        tab_sweep = ttk.Frame(nb_left, padding=8)
        nb_left.add(tab_main, text="Parameters & Modes")
        nb_left.add(tab_sweep, text="Sweeps & JSON Profiles")

        row = 0
        ttk.Label(tab_main, text="Simulation Mode:", font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w", pady=2)
        self.var_sim_mode = tk.StringVar(value=self.params.sim_mode)
        cb_sim = ttk.Combobox(tab_main, textvariable=self.var_sim_mode, values=["design", "rating"], state="readonly", width=18)
        cb_sim.grid(row=row, column=1, sticky="ew", pady=2)

        row += 1
        ttk.Label(tab_main, text="Gas–Solid Flow Mode:", font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w", pady=2)
        self.var_flow_mode = tk.StringVar(value=self.params.flow_mode)
        cb_flow = ttk.Combobox(tab_main, textvariable=self.var_flow_mode, values=["co-current", "counter-current"], state="readonly", width=18)
        cb_flow.grid(row=row, column=1, sticky="ew", pady=2)

        row += 1
        self.var_dyn_sorption = tk.BooleanVar(value=self.params.enable_dynamic_sorption)
        ttk.Checkbutton(tab_main, text="Dynamic Coffee Sorption Isotherm Xe(T, RH)", variable=self.var_dyn_sorption).grid(row=row, column=0, columnspan=2, sticky="w", pady=1)

        row += 1
        self.var_hydro = tk.BooleanVar(value=self.params.enable_hydro_coupling)
        ttk.Checkbutton(tab_main, text="Hydrodynamic Coupling (N_rpm–Holdup)", variable=self.var_hydro).grid(row=row, column=0, columnspan=2, sticky="w", pady=1)

        self.entries: Dict[str, tk.StringVar] = {}
        fields = [
            ("m_wet_in_kgh", "Wet Feed Capacity [kg/h]:", self.params.m_wet_in_kgh),
            ("MC_in_wb", "Initial Moisture Content (w.b.) [-]:", self.params.MC_in_wb),
            ("MC_out_wb", "Target SNI Moisture (w.b.) [-]:", self.params.MC_out_wb),
            ("T_g_in", "Inlet Drying Gas Temp T_g,in [°C]:", self.params.T_g_in),
            ("T_g_out_est", "Estimated Exhaust Temp [°C]:", self.params.T_g_out_est),
            ("T_s_in", "Inlet Coffee Bean Temp T_s,in [°C]:", self.params.T_s_in),
            ("T_s_limit_C", "Coffee Quality Temp Limit [°C]:", self.params.T_s_limit_C),
            ("v_g", "Superficial Gas Velocity [m/s]:", self.params.v_g),
            ("N_rpm", "Drum Rotational Speed [RPM]:", self.params.N_rpm),
            ("drum_slope_deg", "Drum Inclination Angle [deg]:", self.params.drum_slope_deg),
            ("C_gs", "Lifting Flight Coeff. C_gs [-]:", self.params.C_gs),
            ("D_i_fixed", "[Rating] Fixed Inner Diameter D_i [m]:", self.params.D_i_fixed),
            ("L_drum_fixed", "[Rating] Fixed Drum Length L [m]:", self.params.L_drum_fixed),
            ("arrhenius_slope", "Arrhenius Slope (-Ea/R) [K]:", self.params.arrhenius_slope),
            ("arrhenius_intercept", "Arrhenius Intercept (ln A0) [-]:", self.params.arrhenius_intercept),
            ("n_P", "Page Model Exponent n_P [-]:", self.params.n_P),
            ("dz", "Axial Step Size dz [m]:", self.params.dz),
        ]

        for attr, label_txt, default_val in fields:
            row += 1
            ttk.Label(tab_main, text=label_txt).grid(row=row, column=0, sticky="w", pady=1)
            var = tk.StringVar(value=str(default_val))
            self.entries[attr] = var
            ttk.Entry(tab_main, textvariable=var, width=15).grid(row=row, column=1, sticky="ew", pady=1)

        # Tab 2: Custom Sweeps & JSON Persistence
        ttk.Label(tab_sweep, text="Drum Rotational Speed Sweep List N_rpm:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 2))
        self.var_sweep_n = tk.StringVar(value=", ".join(str(x) for x in self.params.sweep_N_rpm))
        ttk.Entry(tab_sweep, textvariable=self.var_sweep_n).pack(fill=tk.X, pady=(0, 8))

        ttk.Label(tab_sweep, text="Lifting Flight Coefficient Sweep List C_gs:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 2))
        self.var_sweep_cgs = tk.StringVar(value=", ".join(str(x) for x in self.params.sweep_C_gs))
        ttk.Entry(tab_sweep, textvariable=self.var_sweep_cgs).pack(fill=tk.X, pady=(0, 12))

        ttk.Separator(tab_sweep, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
        ttk.Label(tab_sweep, text="Material Library & Project Case Management (JSON):", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=4)
        ttk.Button(tab_sweep, text="Save Coffee Material Profile (.JSON)", command=self.on_save_material).pack(fill=tk.X, pady=2)
        ttk.Button(tab_sweep, text="Load Coffee Material Profile (.JSON)", command=self.on_load_material).pack(fill=tk.X, pady=2)
        ttk.Button(tab_sweep, text="Save Complete Project Case (.JSON)", command=self.on_save_project).pack(fill=tk.X, pady=2)
        ttk.Button(tab_sweep, text="Load Complete Project Case (.JSON)", command=self.on_load_project).pack(fill=tk.X, pady=2)

        # Action Buttons
        btn_frame = ttk.Frame(parent, padding=(4, 6))
        btn_frame.pack(fill=tk.X)

        ttk.Button(btn_frame, text="Run Simulation (Design / Rating)", command=self.run_full_simulation).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="Import Lab CSV & Fit Coffee Kinetics", command=self.on_fit_lab_csv).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="Export Engineering Report (.PDF)", command=self.on_export_pdf).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="Export Excel Workbook (.XLSX)", command=self.on_export_excel).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="Export Axial Profile (.CSV)", command=self.on_export_csv).pack(fill=tk.X, pady=2)

    def _build_right_tabs(self, parent: ttk.Frame) -> None:
        nb_right = ttk.Notebook(parent)
        nb_right.pack(fill=tk.BOTH, expand=True)

        self.tab_kinetics = ttk.Frame(nb_right)
        self.tab_profiles = ttk.Frame(nb_right)
        self.tab_report = ttk.Frame(nb_right, padding=8)

        nb_right.add(self.tab_kinetics, text="1. Drying Curves, Lab Fit & Arrhenius")
        nb_right.add(self.tab_profiles, text="2. Axial Profiles (Design/Rating) & Tornado")
        nb_right.add(self.tab_report, text="3. Numerical Report & Quality Guardrail")

        # Tab 1: Kinetics
        self.fig_kin = Figure(figsize=(10, 5.5), dpi=100)
        self.canvas_kin = FigureCanvasTkAgg(self.fig_kin, master=self.tab_kinetics)
        self.canvas_kin.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        NavigationToolbar2Tk(self.canvas_kin, self.tab_kinetics)

        # Tab 2: Profiles & Tornado
        self.fig_prof = Figure(figsize=(10.5, 6.8), dpi=100)
        self.canvas_prof = FigureCanvasTkAgg(self.fig_prof, master=self.tab_profiles)
        self.canvas_prof.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        NavigationToolbar2Tk(self.canvas_prof, self.tab_profiles)

        # Tab 3: Structured Numerical Report & Quality Guardrail
        self._build_structured_report_tab(self.tab_report)

    def _build_structured_report_tab(self, parent: ttk.Frame) -> None:
        """
        Build a clean, readable, structured layout for Tab 3:
        1. Top Guardrail Status Summary Cards (Co-Current, Counter-Current, Rating Mode)
        2. Sub-notebook separating:
           - Sub-tab A: Design Comparison & Rating Evaluation (Structured Treeview Tables)
           - Sub-tab B: Tornado Sensitivity (±20% OAT) & Page–Arrhenius Diagnostics
           - Sub-tab C: Formatted Plain-Text Log (with Copy to Clipboard & X/Y Scrollbars)
        """
        # Top Header & Guardrail Status Banner Cards
        top_bar = ttk.Frame(parent)
        top_bar.pack(fill=tk.X, pady=(0, 8))

        title_row = ttk.Frame(top_bar)
        title_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(
            title_row,
            text="NUMERICAL SIMULATION REPORT & COFFEE QUALITY GUARDRAIL VALIDATION",
            font=("Segoe UI", 11, "bold"),
            foreground="#0F2C59",
        ).pack(side=tk.LEFT)

        ttk.Button(
            title_row,
            text="Copy Full Report to Clipboard",
            command=self.on_copy_report_clipboard,
        ).pack(side=tk.RIGHT)

        cards_frame = ttk.Frame(top_bar)
        cards_frame.pack(fill=tk.X)
        cards_frame.columnconfigure(0, weight=1)
        cards_frame.columnconfigure(1, weight=1)
        cards_frame.columnconfigure(2, weight=1)

        self.card_co = self._create_status_card(cards_frame, col=0, title="DESIGN MODE: CO-CURRENT")
        self.card_ct = self._create_status_card(cards_frame, col=1, title="DESIGN MODE: COUNTER-CURRENT")
        self.card_rt = self._create_status_card(cards_frame, col=2, title="RATING MODE: FIXED DRUM")

        # Sub-notebook for clean tabular separation without cramped scrolling
        sub_nb = ttk.Notebook(parent)
        sub_nb.pack(fill=tk.BOTH, expand=True)

        sub_design = ttk.Frame(sub_nb, padding=6)
        sub_sens = ttk.Frame(sub_nb, padding=6)
        sub_raw = ttk.Frame(sub_nb, padding=6)

        sub_nb.add(sub_design, text="Design & Rating Summary Tables")
        sub_nb.add(sub_sens, text="Tornado Sensitivity & Kinetic Fit Table")
        sub_nb.add(sub_raw, text="Formatted Text Report (Log)")

        # --- Sub-tab A: Design Comparison + Rating Evaluation ---
        lbl_d = ttk.Label(
            sub_design,
            text="1. Design Mode Comparison (Co-Current vs. Counter-Current) & Global 0D Balances",
            font=("Segoe UI", 10, "bold"),
            foreground="#0F2C59",
        )
        lbl_d.pack(anchor="w", pady=(0, 3))

        design_cols = ("metric", "unit", "co_val", "ct_val", "diff_val")
        self.tree_design = self._create_treeview(
            sub_design,
            columns=design_cols,
            headings=("Design & Performance Metric", "Unit", "Co-Current", "Counter-Current", "Difference (Counter − Co)"),
            widths=(290, 85, 130, 140, 180),
            anchors=("w", "center", "e", "e", "e"),
            height=13,
        )

        lbl_r = ttk.Label(
            sub_design,
            text="2. Fixed-Geometry Rating Mode Evaluation (Existing Plant Drum Check)",
            font=("Segoe UI", 10, "bold"),
            foreground="#0F2C59",
        )
        lbl_r.pack(anchor="w", pady=(8, 3))

        rating_cols = ("r_metric", "r_val", "r_target", "r_status")
        self.tree_rating = self._create_treeview(
            sub_design,
            columns=rating_cols,
            headings=("Rating Evaluation Metric", "Simulated Value", "Design / SNI Criterion", "Compliance"),
            widths=(290, 160, 210, 165),
            anchors=("w", "e", "center", "center"),
            height=6,
        )

        # --- Sub-tab B: Tornado Sensitivity & Kinetics Table ---
        lbl_t = ttk.Label(
            sub_sens,
            text="3. One-at-a-Time (±20% OAT) Tornado Sensitivity Ranking (Active Design Mode)",
            font=("Segoe UI", 10, "bold"),
            foreground="#0F2C59",
        )
        lbl_t.pack(anchor="w", pady=(0, 3))

        tor_cols = ("rank", "param", "v_low", "v_base", "v_high", "l_low", "l_high", "swing", "ts_hi")
        self.tree_tornado = self._create_treeview(
            sub_sens,
            columns=tor_cols,
            headings=("Rank", "Parameter", "−20% Input", "Baseline", "+20% Input", "L(−20%) [m]", "L(+20%) [m]", "Total Swing [%]", "Ts,max(+20%) [°C]"),
            widths=(50, 200, 85, 85, 85, 90, 90, 105, 115),
            anchors=("center", "w", "e", "e", "e", "e", "e", "e", "e"),
            height=8,
        )

        lbl_k = ttk.Label(
            sub_sens,
            text="4. Page–Arrhenius Thin-Layer Kinetic Parameterization Across Reference Temperatures",
            font=("Segoe UI", 10, "bold"),
            foreground="#0F2C59",
        )
        lbl_k.pack(anchor="w", pady=(8, 3))

        kin_cols = ("temp_c", "temp_k", "inv_t", "k_p", "ln_k", "n_p")
        self.tree_kinetics = self._create_treeview(
            sub_sens,
            columns=kin_cols,
            headings=("Temperature [°C]", "Abs. Temp [K]", "1000 / T [1/K]", "Page Constant k_P [s^−nP]", "ln(k_P) [-]", "Page Exponent n_P [-]"),
            widths=(130, 130, 130, 180, 130, 140),
            anchors=("center", "center", "e", "e", "e", "e"),
            height=7,
        )

        # --- Sub-tab C: Formatted Plain-Text Report (with Horizontal & Vertical Scrollbars) ---
        txt_container = ttk.Frame(sub_raw)
        txt_container.pack(fill=tk.BOTH, expand=True)

        self.txt_report = tk.Text(
            txt_container,
            font=("Consolas", 10),
            wrap=tk.NONE,
            padx=12,
            pady=10,
            background="#F8FAFC",
            foreground="#0F172A",
            relief=tk.SOLID,
            borderwidth=1,
        )
        scroll_y = ttk.Scrollbar(txt_container, orient=tk.VERTICAL, command=self.txt_report.yview)
        scroll_x = ttk.Scrollbar(txt_container, orient=tk.HORIZONTAL, command=self.txt_report.xview)
        self.txt_report.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.txt_report.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    def _create_status_card(self, parent: ttk.Frame, col: int, title: str) -> Dict:
        card = tk.Frame(parent, bg="#F1F5F9", bd=1, relief=tk.SOLID, padx=10, pady=7)
        card.grid(row=0, column=col, sticky="nsew", padx=4)

        lbl_title = tk.Label(card, text=title, font=("Segoe UI", 9, "bold"), bg="#F1F5F9", fg="#475569", anchor="w")
        lbl_title.pack(fill=tk.X)

        badge_row = tk.Frame(card, bg="#F1F5F9")
        badge_row.pack(fill=tk.X, pady=(3, 2))

        lbl_badge = tk.Label(
            badge_row,
            text="PASS",
            font=("Segoe UI", 10, "bold"),
            bg="#DCFCE7",
            fg="#166534",
            padx=8,
            pady=1,
        )
        lbl_badge.pack(side=tk.LEFT)

        lbl_headline = tk.Label(
            badge_row,
            text="L = 12.31 m | Ts,max = 31.2 °C",
            font=("Segoe UI", 9, "bold"),
            bg="#F1F5F9",
            fg="#0F2C59",
            padx=8,
        )
        lbl_headline.pack(side=tk.LEFT)

        lbl_detail = tk.Label(
            card,
            text="All thermal and psychrometric criteria satisfied.",
            font=("Segoe UI", 8),
            bg="#F1F5F9",
            fg="#334155",
            anchor="w",
            wraplength=310,
            justify=tk.LEFT,
        )
        lbl_detail.pack(fill=tk.X)

        return {"badge": lbl_badge, "headline": lbl_headline, "detail": lbl_detail}

    def _update_status_card(self, card: Dict, status: str, headline: str, detail: str) -> None:
        palette = {
            "PASS": ("#DCFCE7", "#166534"),
            "WARNING": ("#FEF3C7", "#92400E"),
            "CRITICAL": ("#FEE2E2", "#991B1B"),
        }
        bg_b, fg_b = palette.get(status, ("#E2E8F0", "#1E293B"))
        card["badge"].configure(text=status, bg=bg_b, fg=fg_b)
        card["headline"].configure(text=headline)
        card["detail"].configure(text=detail)

    def _create_treeview(
        self,
        parent: ttk.Frame,
        columns: tuple,
        headings: tuple,
        widths: tuple,
        anchors: tuple,
        height: int = 10,
    ) -> ttk.Treeview:
        wrap = ttk.Frame(parent)
        wrap.pack(fill=tk.BOTH, expand=True)

        tree = ttk.Treeview(wrap, columns=columns, show="headings", height=height, style="Report.Treeview")
        tree.tag_configure("odd", background="#FFFFFF")
        tree.tag_configure("even", background="#F8FAFC")
        tree.tag_configure("pass_row", background="#F0FDF4", foreground="#166534")
        tree.tag_configure("crit_row", background="#FEF2F2", foreground="#991B1B")

        for col, head, w, anc in zip(columns, headings, widths, anchors):
            tree.heading(col, text=head)
            tree.column(col, width=w, minwidth=60, anchor=anc, stretch=True)

        vsb = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        return tree

    def _sync_ui_from_params(self, p: DryerParams) -> None:
        self.var_sim_mode.set(p.sim_mode)
        self.var_flow_mode.set(p.flow_mode)
        self.var_dyn_sorption.set(p.enable_dynamic_sorption)
        self.var_hydro.set(p.enable_hydro_coupling)
        for attr, var in self.entries.items():
            var.set(str(getattr(p, attr)))
        self.var_sweep_n.set(", ".join(str(x) for x in p.sweep_N_rpm))
        self.var_sweep_cgs.set(", ".join(str(x) for x in p.sweep_C_gs))

    def _read_params_from_ui(self) -> DryerParams:
        kwargs = {
            "sim_mode": self.var_sim_mode.get(),
            "flow_mode": self.var_flow_mode.get(),
            "enable_dynamic_sorption": bool(self.var_dyn_sorption.get()),
            "enable_hydro_coupling": bool(self.var_hydro.get()),
        }
        for attr, var in self.entries.items():
            kwargs[attr] = float(var.get())
        kwargs["sweep_N_rpm"] = [float(x.strip()) for x in self.var_sweep_n.get().split(",") if x.strip()]
        kwargs["sweep_C_gs"] = [float(x.strip()) for x in self.var_sweep_cgs.get().split(",") if x.strip()]
        p = DryerParams(**kwargs)
        p.validate()
        return p

    def run_full_simulation(self) -> None:
        try:
            self.params = self._read_params_from_ui()
            self.res_co = run_axial_solver(self.params, flow_mode="co-current")
            self.res_counter = run_axial_solver(self.params, flow_mode="counter-current")
            self.res_rating = run_rating_solver(self.params)
            self.tornado_records = run_tornado_analysis(self.params, perturbation=0.20)
            self.sweep_data = run_parameter_sweep(self.params)

            self._render_kinetics_plot()
            self._render_profiles_and_tornado()
            self._render_text_report()
        except Exception as exc:
            messagebox.showerror("Simulation Error", f"Solver execution failed:\n{exc}")

    def on_fit_lab_csv(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Laboratory Drying CSV", "*.csv")])
        if not path:
            return
        try:
            datasets = load_experimental_drying_csv(path)
            self.lab_fit_result = fit_arrhenius_from_lab_curves(datasets)
            self.entries["arrhenius_slope"].set(f"{self.lab_fit_result['arrhenius_slope']:.2f}")
            self.entries["arrhenius_intercept"].set(f"{self.lab_fit_result['arrhenius_intercept']:.4f}")
            self.entries["n_P"].set(f"{self.lab_fit_result['n_P_mean']:.4f}")
            messagebox.showinfo(
                "Curve Fitting Successful",
                f"Calibrated Coffee Page–Arrhenius Parameters:\n"
                f"Slope = {self.lab_fit_result['arrhenius_slope']:.2f} K\n"
                f"Intercept = {self.lab_fit_result['arrhenius_intercept']:.4f}\n"
                f"Mean n_P = {self.lab_fit_result['n_P_mean']:.4f} (Ea = {self.lab_fit_result['E_a_kJ_mol']:.2f} kJ/mol)",
            )
            self.run_full_simulation()
        except Exception as exc:
            messagebox.showerror("Curve Fitting Error", str(exc))

    def _render_kinetics_plot(self) -> None:
        self.fig_kin.clear()
        diag, _ = generate_reference_kinetics_diagnostics(self.params)

        ax1 = self.fig_kin.add_subplot(1, 2, 1)
        for t_c, curve in diag["curves"].items():
            ax1.plot(diag["t_grid"], curve, label=f"{int(t_c)} °C")
        ax1.set_title("Thin-Layer Drying Curves (Page Model)")
        ax1.set_xlabel("Time (s)")
        ax1.set_ylabel("Moisture Fraction X (kg/kg d.b.)")
        ax1.grid(True, alpha=0.3)
        ax1.legend(fontsize=8, ncol=2)

        ax2 = self.fig_kin.add_subplot(1, 2, 2)
        ax2.scatter(diag["inv_T"] * 1e3, diag["ln_k"], color="#1f77b4", label="Test Temperatures")
        ax2.plot(
            diag["inv_T"] * 1e3, diag["ln_k"], color="#d95f02", linewidth=2,
            label=f"ln(k) = {self.params.arrhenius_slope:.0f}(1/T) + {self.params.arrhenius_intercept:.3f}",
        )
        ax2.set_title(f"Arrhenius Linear Fit (Ea = {diag['E_a_kJ_mol']:.2f} kJ/mol)")
        ax2.set_xlabel("1000 / T (1/K)")
        ax2.set_ylabel("ln(k_P)")
        ax2.grid(True, alpha=0.3)
        ax2.legend()

        self.fig_kin.tight_layout()
        self.canvas_kin.draw()

    def _render_profiles_and_tornado(self) -> None:
        self.fig_prof.clear()
        if self.params.sim_mode == "rating":
            active = self.res_rating
            mode_tag = f"RATING ({self.params.D_i_fixed:.2f}m x {self.params.L_drum_fixed:.2f}m)"
        else:
            active = self.res_co if self.params.flow_mode == "co-current" else self.res_counter
            mode_tag = f"DESIGN {self.params.flow_mode.upper()}"
        status = active["guardrail"]["status"]

        ax1 = self.fig_prof.add_subplot(2, 2, 1)
        ax1.plot(active["z"], active["T_g"], label="Gas T_g(z)", color="#d62728", linewidth=2)
        ax1.plot(active["z"], active["T_w"], label="Inner Wall T_w(z)", color="#7f7f7f", linestyle="--")
        ax1.plot(active["z"], active["T_s"], label="Coffee Beans T_s(z)", color="#1f77b4", linewidth=2)
        ax1.axhline(self.params.T_s_limit_C, color="#ff7f0e", linestyle=":", linewidth=1.8, label=f"Quality Limit ({self.params.T_s_limit_C:.0f} °C)")
        ax1.set_title(f"(a) Thermal Profile — {mode_tag} [{status}]", fontsize=9.5)
        ax1.set_xlabel("Axial Position z (m)")
        ax1.set_ylabel("Temperature (°C)")
        ax1.grid(True, alpha=0.3)
        ax1.legend(fontsize=8)

        ax2 = self.fig_prof.add_subplot(2, 2, 2)
        ax2_r = ax2.twinx()
        l1 = ax2.plot(active["z"], active["X"], label="Moisture X(z)", color="#2ca02c", linewidth=2)
        l2 = ax2.plot(active["z"], active["X_e"], label="Equilibrium X_e(z)", color="#8c564b", linestyle="--")
        l3 = ax2_r.plot(active["z"], active["RH"] * 100.0, label="Air RH (%)", color="#9467bd", linestyle="-.")
        ax2.set_title("(b) Moisture X(z), Sorption X_e(z) & RH(z)", fontsize=9.5)
        ax2.set_xlabel("Axial Position z (m)")
        ax2.set_ylabel("Moisture Content (kg/kg d.b.)")
        ax2_r.set_ylabel("Relative Humidity (%)")
        ax2.grid(True, alpha=0.3)
        lines = l1 + l2 + l3
        ax2.legend(lines, [l.get_label() for l in lines], fontsize=8, loc="upper right")

        ax3 = self.fig_prof.add_subplot(2, 2, 3)
        sw_n = self.sweep_data["sweep_N_rpm"]
        ax3.plot([r["N_rpm"] for r in sw_n if r["flow_mode"] == "co-current"],
                 [r["L_req"] for r in sw_n if r["flow_mode"] == "co-current"], "o-", label="Co-Current L_req")
        ax3.plot([r["N_rpm"] for r in sw_n if r["flow_mode"] == "counter-current"],
                 [r["L_req"] for r in sw_n if r["flow_mode"] == "counter-current"], "s--", label="Counter-Current L_req")
        ax3.set_title("(c) Required Length vs. Drum Speed (N_rpm)", fontsize=9.5)
        ax3.set_xlabel("Drum Rotational Speed (RPM)")
        ax3.set_ylabel("Required Drum Length L_req (m)")
        ax3.grid(True, alpha=0.3)
        ax3.legend(fontsize=8)

        ax4 = self.fig_prof.add_subplot(2, 2, 4)
        labels = [r["label"] for r in reversed(self.tornado_records)]
        y_pos = np.arange(len(labels))
        ax4.barh(y_pos, [r["delta_low_pct"] for r in reversed(self.tornado_records)], color="#4e79a7", height=0.55, label="-20%")
        ax4.barh(y_pos, [r["delta_high_pct"] for r in reversed(self.tornado_records)], color="#e15759", height=0.55, label="+20%")
        ax4.axvline(0.0, color="black", linewidth=0.9)
        ax4.set_yticks(y_pos)
        ax4.set_yticklabels(labels, fontsize=8)
        ax4.set_title("(d) Tornado Sensitivity Analysis (±20% OAT)", fontsize=9.5)
        ax4.set_xlabel("Change in Required Length ΔL_req (%)")
        ax4.grid(True, axis="x", alpha=0.3)
        ax4.legend(fontsize=8)

        self.fig_prof.tight_layout()
        self.canvas_prof.draw()

    def _render_text_report(self) -> None:
        """Populate Tab 3 status cards, structured Treeview tables, and formatted monospace log."""
        # 1. Update Status Cards
        co_st = self.res_co["guardrail"]["status"]
        ct_st = self.res_counter["guardrail"]["status"]
        rt_st = self.res_rating["guardrail"]["status"]

        self._update_status_card(
            self.card_co,
            co_st,
            f"L = {self.res_co['L_req']:.2f} m | Ts,max = {self.res_co['T_s_max']:.2f} °C",
            "; ".join(self.res_co["guardrail"]["reasons"]),
        )
        self._update_status_card(
            self.card_ct,
            ct_st,
            f"L = {self.res_counter['L_req']:.2f} m | Ts,max = {self.res_counter['T_s_max']:.2f} °C",
            "; ".join(self.res_counter["guardrail"]["reasons"]),
        )
        self._update_status_card(
            self.card_rt,
            rt_st,
            f"MC_out = {self.res_rating['MC_out_wb_actual']*100:.2f}% w.b. | Ts,max = {self.res_rating['T_s_max']:.2f} °C",
            "; ".join(self.res_rating["guardrail"]["reasons"]),
        )

        # 2. Populate Design Mode Comparison Treeview
        for item in self.tree_design.get_children():
            self.tree_design.delete(item)

        prelim = self.res_co["prelim"]
        d_rows = [
            ("Quality Guardrail Status", "-", co_st, ct_st, "Both Safe (<= 55 °C)" if co_st == "PASS" and ct_st == "PASS" else "Check Alert"),
            ("Axial Numerical Solver", "-", self.res_co["solver_name"], self.res_counter["solver_name"], "-"),
            ("Dry Solid Flow Rate (m_ds)", "kg/h", f"{prelim['m_ds']*3600:.2f}", f"{prelim['m_ds']*3600:.2f}", "0.00"),
            ("Water Evaporation Load (m_evap)", "kg/h", f"{prelim['m_evap']*3600:.2f}", f"{prelim['m_evap']*3600:.2f}", "0.00"),
            ("Total Process Heat Duty (Q_process)", "kW", f"{prelim['Q_process_kW']:.2f}", f"{prelim['Q_process_kW']:.2f}", "0.00"),
            ("Dry Drying-Gas Flow Rate (m_dg)", "kg/s", f"{prelim['m_dg']:.2f}", f"{prelim['m_dg']:.2f}", "0.00"),
            ("Dynamic Filling Degree (phi_eff)", "-", f"{self.res_co['geom']['phi_eff']:.4f}", f"{self.res_counter['geom']['phi_eff']:.4f}", f"{self.res_counter['geom']['phi_eff'] - self.res_co['geom']['phi_eff']:+.4f}"),
            ("Inner Drum Diameter (D_i)", "m", f"{self.res_co['geom']['D_i']:.4f}", f"{self.res_counter['geom']['D_i']:.4f}", f"{self.res_counter['geom']['D_i'] - self.res_co['geom']['D_i']:+.4f}"),
            ("Required Drum Length (L_req)", "m", f"{self.res_co['L_req']:.4f}", f"{self.res_counter['L_req']:.4f}", f"{self.res_counter['L_req'] - self.res_co['L_req']:+.4f}"),
            ("Length-to-Diameter Ratio (L_req / D_i)", "-", f"{self.res_co['L_over_D']:.2f}", f"{self.res_counter['L_over_D']:.2f}", f"{self.res_counter['L_over_D'] - self.res_co['L_over_D']:+.2f}"),
            ("Solid Residence Time (t_res)", "h", f"{self.res_co['t_res_hr']:.2f}", f"{self.res_counter['t_res_hr']:.2f}", f"{self.res_counter['t_res_hr'] - self.res_co['t_res_hr']:+.2f}"),
            ("Outlet Coffee Bean Temp (T_s,out)", "°C", f"{self.res_co['T_s_out']:.2f}", f"{self.res_counter['T_s_out']:.2f}", f"{self.res_counter['T_s_out'] - self.res_co['T_s_out']:+.2f}"),
            ("Peak Coffee Bean Temp (T_s,max)", "°C", f"{self.res_co['T_s_max']:.2f}", f"{self.res_counter['T_s_max']:.2f}", f"{self.res_counter['T_s_max'] - self.res_co['T_s_max']:+.2f}"),
            ("Exhaust Gas Temp (T_g,out)", "°C", f"{self.res_co['T_g_out']:.2f}", f"{self.res_counter['T_g_out']:.2f}", f"{self.res_counter['T_g_out'] - self.res_co['T_g_out']:+.2f}"),
            ("Exhaust Relative Humidity (RH_out)", "%", f"{self.res_co['RH_out']*100:.2f}", f"{self.res_counter['RH_out']*100:.2f}", f"{(self.res_counter['RH_out'] - self.res_co['RH_out'])*100:+.2f}"),
            ("Final Equilibrium Moisture (X_e,out)", "kg/kg d.b.", f"{self.res_co['X_e_out']:.4f}", f"{self.res_counter['X_e_out']:.4f}", f"{self.res_counter['X_e_out'] - self.res_co['X_e_out']:+.4f}"),
            ("Axial Thermal Efficiency (eta_th)", "%", f"{self.res_co['eta_th']:.2f}", f"{self.res_counter['eta_th']:.2f}", f"{self.res_counter['eta_th'] - self.res_co['eta_th']:+.2f}"),
        ]
        for idx, row_vals in enumerate(d_rows):
            tag = "even" if idx % 2 == 0 else "odd"
            if idx == 0:
                tag = "pass_row" if (co_st == "PASS" and ct_st == "PASS") else "crit_row"
            self.tree_design.insert("", tk.END, values=row_vals, tags=(tag,))

        # 3. Populate Fixed-Geometry Rating Mode Treeview
        for item in self.tree_rating.get_children():
            self.tree_rating.delete(item)

        rt = self.res_rating
        sni_ok = rt["SNI_compliant"]
        temp_ok = rt["T_s_max"] <= self.params.T_s_limit_C
        rh_ok = rt["RH_out"] < 1.0
        vg_ok = rt["v_g_actual"] < self.params.v_g_carryover

        r_rows = [
            ("Fixed Drum Dimensions (D_i x L_drum)", f"{rt['D_i']:.3f} m x {rt['L_drum']:.3f} m ({rt['flow_mode']})", "Existing Plant Geometry", "LOCKED"),
            ("Actual Outlet Moisture Content (w.b.)", f"{rt['MC_out_wb_actual']*100:.2f} % w.b.", f"<= {self.params.MC_out_wb*100:.1f} % w.b. (SNI)", "PASS" if sni_ok else "CRITICAL"),
            ("Peak Coffee Bean Temperature (T_s,max)", f"{rt['T_s_max']:.2f} °C", f"<= {self.params.T_s_limit_C:.1f} °C (Aroma Limit)", "PASS" if temp_ok else "CRITICAL"),
            ("Inlet Heating Gradient (dT_s/dz)_{z=0}", f"{rt['dTs_dz_inlet']:.2f} °C/m", "Thermal Shock Indicator", "MONITORED"),
            ("Actual Superficial Gas Velocity (v_g)", f"{rt['v_g_actual']:.2f} m/s", f"< {self.params.v_g_carryover:.1f} m/s (Carryover)", "PASS" if vg_ok else "CRITICAL"),
            ("Exhaust Relative Humidity (RH_out)", f"{rt['RH_out']*100:.2f} %", "< 100.0 % (No Condensation)", "PASS" if rh_ok else "CRITICAL"),
        ]
        for idx, row_vals in enumerate(r_rows):
            tag = "even" if idx % 2 == 0 else "odd"
            if row_vals[3] == "PASS":
                tag = "pass_row"
            elif row_vals[3] == "CRITICAL":
                tag = "crit_row"
            self.tree_rating.insert("", tk.END, values=row_vals, tags=(tag,))

        # 4. Populate Tornado Sensitivity Treeview
        for item in self.tree_tornado.get_children():
            self.tree_tornado.delete(item)

        for idx, rec in enumerate(self.tornado_records, start=1):
            t_vals = (
                idx,
                rec["label"],
                f"{rec['val_low']:.3f}",
                f"{rec['val_base']:.3f}",
                f"{rec['val_high']:.3f}",
                f"{rec['L_low']:.2f}",
                f"{rec['L_high']:.2f}",
                f"{rec['total_swing_pct']:.2f} %",
                f"{rec['Ts_max_high']:.2f}",
            )
            self.tree_tornado.insert("", tk.END, values=t_vals, tags=("even" if idx % 2 == 1 else "odd",))

        # 5. Populate Page–Arrhenius Diagnostics Treeview
        for item in self.tree_kinetics.get_children():
            self.tree_kinetics.delete(item)

        diag, _ = generate_reference_kinetics_diagnostics(self.params)
        for idx, (tc, kp, invt, lnk) in enumerate(zip(diag["temps_c"], diag["k_vals"], diag["inv_T"], diag["ln_k"])):
            k_vals = (
                f"{tc:.0f}",
                f"{tc + 273.15:.2f}",
                f"{invt * 1e3:.4f}",
                f"{kp:.4e}",
                f"{lnk:.4f}",
                f"{self.params.n_P:.4f}",
            )
            self.tree_kinetics.insert("", tk.END, values=k_vals, tags=("even" if idx % 2 == 0 else "odd",))

        # 6. Populate Formatted Monospace Text Report (Sub-tab C)
        self.txt_report.delete("1.0", tk.END)
        lines = [
            "=" * 94,
            "  ROTARY DRYER DESIGNER v4.2 — 1D AXIAL SIMULATION & COFFEE QUALITY GUARDRAIL REPORT",
            "=" * 94,
            f"  Material Profile : {self.params.material_name}",
            f"  Operating Basis  : Feed = {self.params.m_wet_in_kgh:.1f} kg/h | MC = {self.params.MC_in_wb*100:.1f}% -> {self.params.MC_out_wb*100:.1f}% w.b. | Tg,in = {self.params.T_g_in:.1f} °C",
            "-" * 94,
            "  [A] FIXED-GEOMETRY RATING MODE EVALUATION",
            f"      Drum Geometry        : D_i = {rt['D_i']:.3f} m, L_drum = {rt['L_drum']:.3f} m ({rt['flow_mode']})",
            f"      Outlet Moisture      : {rt['MC_out_wb_actual']*100:.2f}% w.b. (SNI Target <= {self.params.MC_out_wb*100:.1f}% w.b. -> {'SNI COMPLIANT' if sni_ok else 'EXCEEDS SNI'})",
            f"      Peak Bean Temp       : {rt['T_s_max']:.2f} °C (Limit <= {self.params.T_s_limit_C:.1f} °C) | Inlet Gradient: {rt['dTs_dz_inlet']:.2f} °C/m",
            f"      Guardrail Verdict    : {rt_st} — {'; '.join(rt['guardrail']['reasons'])}",
            "-" * 94,
            f"  {'[B] DESIGN MODE COMPARISON':<40} | {'Co-Current':>20} | {'Counter-Current':>22}",
            "-" * 94,
            f"  {'Quality Guardrail Status':<40} | {co_st:>20} | {ct_st:>22}",
            f"  {'Axial Numerical Solver':<40} | {self.res_co['solver_name']:>20} | {self.res_counter['solver_name']:>22}",
            f"  {'Dynamic Filling Degree (phi_eff)':<40} | {self.res_co['geom']['phi_eff']:>20.4f} | {self.res_counter['geom']['phi_eff']:>22.4f}",
            f"  {'Inner Drum Diameter D_i [m]':<40} | {self.res_co['geom']['D_i']:>20.4f} | {self.res_counter['geom']['D_i']:>22.4f}",
            f"  {'Required Drum Length L_req [m]':<40} | {self.res_co['L_req']:>20.4f} | {self.res_counter['L_req']:>22.4f}",
            f"  {'Length-to-Diameter Ratio (L/D)':<40} | {self.res_co['L_over_D']:>20.2f} | {self.res_counter['L_over_D']:>22.2f}",
            f"  {'Solid Residence Time t_res [h]':<40} | {self.res_co['t_res_hr']:>20.2f} | {self.res_counter['t_res_hr']:>22.2f}",
            f"  {'Peak Coffee Temperature T_s,max [°C]':<40} | {self.res_co['T_s_max']:>20.2f} | {self.res_counter['T_s_max']:>22.2f}",
            f"  {'Exhaust Gas Temperature T_g,out [°C]':<40} | {self.res_co['T_g_out']:>20.2f} | {self.res_counter['T_g_out']:>22.2f}",
            f"  {'Exhaust Relative Humidity [%]':<40} | {self.res_co['RH_out']*100:>20.2f} | {self.res_counter['RH_out']*100:>22.2f}",
            f"  {'Axial Thermal Efficiency [%]':<40} | {self.res_co['eta_th']:>20.2f} | {self.res_counter['eta_th']:>22.2f}",
            "-" * 94,
            f"  {'[C] TORNADO SENSITIVITY (±20% OAT)':<40} | {'L(-20%) [m]':>12} | {'L(+20%) [m]':>12} | {'Total Swing [%]':>17}",
            "-" * 94,
        ]
        for idx, rec in enumerate(self.tornado_records, start=1):
            lbl = f"  {idx}. {rec['label']}"
            lines.append(f"{lbl:<42} | {rec['L_low']:>12.2f} | {rec['L_high']:>12.2f} | {rec['total_swing_pct']:>16.2f}%")
        lines.append("=" * 94)

        self._last_report_text = "\n".join(lines)
        self.txt_report.insert("1.0", self._last_report_text)

    def on_copy_report_clipboard(self) -> None:
        if self._last_report_text:
            self.root.clipboard_clear()
            self.root.clipboard_append(self._last_report_text)
            messagebox.showinfo("Copied", "Formatted numerical report copied to clipboard.")

    def on_save_material(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON Profile", "*.json")])
        if path:
            save_material_profile(path, self._read_params_from_ui())
            messagebox.showinfo("Profile Saved", f"Coffee material profile saved to:\n{path}")

    def on_load_material(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON Profile", "*.json")])
        if path:
            p_new = load_material_profile(path, self._read_params_from_ui())
            self._sync_ui_from_params(p_new)
            self.run_full_simulation()

    def on_save_project(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON Project", "*.json")])
        if path:
            save_project_case(path, self.params, self.res_co, self.res_counter, self.tornado_records)
            messagebox.showinfo("Project Saved", f"Complete project case saved to:\n{path}")

    def on_load_project(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON Project", "*.json")])
        if path:
            p_new = load_project_case(path)
            self._sync_ui_from_params(p_new)
            self.run_full_simulation()

    def on_export_pdf(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF Report", "*.pdf")])
        if path:
            export_to_pdf(path, self.params, self.res_co, self.res_counter, self.tornado_records)
            messagebox.showinfo("PDF Exported", f"Multi-page PDF report saved to:\n{path}")

    def on_export_excel(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel Workbook", "*.xlsx")])
        if path:
            export_to_excel(path, self.res_co, self.res_counter, self.tornado_records, self.sweep_data)
            messagebox.showinfo("Excel Exported", f"Excel workbook saved to:\n{path}")

    def on_export_csv(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV File", "*.csv")])
        if path:
            active = self.res_rating if self.params.sim_mode == "rating" else (self.res_co if self.params.flow_mode == "co-current" else self.res_counter)
            export_to_csv(path, active)
            messagebox.showinfo("CSV Exported", f"Axial profile CSV saved to:\n{path}")
