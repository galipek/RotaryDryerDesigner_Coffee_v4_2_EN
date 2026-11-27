"""
Core Numerical Solver Engine (v4.2):
1. Preliminary Sizing & Global Mass–Energy Balances (0D) — Eqs. (1)–(7)
2. Coupled 1D Axial ODE System — Eqs. (32)–(35)
3. Forward RK4 Integrator (Co-Current IVP) — Eq. (36)
4. RK4–Brent Shooting Solver + BVP Collocation Fallback (Counter-Current BVP)
5. Fixed-Geometry Rating Mode Solver (run_rating_solver)
6. Coffee Quality Guardrail System (Ts,max <= 55 degC, RH < 100%, phi_eff, v_g < v_carryover)
"""

from typing import Dict, Optional
import numpy as np
from scipy.optimize import brentq
from scipy.integrate import solve_bvp

from .config import DryerParams
from .psychrometrics import (
    latent_heat_vaporization,
    moist_air_density,
    relative_humidity,
    coffee_equilibrium_moisture,
)
from .hydrodynamics_ht import (
    compute_hydrodynamics_and_geometry,
    compute_convective_coefficients,
    solve_local_conductances_and_wall_temp,
    solve_filling_angle,
)
from .kinetics import page_local_drying_rate


def solve_preliminary_sizing(params: DryerParams, flow_mode: Optional[str] = None) -> Dict:
    """Eqs. (1)–(7): Global mass–energy sizing and initial cross-sectional geometry."""
    mode = flow_mode or params.flow_mode

    X_in = params.MC_in_wb / (1.0 - params.MC_in_wb)
    X_out = params.MC_out_wb / (1.0 - params.MC_out_wb)

    m_wet_in = params.m_wet_in_kgh / 3600.0
    m_ds = m_wet_in * (1.0 - params.MC_in_wb)
    m_evap = m_ds * (X_in - X_out)

    Q_sensible = m_ds * params.C_ps * (params.T_s_out_est - params.T_s_in)
    T_s_avg = 0.5 * (params.T_s_in + params.T_s_out_est)
    H_v_ref = latent_heat_vaporization(T_s_avg)
    Q_evap = m_evap * H_v_ref
    Q_process = Q_sensible + Q_evap

    delta_H_g = params.C_pg * max(params.T_g_in - params.T_g_out_est, 1.0)
    m_dg = Q_process / ((1.0 - params.f_loss) * delta_H_g)

    T_g_avg = 0.5 * (params.T_g_in + params.T_g_out_est)
    rho_g_avg = moist_air_density(T_g_avg, params.Y_in, params.P_atm, params.R_da)
    A_g = m_dg / (rho_g_avg * params.v_g)
    D_eq = float(np.sqrt(4.0 * A_g / np.pi))

    m_fuel = Q_process / ((1.0 - params.f_loss) * params.LHV_fuel * params.eta_burner)

    geom = compute_hydrodynamics_and_geometry(params, m_ds, A_g, mode)
    conv = compute_convective_coefficients(params, m_dg, A_g, geom)

    prelim = {
        "X_in": float(X_in),
        "X_out": float(X_out),
        "m_wet_in": float(m_wet_in),
        "m_ds": float(m_ds),
        "m_evap": float(m_evap),
        "Q_sensible_kW": float(Q_sensible / 1e3),
        "Q_evap_kW": float(Q_evap / 1e3),
        "Q_process_kW": float(Q_process / 1e3),
        "m_dg": float(m_dg),
        "rho_g_avg": float(rho_g_avg),
        "A_g": float(A_g),
        "D_eq": D_eq,
        "m_fuel_kgh": float(m_fuel * 3600.0),
    }
    return {"prelim": prelim, "geom": geom, "conv": conv}


def compute_axial_derivatives(
    state: np.ndarray,
    params: DryerParams,
    prelim: Dict,
    geom: Dict,
    conv: Dict,
    sign_g: float,
) -> np.ndarray:
    """Eqs. (32)–(35): Evaluate spatial derivatives [dX/dz, dY/dz, dTs/dz, dTg/dz]."""
    X, Y, T_s, T_g = float(state[0]), float(state[1]), float(state[2]), float(state[3])

    ht = solve_local_conductances_and_wall_temp(T_g, T_s, params, geom, conv)
    T_w = ht["T_w"]
    K1, K2, K3 = ht["K1"], ht["K2"], ht["K3"]

    RH = relative_humidity(T_g, Y, params.P_atm)
    X_e = coffee_equilibrium_moisture(T_s, RH, params)
    R_w = page_local_drying_rate(X, prelim["X_in"], X_e, T_s, params)

    evap_flux = geom["M_sz_prime"] * R_w
    H_v_local = latent_heat_vaporization(T_s)

    dX_dz = -evap_flux / prelim["m_ds"]
    dY_dz = sign_g * (evap_flux / prelim["m_dg"])

    cap_solid = prelim["m_ds"] * (params.C_ps + max(X, 0.0) * params.C_pw)
    dTs_dz = (
        K1 * (T_g - T_s) + K3 * (T_w - T_s) - evap_flux * H_v_local
    ) / max(cap_solid, 1e-9)

    cap_gas = prelim["m_dg"] * (params.C_pg + max(Y, 0.0) * params.C_pv)
    dTg_dz = sign_g * (
        -K1 * (T_g - T_s) - K2 * (T_g - T_w) - evap_flux * params.C_pv * (T_g - T_s)
    ) / max(cap_gas, 1e-9)

    return np.array([dX_dz, dY_dz, dTs_dz, dTg_dz], dtype=float)


def _rk4_step(
    state: np.ndarray,
    dz: float,
    params: DryerParams,
    prelim: Dict,
    geom: Dict,
    conv: Dict,
    sign_g: float,
) -> np.ndarray:
    """Eq. (36): Single fourth-order Runge–Kutta (RK4) integration step."""
    k1 = compute_axial_derivatives(state, params, prelim, geom, conv, sign_g)
    k2 = compute_axial_derivatives(state + 0.5 * dz * k1, params, prelim, geom, conv, sign_g)
    k3 = compute_axial_derivatives(state + 0.5 * dz * k2, params, prelim, geom, conv, sign_g)
    k4 = compute_axial_derivatives(state + dz * k3, params, prelim, geom, conv, sign_g)
    return state + (dz / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def _integrate_ivp(
    y0: np.ndarray,
    params: DryerParams,
    prelim: Dict,
    geom: Dict,
    conv: Dict,
    sign_g: float,
    dz: float,
) -> Dict:
    """Forward RK4 axial marching until X(z) <= X_out with linear endpoint interpolation."""
    X_out = prelim["X_out"]
    max_steps = int(np.ceil(params.max_length / dz)) + 2

    z_list = [0.0]
    y_list = [y0.copy()]

    z_curr = 0.0
    y_curr = y0.copy()
    reached = False

    for _ in range(max_steps):
        if y_curr[0] <= X_out:
            reached = True
            break

        y_next = _rk4_step(y_curr, dz, params, prelim, geom, conv, sign_g)
        z_next = z_curr + dz

        y_next[1] = max(y_next[1], 0.0)
        y_next[3] = max(y_next[3], -10.0)

        if y_next[0] <= X_out and y_curr[0] > X_out:
            frac = (y_curr[0] - X_out) / max(y_curr[0] - y_next[0], 1e-12)
            frac = float(np.clip(frac, 0.0, 1.0))
            y_exact = y_curr + frac * (y_next - y_curr)
            z_exact = z_curr + frac * dz
            z_list.append(z_exact)
            y_list.append(y_exact)
            reached = True
            break

        z_list.append(z_next)
        y_list.append(y_next)
        z_curr = z_next
        y_curr = y_next

    z_arr = np.array(z_list)
    y_arr = np.array(y_list)
    return {
        "z": z_arr,
        "states": y_arr,
        "L_req": float(z_arr[-1]),
        "reached": reached,
    }


def _solve_counter_current_bvp_fallback(
    params: DryerParams,
    prelim: Dict,
    geom: Dict,
    conv: Dict,
    dz: float,
) -> Dict:
    """
    Automatic fallback to two-point collocation BVP solver (scipy.integrate.solve_bvp)
    on normalized axial coordinate xi = z / L_req in [0, 1] with free parameter p = [L_req].
    """
    Y_exhaust = params.Y_in + prelim["m_evap"] / prelim["m_dg"]

    def ode_normalized(xi: np.ndarray, y: np.ndarray, p: np.ndarray) -> np.ndarray:
        L_req = p[0]
        dydxi = np.zeros_like(y)
        for i in range(y.shape[1]):
            dydz = compute_axial_derivatives(y[:, i], params, prelim, geom, conv, sign_g=-1.0)
            dydxi[:, i] = L_req * dydz
        return dydxi

    def bc(ya: np.ndarray, yb: np.ndarray, p: np.ndarray) -> np.ndarray:
        return np.array([
            ya[0] - prelim["X_in"],
            ya[1] - Y_exhaust,
            ya[2] - params.T_s_in,
            yb[0] - prelim["X_out"],
            yb[3] - params.T_g_in,
        ])

    xi_init = np.linspace(0.0, 1.0, 60)
    y_init = np.zeros((4, xi_init.size))
    y_init[0] = np.linspace(prelim["X_in"], prelim["X_out"], xi_init.size)
    y_init[1] = np.linspace(Y_exhaust, params.Y_in, xi_init.size)
    y_init[2] = np.linspace(params.T_s_in, 48.0, xi_init.size)
    y_init[3] = np.linspace(params.T_g_out_est, params.T_g_in, xi_init.size)

    sol = solve_bvp(ode_normalized, bc, xi_init, y_init, p=[12.0], tol=1e-5, max_nodes=2000)
    L_req = float(sol.p[0])
    n_pts = max(int(np.ceil(L_req / dz)) + 1, 20)
    z_arr = np.linspace(0.0, L_req, n_pts)
    y_arr = sol.sol(z_arr / L_req).T

    return {
        "z": z_arr,
        "states": y_arr,
        "L_req": L_req,
        "reached": bool(sol.success),
        "solver_name": "BVP-Collocation",
    }


def evaluate_quality_guardrail(
    params: DryerParams,
    geom: Dict,
    T_s_max: float,
    RH_max: float,
    reached: bool,
) -> Dict:
    """
    Coffee Bean Quality Guardrail System:
    - T_s,max <= 55.0 degC (prevents aroma degradation & surface case hardening)
    - RH_max < 100% (prevents vapor condensation inside the drum)
    - v_g < v_g,carryover (prevents bean entrainment into the exhaust cyclone)
    - phi_eff >= 0.08 (low-holdup warning threshold)
    """
    reasons = []
    status = "PASS"

    if not reached:
        status = "CRITICAL"
        reasons.append(f"Target moisture not reached within L_max={params.max_length:.1f} m")

    if T_s_max > params.T_s_limit_C:
        status = "CRITICAL"
        reasons.append(f"Ts,max ({T_s_max:.2f} °C) exceeds quality limit ({params.T_s_limit_C:.1f} °C)")

    if RH_max >= 1.0:
        status = "CRITICAL"
        reasons.append(f"Vapor condensation detected (RH_max = {RH_max*100:.1f}% >= 100%)")

    if params.v_g >= params.v_g_carryover:
        status = "CRITICAL"
        reasons.append(f"Gas velocity ({params.v_g:.2f} m/s) >= carryover limit ({params.v_g_carryover:.1f} m/s)")

    if status == "PASS":
        if geom["phi_eff"] < 0.08:
            status = "WARNING"
            reasons.append(f"Low dynamic filling degree (phi_eff = {geom['phi_eff']*100:.2f}% < 8%)")
        elif T_s_max > params.T_s_limit_C - 3.0:
            status = "WARNING"
            reasons.append(f"Ts,max ({T_s_max:.2f} °C) approaching quality limit {params.T_s_limit_C:.1f} °C")

    if not reasons:
        reasons.append("All thermal, psychrometric, and hydrodynamic criteria satisfied")

    return {"status": status, "reasons": reasons}


def run_axial_solver(
    params: DryerParams,
    dz: Optional[float] = None,
    flow_mode: Optional[str] = None,
) -> Dict:
    """Execute full 1D axial design simulation for co-current or counter-current flow."""
    step_dz = float(dz if dz is not None else params.dz)
    mode = flow_mode or params.flow_mode

    sizing = solve_preliminary_sizing(params, mode)
    prelim, geom, conv = sizing["prelim"], sizing["geom"], sizing["conv"]

    if mode == "co-current":
        y0 = np.array([prelim["X_in"], params.Y_in, params.T_s_in, params.T_g_in], dtype=float)
        sim = _integrate_ivp(y0, params, prelim, geom, conv, sign_g=1.0, dz=step_dz)
        solver_name = "RK4-IVP"
    elif mode == "counter-current":
        Y_exhaust = params.Y_in + prelim["m_evap"] / prelim["m_dg"]

        def shooting_residual(T_g0_guess: float) -> float:
            y0_try = np.array([prelim["X_in"], Y_exhaust, params.T_s_in, T_g0_guess], dtype=float)
            res = _integrate_ivp(y0_try, params, prelim, geom, conv, sign_g=-1.0, dz=step_dz)
            return float(res["states"][-1, 3] - params.T_g_in)

        try:
            T_low = max(params.T_s_in + 5.0, 35.0)
            T_high = params.T_g_in - 1.0
            T_g0_sol = float(brentq(shooting_residual, T_low, T_high, xtol=1e-6, maxiter=80))
            y0_opt = np.array([prelim["X_in"], Y_exhaust, params.T_s_in, T_g0_sol], dtype=float)
            sim = _integrate_ivp(y0_opt, params, prelim, geom, conv, sign_g=-1.0, dz=step_dz)
            solver_name = "RK4-Shooting"
        except Exception:
            sim = _solve_counter_current_bvp_fallback(params, prelim, geom, conv, step_dz)
            solver_name = sim.get("solver_name", "BVP-Collocation")
    else:
        raise ValueError(f"Unknown flow mode: {mode}")

    z_arr = sim["z"]
    states = sim["states"]
    L_req = sim["L_req"]

    n_nodes = len(z_arr)
    T_w_arr = np.zeros(n_nodes)
    RH_arr = np.zeros(n_nodes)
    X_e_arr = np.zeros(n_nodes)

    for i in range(n_nodes):
        X_i, Y_i, T_s_i, T_g_i = states[i]
        ht_i = solve_local_conductances_and_wall_temp(T_g_i, T_s_i, params, geom, conv)
        T_w_arr[i] = ht_i["T_w"]
        RH_arr[i] = relative_humidity(T_g_i, Y_i, params.P_atm)
        X_e_arr[i] = coffee_equilibrium_moisture(T_s_i, RH_arr[i], params)

    # Eq. (37): Solid residence time [min] and [h]
    t_res_min = (L_req * geom["phi_eff"] * params.rho_s * geom["A_c"]) / (60.0 * prelim["m_ds"])
    t_res_hr = t_res_min / 60.0

    T_s_max = float(np.max(states[:, 2]))
    T_s_out = float(states[-1, 2])
    T_g_out = float(states[-1, 3]) if mode == "co-current" else float(states[0, 3])
    RH_out = float(RH_arr[-1]) if mode == "co-current" else float(RH_arr[0])
    RH_max = float(np.max(RH_arr))

    Q_supplied = prelim["m_dg"] * params.C_pg * (params.T_g_in - T_g_out)
    eta_th = float(np.clip((prelim["Q_process_kW"] * 1e3 / max(Q_supplied, 1e-6)) * 100.0, 0.0, 100.0))

    guardrail = evaluate_quality_guardrail(params, geom, T_s_max, RH_max, sim["reached"])

    return {
        "flow_mode": mode,
        "solver_name": solver_name,
        "prelim": prelim,
        "geom": geom,
        "conv": conv,
        "z": z_arr,
        "X": states[:, 0],
        "Y": states[:, 1],
        "T_s": states[:, 2],
        "T_g": states[:, 3],
        "T_w": T_w_arr,
        "RH": RH_arr,
        "X_e": X_e_arr,
        "L_req": L_req,
        "L_over_D": float(L_req / geom["D_i"]),
        "t_res_min": float(t_res_min),
        "t_res_hr": float(t_res_hr),
        "T_s_out": T_s_out,
        "T_s_max": T_s_max,
        "T_g_out": T_g_out,
        "RH_out": RH_out,
        "RH_max": RH_max,
        "X_e_out": float(X_e_arr[-1]),
        "eta_th": eta_th,
        "guardrail": guardrail,
    }


def _integrate_fixed_length_ivp(
    y0: np.ndarray,
    L_drum: float,
    params: DryerParams,
    prelim: Dict,
    geom: Dict,
    conv: Dict,
    sign_g: float,
    dz: float,
) -> Dict:
    """RK4 axial integration over a fixed drum length z in [0, L_drum] for Rating Mode."""
    n_steps = max(int(np.ceil(L_drum / dz)), 10)
    dz_exact = L_drum / n_steps
    z_arr = np.linspace(0.0, L_drum, n_steps + 1)
    y_arr = np.zeros((n_steps + 1, 4), dtype=float)
    y_arr[0] = y0.copy()

    y_curr = y0.copy()
    for i in range(n_steps):
        y_next = _rk4_step(y_curr, dz_exact, params, prelim, geom, conv, sign_g)
        y_next[0] = max(y_next[0], 0.0)
        y_next[1] = max(y_next[1], 0.0)
        y_next[3] = max(y_next[3], -10.0)
        y_arr[i + 1] = y_next
        y_curr = y_next

    return {
        "z": z_arr,
        "states": y_arr,
        "L_req": float(L_drum),
        "reached": bool(y_arr[-1, 0] <= prelim["X_out"] + 1e-4),
    }


def run_rating_solver(
    params: DryerParams,
    D_i_fixed: Optional[float] = None,
    L_drum_fixed: Optional[float] = None,
    dz: Optional[float] = None,
    flow_mode: Optional[str] = None,
) -> Dict:
    """
    Rating Mode Solver (v4.2): Evaluate an existing rotary dryer with fixed inner diameter D_i
    and fixed length L_drum. Predicts actual outlet moisture MC_out,wb, peak bean temperature,
    SNI compliance (<= 12% w.b.), and inlet heating gradient (dTs/dz)_{z=0}.
    """
    params.validate()
    D_i = float(D_i_fixed if D_i_fixed is not None else params.D_i_fixed)
    L_drum = float(L_drum_fixed if L_drum_fixed is not None else params.L_drum_fixed)
    step_dz = float(dz if dz is not None else params.dz)
    mode = flow_mode or params.flow_mode
    sign_g = 1.0 if mode == "co-current" else -1.0

    sizing = solve_preliminary_sizing(params, mode)
    prelim = sizing["prelim"]

    A_c = 0.25 * np.pi * (D_i ** 2)
    D_o = D_i + 2.0 * params.wall_thickness
    R_i = 0.5 * D_i
    rho_s_dry = params.rho_s * (1.0 - params.MC_in_wb)

    theta_rad = np.radians(params.drum_slope_deg)
    f_drag = 1.0 + sign_g * 0.00025 * params.v_g
    v_s_axial = ((np.tan(theta_rad) * (params.N_rpm ** 0.9) * D_i) / (60.0 * params.k_FM)) * f_drag
    phi_raw = prelim["m_ds"] / max(v_s_axial * rho_s_dry * A_c, 1e-12)
    phi_eff = float(np.clip(phi_raw, 0.06, 0.44))

    A_g_actual = A_c * (1.0 - phi_eff)
    v_g_actual = prelim["m_dg"] / max(prelim["rho_g_avg"] * A_g_actual, 1e-12)
    beta = solve_filling_angle(phi_eff)

    geom = {
        "phi_eff": phi_eff,
        "v_s_axial": float(v_s_axial),
        "A_c": float(A_c),
        "A_g": float(A_g_actual),
        "v_g_actual": float(v_g_actual),
        "D_i": D_i,
        "D_o": float(D_o),
        "R_i": R_i,
        "beta": beta,
        "L_ss": float(2.0 * R_i * np.sin(beta)),
        "L_wcs": float(2.0 * R_i * beta),
        "L_wncs": float(R_i * (2.0 * np.pi - 2.0 * beta)),
        "L_woc": float(np.pi * D_o),
        "C_gs_eff": float(params.C_gs * ((params.N_rpm / params.N_ref_rpm) ** 0.35)),
        "M_sz_prime": float(phi_eff * rho_s_dry * A_c),
        "rho_s_dry": float(rho_s_dry),
    }
    conv = compute_convective_coefficients(params, prelim["m_dg"], A_g_actual, geom)

    if mode == "co-current":
        y0 = np.array([prelim["X_in"], params.Y_in, params.T_s_in, params.T_g_in], dtype=float)
        sim = _integrate_fixed_length_ivp(y0, L_drum, params, prelim, geom, conv, sign_g=1.0, dz=step_dz)
        solver_name = "RK4-Rating-IVP"
    else:
        Y_exhaust = params.Y_in + prelim["m_evap"] / prelim["m_dg"]
        for _ in range(6):
            def shoot_res(T_g0_guess: float) -> float:
                y_try = np.array([prelim["X_in"], Y_exhaust, params.T_s_in, T_g0_guess], dtype=float)
                out_try = _integrate_fixed_length_ivp(y_try, L_drum, params, prelim, geom, conv, sign_g=-1.0, dz=step_dz)
                return float(out_try["states"][-1, 3] - params.T_g_in)

            T_g0_sol = float(brentq(shoot_res, max(params.T_s_in + 2.0, 30.0), params.T_g_in - 0.5, xtol=1e-6))
            y_opt = np.array([prelim["X_in"], Y_exhaust, params.T_s_in, T_g0_sol], dtype=float)
            sim = _integrate_fixed_length_ivp(y_opt, L_drum, params, prelim, geom, conv, sign_g=-1.0, dz=step_dz)
            X_end = float(sim["states"][-1, 0])
            Y_exhaust_new = params.Y_in + (prelim["m_ds"] / prelim["m_dg"]) * max(prelim["X_in"] - X_end, 0.0)
            if abs(Y_exhaust_new - Y_exhaust) < 1e-6:
                Y_exhaust = Y_exhaust_new
                break
            Y_exhaust = Y_exhaust_new
        solver_name = "RK4-Shooting-Rating-BVP"

    z_arr = sim["z"]
    states = sim["states"]
    n_nodes = len(z_arr)
    T_w_arr = np.zeros(n_nodes)
    RH_arr = np.zeros(n_nodes)
    X_e_arr = np.zeros(n_nodes)

    for i in range(n_nodes):
        X_i, Y_i, T_s_i, T_g_i = states[i]
        ht_i = solve_local_conductances_and_wall_temp(T_g_i, T_s_i, params, geom, conv)
        T_w_arr[i] = ht_i["T_w"]
        RH_arr[i] = relative_humidity(T_g_i, Y_i, params.P_atm)
        X_e_arr[i] = coffee_equilibrium_moisture(T_s_i, RH_arr[i], params)

    X_out_actual = float(states[-1, 0])
    MC_out_wb_actual = X_out_actual / (1.0 + X_out_actual)
    sni_compliant = bool(MC_out_wb_actual <= params.MC_out_wb + 1e-4)

    dydz_0 = compute_axial_derivatives(states[0], params, prelim, geom, conv, sign_g)
    dTs_dz_inlet = float(dydz_0[2])

    t_res_hr = (L_drum * phi_eff * params.rho_s * A_c) / (3600.0 * prelim["m_ds"])
    T_s_max = float(np.max(states[:, 2]))
    RH_max = float(np.max(RH_arr))
    guardrail = evaluate_quality_guardrail(params, geom, T_s_max, RH_max, reached=sni_compliant)
    if not sni_compliant:
        guardrail["status"] = "CRITICAL"
        guardrail["reasons"].insert(
            0, f"Outlet moisture ({MC_out_wb_actual*100:.2f}% w.b.) exceeds SNI limit ({params.MC_out_wb*100:.1f}% w.b.)"
        )

    return {
        "sim_mode": "rating",
        "flow_mode": mode,
        "solver_name": solver_name,
        "D_i": D_i,
        "L_drum": L_drum,
        "phi_eff": phi_eff,
        "v_g_actual": v_g_actual,
        "t_res_hr": float(t_res_hr),
        "X_out_actual": X_out_actual,
        "MC_out_wb_actual": float(MC_out_wb_actual),
        "SNI_compliant": sni_compliant,
        "T_s_out": float(states[-1, 2]),
        "T_s_max": T_s_max,
        "T_g_out": float(states[-1, 3]) if mode == "co-current" else float(states[0, 3]),
        "RH_out": float(RH_arr[-1]) if mode == "co-current" else float(RH_arr[0]),
        "dTs_dz_inlet": dTs_dz_inlet,
        "z": z_arr,
        "X": states[:, 0],
        "T_s": states[:, 2],
        "T_g": states[:, 3],
        "T_w": T_w_arr,
        "RH": RH_arr,
        "X_e": X_e_arr,
        "guardrail": guardrail,
    }
