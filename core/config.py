"""
Configuration Parameters and Thermophysical Constants for Arabica Coffee Beans (v4.2).
Supports both Design Mode (solving for required length L_req) and Rating Mode (fixed D_i and L_drum).
"""

from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any


@dataclass
class DryerParams:
    # 0. Simulation & Flow Configurations
    sim_mode: str = "design"            # 'design' (compute L_req) or 'rating' (fixed D_i, L_drum)
    flow_mode: str = "co-current"       # 'co-current' or 'counter-current'

    # 1. Feed & Moisture Content (Wet Basis)
    m_wet_in_kgh: float = 2500.0        # Wet parchment coffee feed rate [kg/h]
    MC_in_wb: float = 0.50              # Initial moisture content (wet basis) [-]
    MC_out_wb: float = 0.12             # Target SNI outlet moisture content (wet basis) [-]

    # 2. Drying Air & Thermal Conditions
    T_g_in: float = 115.0               # Inlet drying air temperature [degC]
    T_g_out_est: float = 62.0           # Initial exhaust gas temperature estimate [degC]
    T_s_in: float = 27.0                # Inlet coffee bean temperature [degC]
    T_s_out_est: float = 48.0           # Estimated solid outlet temperature for 0D sizing [degC]
    Y_in: float = 0.012                 # Inlet air absolute humidity [kg/kg d.a.]
    v_g: float = 2.2                    # Design superficial gas velocity [m/s]
    T_amb: float = 27.0                 # Ambient air temperature [degC]
    P_atm: float = 101325.0             # Atmospheric pressure [Pa]

    # 3. Coffee Properties & Quality Thresholds
    material_name: str = "Arabica Parchment Coffee (Full-Washed)"
    rho_s: float = 620.0                # Parchment coffee bulk density [kg/m3]
    C_ps: float = 1850.0                # Dry coffee specific heat capacity [J/(kg.K)]
    k_s: float = 0.18                   # Effective coffee bed thermal conductivity [W/(m.K)]
    T_s_limit_C: float = 55.0           # Maximum allowable coffee sensory quality temperature [degC]
    v_g_carryover: float = 4.8          # Terminal carryover velocity for parchment coffee [m/s]

    # 4. Mechanical & Drum Geometry Parameters (including fixed dimensions for Rating Mode)
    N_rpm: float = 10.0                 # Drum rotational speed [RPM]
    drum_slope_deg: float = 2.20        # Axial drum inclination angle [degrees]
    phi_nom: float = 0.22               # Nominal initial filling degree [-]
    C_gs: float = 1.25                  # Lifting flight contact coefficient [-]
    f_loss: float = 0.10                # Global heat-loss fraction [-]
    wall_thickness: float = 0.006       # Cylindrical steel shell wall thickness [m]
    D_i_fixed: float = 3.190            # Fixed inner drum diameter for Rating Mode [m]
    L_drum_fixed: float = 12.312        # Fixed drum length for Rating Mode [m]

    # 5. Page–Arrhenius Thin-Layer Drying Kinetics
    arrhenius_slope: float = -2244.0    # Arrhenius regression slope (-Ea/R) [K]
    arrhenius_intercept: float = -4.051 # Arrhenius regression intercept (ln A0) [-]
    n_P: float = 1.3844                 # Average Page model exponent [-]

    # 6. Fluid Thermophysical, Radiative, & Arabica Sorption Constants (Modified Henderson)
    C_pg: float = 1009.2                # Dry air specific heat capacity [J/(kg.K)]
    C_pv: float = 1860.0                # Water vapor specific heat capacity [J/(kg.K)]
    C_pw: float = 4186.0                # Liquid water specific heat capacity [J/(kg.K)]
    R_da: float = 287.058               # Specific gas constant for dry air [J/(kg.K)]
    sigma: float = 5.670374419e-8       # Stefan-Boltzmann constant [W/(m2.K4)]

    # Modified Henderson Sorption Isotherm Constants for Arabica Coffee (Correa et al., 2010)
    A_H: float = 3.4871e-4
    B_H: float = 1.5461
    C_H: float = 26.65

    # Heat-Transfer & Hydrodynamic Correlation Constants
    k_FM: float = 14.5                  # Friedman-Marshall residence-time constant [-]
    N_ref_rpm: float = 10.0             # Reference rotational speed for flight scaling [RPM]
    G_ref: float = 1.0                  # Reference gas mass flux [kg/(m2.h)]
    n_gs: float = 0.62
    C_gw: float = 0.098
    n_gw: float = 0.67
    C_sw: float = 11.6
    n_sw: float = 0.30

    # Ambient Air Properties & Effective Radiative Emissivities
    u_a: float = 1.0                    # Cross-flow ambient air velocity [m/s]
    nu_a: float = 1.568e-5              # Ambient air kinematic viscosity [m2/s]
    k_a: float = 0.02624                # Ambient air thermal conductivity [W/(m.K)]
    Pr_a: float = 0.707                 # Ambient air Prandtl number [-]
    C_o: float = 0.027                  # External cylinder Nusselt coefficient (Hilpert)
    m_o: float = 0.805                  # External cylinder Reynolds exponent (Hilpert)
    eps_gs: float = 0.15
    eps_gw: float = 0.15
    eps_ws: float = 0.75
    eps_wo: float = 0.80

    # Fuel & Burner Parameters (for 0D fuel demand estimation)
    LHV_fuel: float = 42.0e6            # Fuel lower heating value [J/kg]
    eta_burner: float = 0.85            # Burner thermal efficiency [-]

    # Modular Physics & Numerical Solver Options
    enable_dynamic_sorption: bool = True
    enable_hydro_coupling: bool = True
    dz: float = 0.10                    # Axial integration step size [m]
    max_length: float = 50.0            # Maximum allowable dryer length safeguard [m]

    # Default Parameter Sweep Ranges
    sweep_N_rpm: List[float] = field(default_factory=lambda: [5.0, 8.0, 10.0, 13.0, 20.0])
    sweep_C_gs: List[float] = field(default_factory=lambda: [0.40, 0.80, 1.25, 1.65, 2.10])

    def validate(self) -> None:
        """Validate physical consistency of input parameters prior to solver execution."""
        if self.m_wet_in_kgh <= 0.0:
            raise ValueError("Wet feed capacity must be greater than 0 kg/h.")
        if not (0.01 < self.MC_out_wb < self.MC_in_wb < 0.90):
            raise ValueError("Moisture constraint violated: 0.01 < MC_out_wb < MC_in_wb < 0.90 is required.")
        if self.T_g_in <= self.T_s_in:
            raise ValueError("Inlet drying gas temperature (T_g,in) must exceed inlet coffee temperature (T_s,in).")
        if self.v_g <= 0.0 or self.v_g >= self.v_g_carryover:
            raise ValueError(f"Superficial gas velocity v_g must lie within (0, {self.v_g_carryover}) m/s.")
        if self.dz <= 0.0 or self.dz > 2.0:
            raise ValueError("Axial integration step size dz must lie within (0, 2.0] m.")
        if self.sim_mode == "rating" and (self.D_i_fixed <= 0.1 or self.L_drum_fixed <= 0.2):
            raise ValueError("Fixed drum dimensions (D_i_fixed, L_drum_fixed) are invalid for Rating Mode.")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
