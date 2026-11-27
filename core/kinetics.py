"""
Page–Arrhenius Thin-Layer Drying Kinetics Module (v4.2).
Implements Eqs. (29)–(31) and non-linear curve fitting (curve_fit) for laboratory
coffee bean drying datasets (Newton, Henderson–Pabis, and Page models).
"""

import csv
from typing import Dict, List, Tuple
import numpy as np
from scipy.optimize import curve_fit
from .config import DryerParams


def arrhenius_rate_constant(T_s_c: float, params: DryerParams) -> float:
    """Eq. (30): Page rate constant k_P(T_s) [s^(-n_P)] from Arrhenius regression."""
    T_k = max(float(T_s_c) + 273.15, 200.0)
    ln_k = params.arrhenius_slope * (1.0 / T_k) + params.arrhenius_intercept
    return float(np.exp(ln_k))


def page_local_drying_rate(
    X: float,
    X_in: float,
    X_e: float,
    T_s_c: float,
    params: DryerParams,
) -> float:
    """
    Eqs. (29) & (31): State-based local drying rate R_w = -dX/dt [kg/(kg d.b. . s)]
    with explicit time elimination and numerical clamping on moisture ratio MR.
    """
    if X <= X_e + 1e-9 or X_in <= X_e + 1e-9:
        return 0.0

    k_P = arrhenius_rate_constant(T_s_c, params)
    n_P = max(float(params.n_P), 0.1)

    mr_raw = (X - X_e) / (X_in - X_e)
    MR = float(np.clip(mr_raw, 1e-12, 1.0 - 1e-12))

    R_w = (
        (X_in - X_e)
        * n_P
        * (k_P ** (1.0 / n_P))
        * ((-np.log(MR)) ** (1.0 - 1.0 / n_P))
        * MR
    )
    return float(max(R_w, 0.0))


def fit_thin_layer_models(time_s: np.ndarray, mr_exp: np.ndarray) -> Dict[str, Dict[str, float]]:
    """
    Fit a single-temperature thin-layer drying curve (t, MR) to three empirical models:
    Newton, Henderson–Pabis, and Page.
    """
    t_arr = np.asarray(time_s, dtype=float)
    mr_arr = np.clip(np.asarray(mr_exp, dtype=float), 0.0, 1.0)
    ss_tot = max(float(np.sum((mr_arr - np.mean(mr_arr)) ** 2)), 1e-12)

    def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[float, float]:
        rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
        r2 = float(1.0 - np.sum((y_true - y_pred) ** 2) / ss_tot)
        return rmse, r2

    # 1. Newton Model: MR = exp(-k * t)
    popt_newt, _ = curve_fit(lambda t, k: np.exp(-k * t), t_arr, mr_arr, p0=[5e-5], bounds=([1e-9], [1.0]))
    rmse_n, r2_n = _metrics(mr_arr, np.exp(-popt_newt[0] * t_arr))

    # 2. Henderson–Pabis Model: MR = a * exp(-k * t)
    popt_hp, _ = curve_fit(
        lambda t, a, k: a * np.exp(-k * t), t_arr, mr_arr, p0=[1.0, 5e-5], bounds=([0.5, 1e-9], [1.5, 1.0])
    )
    rmse_hp, r2_hp = _metrics(mr_arr, popt_hp[0] * np.exp(-popt_hp[1] * t_arr))

    # 3. Page Model: MR = exp(-k_P * t^n_P)
    popt_page, _ = curve_fit(
        lambda t, k_p, n_p: np.exp(-k_p * (np.maximum(t, 0.0) ** n_p)),
        t_arr,
        mr_arr,
        p0=[2e-5, 1.25],
        bounds=([1e-9, 0.2], [1.0, 3.0]),
    )
    rmse_p, r2_p = _metrics(mr_arr, np.exp(-popt_page[0] * (np.maximum(t_arr, 0.0) ** popt_page[1])))

    return {
        "Newton": {"k": float(popt_newt[0]), "RMSE": rmse_n, "R2": r2_n},
        "Henderson-Pabis": {"a": float(popt_hp[0]), "k": float(popt_hp[1]), "RMSE": rmse_hp, "R2": r2_hp},
        "Page": {"k_P": float(popt_page[0]), "n_P": float(popt_page[1]), "RMSE": rmse_p, "R2": r2_p},
    }


def fit_arrhenius_from_lab_curves(datasets: Dict[float, Tuple[np.ndarray, np.ndarray]]) -> Dict:
    """
    Fit the Page model across multiple experimental temperatures {T_C: (time_s, mr_exp)}
    and compute the Arrhenius linear regression: ln(k_P) = slope * (1/T_K) + intercept.
    """
    temps_sorted = sorted(datasets.keys())
    per_temp_rows: List[Dict] = []
    inv_T_list = []
    ln_k_list = []
    n_p_list = []

    for T_c in temps_sorted:
        t_arr, mr_arr = datasets[T_c]
        models = fit_thin_layer_models(t_arr, mr_arr)
        page_res = models["Page"]
        per_temp_rows.append({
            "T_C": float(T_c),
            "k_P": page_res["k_P"],
            "n_P": page_res["n_P"],
            "RMSE_Page": page_res["RMSE"],
            "R2_Page": page_res["R2"],
            "RMSE_Newton": models["Newton"]["RMSE"],
            "RMSE_HP": models["Henderson-Pabis"]["RMSE"],
        })
        inv_T_list.append(1.0 / (float(T_c) + 273.15))
        ln_k_list.append(np.log(page_res["k_P"]))
        n_p_list.append(page_res["n_P"])

    inv_T_arr = np.array(inv_T_list)
    ln_k_arr = np.array(ln_k_list)
    slope, intercept = np.polyfit(inv_T_arr, ln_k_arr, 1)
    ln_k_pred = slope * inv_T_arr + intercept
    ss_res = float(np.sum((ln_k_arr - ln_k_pred) ** 2))
    ss_tot = max(float(np.sum((ln_k_arr - np.mean(ln_k_arr)) ** 2)), 1e-12)
    r2_arr = float(1.0 - ss_res / ss_tot)

    return {
        "per_temperature": per_temp_rows,
        "arrhenius_slope": float(slope),
        "arrhenius_intercept": float(intercept),
        "n_P_mean": float(np.mean(n_p_list)),
        "E_a_kJ_mol": float(-slope * 8.314 / 1000.0),
        "A_0": float(np.exp(intercept)),
        "R2_arrhenius": r2_arr,
        "inv_T": inv_T_arr,
        "ln_k": ln_k_arr,
    }


def load_experimental_drying_csv(filepath: str) -> Dict[float, Tuple[np.ndarray, np.ndarray]]:
    """Load laboratory coffee drying curves from a CSV file with columns: T_C, time_s, MR."""
    grouped: Dict[float, List[Tuple[float, float]]] = {}
    with open(filepath, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            t_c = float(row["T_C"])
            t_s = float(row["time_s"])
            mr = float(row["MR"])
            grouped.setdefault(t_c, []).append((t_s, mr))

    datasets: Dict[float, Tuple[np.ndarray, np.ndarray]] = {}
    for t_c, pts in grouped.items():
        pts_sorted = sorted(pts, key=lambda x: x[0])
        datasets[t_c] = (
            np.array([p[0] for p in pts_sorted], dtype=float),
            np.array([p[1] for p in pts_sorted], dtype=float),
        )
    return datasets


def generate_reference_kinetics_diagnostics(params: DryerParams) -> Tuple[Dict, np.ndarray]:
    """Generate diagnostic Page drying curves across 10 test temperatures for GUI visualization."""
    temps_c = np.array([44.0, 66.0, 88.0, 113.0, 132.0, 148.0, 167.0, 189.0, 210.0, 228.0])
    k_vals = np.array([arrhenius_rate_constant(t, params) for t in temps_c])
    inv_T = 1.0 / (temps_c + 273.15)
    ln_k = np.log(k_vals)

    t_grid = np.linspace(0.0, 14000.0, 281)
    X0 = 0.205
    curves = {float(t_c): X0 * np.exp(-k_p * (t_grid ** params.n_P)) for t_c, k_p in zip(temps_c, k_vals)}

    diag = {
        "temps_c": temps_c,
        "k_vals": k_vals,
        "inv_T": inv_T,
        "ln_k": ln_k,
        "t_grid": t_grid,
        "curves": curves,
        "E_a_kJ_mol": -params.arrhenius_slope * 8.314 / 1000.0,
        "A_0": float(np.exp(params.arrhenius_intercept)),
    }
    return diag, temps_c
