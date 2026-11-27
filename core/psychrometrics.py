"""
Moist-Air Psychrometrics and Arabica Coffee Equilibrium Sorption Isotherm Module.
Implements Eqs. (25)–(28).
"""

import numpy as np
from .config import DryerParams


def saturation_vapor_pressure(T_c: float) -> float:
    """Eq. (25): Saturation vapor pressure of water P_sat [Pa] via Buck (1981)."""
    T_safe = float(np.clip(T_c, -40.0, 250.0))
    return 611.21 * np.exp((18.678 - T_safe / 234.5) * (T_safe / (257.14 + T_safe)))


def relative_humidity(T_g_c: float, Y: float, P_atm: float = 101325.0) -> float:
    """Eq. (26): Local drying-air relative humidity RH [-] clamped to [0, 1.5]."""
    Y_pos = max(float(Y), 0.0)
    P_sat = saturation_vapor_pressure(T_g_c)
    rh = (Y_pos * P_atm) / ((0.62198 + Y_pos) * max(P_sat, 1e-6))
    return float(np.clip(rh, 0.0, 1.5))


def latent_heat_vaporization(T_s_c: float) -> float:
    """Eq. (27a): Temperature-dependent latent heat of water vaporization H_v(T_s) [J/kg]."""
    return (2501.3 - 2.361 * float(T_s_c)) * 1e3


def moist_air_density(T_g_c: float, Y: float, P_atm: float = 101325.0, R_da: float = 287.058) -> float:
    """Eq. (27b): Moist-air density rho_g(T_g, Y) [kg/m3]."""
    Y_pos = max(float(Y), 0.0)
    T_k = float(T_g_c) + 273.15
    return (P_atm / (R_da * T_k)) * ((1.0 + Y_pos) / (1.0 + 1.6078 * Y_pos))


def coffee_equilibrium_moisture(T_s_c: float, RH: float, params: DryerParams) -> float:
    """
    Eq. (28): Hygroscopic equilibrium moisture content X_e [kg/kg d.b.] for Arabica coffee
    using the Modified Henderson sorption isotherm (Correa et al., 2010).
    """
    if not params.enable_dynamic_sorption:
        return 0.045

    rh_clamped = float(np.clip(RH, 1e-6, 0.995))
    denom = params.A_H * (max(float(T_s_c), 0.0) + params.C_H)
    term = -np.log(1.0 - rh_clamped) / max(denom, 1e-12)
    X_e = 0.01 * (max(term, 0.0) ** (1.0 / params.B_H))
    return float(np.clip(X_e, 0.0, 0.35))
