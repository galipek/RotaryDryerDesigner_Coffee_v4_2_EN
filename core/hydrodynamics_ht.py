"""
Drum Hydrodynamic Coupling, Cross-Sectional Geometry, and Multi-Path Heat Transfer (K1–K4).
Implements Eqs. (8)–(24).
"""

from typing import Dict
import numpy as np
from scipy.optimize import brentq
from .config import DryerParams


def solve_filling_angle(phi_eff: float) -> float:
    """
    Eq. (11): Solve the half-filling angle beta [rad] of the solid bed segment
    from phi_eff = (beta - sin(beta)*cos(beta)) / pi using Brent's method.
    """
    phi_clamped = float(np.clip(phi_eff, 1e-4, 0.99))

    def residual(beta: float) -> float:
        return (beta - np.sin(beta) * np.cos(beta)) / np.pi - phi_clamped

    return float(brentq(residual, 1e-6, np.pi - 1e-6))


def compute_hydrodynamics_and_geometry(
    params: DryerParams,
    m_ds: float,
    A_g: float,
    flow_mode: str,
) -> Dict[str, float]:
    """
    Eqs. (8)–(15) & (20)–(22): Compute dynamic bed filling degree (phi_eff),
    inner/outer drum diameters (D_i, D_o), characteristic heat-exchange lengths,
    and flight-scaled convective coefficients.
    """
    sign_g = 1.0 if flow_mode == "co-current" else -1.0
    rho_s_dry = params.rho_s * (1.0 - params.MC_in_wb)

    A_c0 = A_g / (1.0 - params.phi_nom)
    D_i0 = np.sqrt(4.0 * A_c0 / np.pi)

    if params.enable_hydro_coupling:
        theta_rad = np.radians(params.drum_slope_deg)
        f_drag = 1.0 + sign_g * 0.00025 * params.v_g
        v_s_axial = (
            (np.tan(theta_rad) * (params.N_rpm ** 0.9) * D_i0) / (60.0 * params.k_FM)
        ) * f_drag
        phi_raw = m_ds / max(v_s_axial * rho_s_dry * A_c0, 1e-12)
        phi_eff = float(np.clip(phi_raw, 0.06, 0.44))
    else:
        phi_eff = float(params.phi_nom)
        v_s_axial = m_ds / max(phi_eff * rho_s_dry * A_c0, 1e-12)

    A_c = A_g / (1.0 - phi_eff)
    D_i = float(np.sqrt(4.0 * A_c / np.pi))
    D_o = float(D_i + 2.0 * params.wall_thickness)
    R_i = 0.5 * D_i

    # Lifting-flight cascading enhancement factor
    C_gs_eff = params.C_gs * ((params.N_rpm / params.N_ref_rpm) ** 0.35)

    # Half-filling angle and four characteristic cross-sectional exchange lengths
    beta = solve_filling_angle(phi_eff)
    L_ss = 2.0 * R_i * np.sin(beta)
    L_wcs = 2.0 * R_i * beta
    L_wncs = R_i * (2.0 * np.pi - 2.0 * beta)
    L_woc = np.pi * D_o

    # Dry-solid holdup per unit axial length [kg/m]
    M_sz_prime = phi_eff * rho_s_dry * A_c

    return {
        "phi_eff": phi_eff,
        "v_s_axial": float(v_s_axial),
        "A_c": float(A_c),
        "D_i": D_i,
        "D_o": D_o,
        "R_i": R_i,
        "beta": beta,
        "L_ss": float(L_ss),
        "L_wcs": float(L_wcs),
        "L_wncs": float(L_wncs),
        "L_woc": float(L_woc),
        "C_gs_eff": float(C_gs_eff),
        "M_sz_prime": float(M_sz_prime),
        "rho_s_dry": float(rho_s_dry),
    }


def compute_convective_coefficients(
    params: DryerParams,
    m_dg: float,
    A_g: float,
    geom: Dict[str, float],
) -> Dict[str, float]:
    """
    Eqs. (20)–(22): Compute gas–solid convection (h_gs), gas–wall convection (h_gw),
    Gorog wall–solid contact heat transfer (h_sw), and external shell convection (h_o).
    """
    G_g = 3600.0 * m_dg / A_g  # Gas mass flux [kg/(m2.h)]
    h_gs = geom["C_gs_eff"] * ((G_g / params.G_ref) ** params.n_gs)
    h_gw = params.C_gw * ((G_g / params.G_ref) ** params.n_gw)

    alpha_s = params.k_s / (params.rho_s * params.C_ps)
    N_rps = params.N_rpm / 60.0
    peclet_rot = (N_rps * (geom["R_i"] ** 2) * (2.0 * geom["beta"])) / max(alpha_s, 1e-12)
    h_sw = params.C_sw * (params.k_s / geom["D_i"]) * (peclet_rot ** params.n_sw)

    Re_o = (params.u_a * geom["D_o"]) / params.nu_a
    Nu_o = params.C_o * (Re_o ** params.m_o) * (params.Pr_a ** (1.0 / 3.0))
    h_o = (Nu_o * params.k_a) / geom["D_o"]

    return {
        "G_g": float(G_g),
        "h_gs": float(h_gs),
        "h_gw": float(h_gw),
        "h_sw": float(h_sw),
        "h_o": float(h_o),
    }


def linearized_radiation_htc(eps_eff: float, sigma: float, T1_c: float, T2_c: float) -> float:
    """Eq. (23): Linearized Stefan–Boltzmann radiative heat-transfer coefficient."""
    T1_k = float(T1_c) + 273.15
    T2_k = float(T2_c) + 273.15
    return eps_eff * sigma * (T1_k + T2_k) * (T1_k ** 2 + T2_k ** 2)


def solve_local_conductances_and_wall_temp(
    T_g: float,
    T_s: float,
    params: DryerParams,
    geom: Dict[str, float],
    conv: Dict[str, float],
    n_iter: int = 5,
) -> Dict[str, float]:
    """
    Eqs. (16)–(19) & (24): 5-step fixed-point iteration to implicitly solve the local
    inner wall temperature T_w and assemble effective conductances K1, K2, K3, and K4.
    """
    T_w = 0.5 * (T_g + T_s)
    K1 = K2 = K3 = K4 = 0.0

    for _ in range(n_iter):
        h_gs_r = linearized_radiation_htc(params.eps_gs, params.sigma, T_g, T_s)
        h_gw_r = linearized_radiation_htc(params.eps_gw, params.sigma, T_g, T_w)
        h_ws_r = linearized_radiation_htc(params.eps_ws, params.sigma, T_w, T_s)
        h_wo_r = linearized_radiation_htc(params.eps_wo, params.sigma, T_w, params.T_amb)

        K1 = (conv["h_gs"] + h_gs_r) * geom["L_ss"]
        K2 = (conv["h_gw"] + h_gw_r) * geom["L_wncs"]
        K3 = conv["h_sw"] * geom["L_wcs"] + h_ws_r * geom["L_ss"]
        K4 = (conv["h_o"] + h_wo_r) * geom["L_woc"]

        denom = max(K2 + K3 + K4, 1e-12)
        T_w = (K2 * T_g + K3 * T_s + K4 * params.T_amb) / denom

    return {
        "T_w": float(T_w),
        "K1": float(K1),
        "K2": float(K2),
        "K3": float(K3),
        "K4": float(K4),
    }
