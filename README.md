# RotaryDryerDesigner v4.2 — Continuous Coffee Bean Rotary Dryer (Python 3)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![CI Tests](https://img.shields.io/badge/Tests-Passing-brightgreen.svg)](tests/test_regression.py)

An open-source, modular Python 3 package for **preliminary sizing**, **1D axial heat- and mass-transfer simulation**, **fixed-geometry equipment rating**, **laboratory thin-layer drying curve calibration**, **coffee sensory quality protection ($T_{s,\max} \le 55\,^\circ\mathrm{C}$)**, and **Tornado sensitivity analysis ($\pm 20\%$ OAT)** of continuous direct-heated rotary dryers.

---

## Code Metadata (Journal Reproducibility Standard)

| Nr | Code Metadata Description | Metadata |
| :--- | :--- | :--- |
| **C1** | Current code version | `v4.2` |
| **C2** | Permanent link to code/repository | `https://github.com/<your-username>/RotaryDryerDesigner_Coffee_v4_2_EN` |
| **C3** | Permanent link to reproducible capsule | `projects/case_2500kgh_baseline.json` & `library/materials/arabica_full_washed.json` |
| **C4** | Legal code license | **MIT License** (`LICENSE`) |
| **C5** | Code versioning system used | Git |
| **C6** | Software code languages, tools, and services | Python 3 (`NumPy`, `SciPy`, `Matplotlib`, `OpenPyXL`, `Tkinter`) |
| **C7** | Compilation requirements, OS, and dependencies | Windows, macOS, Linux; see `requirements.txt` |
| **C8** | Link to developer documentation | `README.md` & `CITATION.cff` |

---

## Modular Repository Structure

```text
RotaryDryerDesigner_Coffee_v4_2_EN/
├── LICENSE                      # Open-source MIT License
├── CITATION.cff                 # Machine-readable citation metadata for GitHub
├── README.md                    # Documentation & Code Metadata table
├── requirements.txt             # Python package dependencies
├── .gitignore                   # Git ignore rules
├── .github/workflows/ci.yml     # Automated GitHub Actions test pipeline
├── main.py                      # Application entry point (GUI & --cli benchmark)
├── core/                        # Pure numerical & thermophysical simulation engine
│   ├── config.py                # DryerParams dataclass & physical input validation
│   ├── psychrometrics.py        # Buck Psat/RH, Hv(Ts), moist-air density, & Modified Henderson Xe
│   ├── hydrodynamics_ht.py      # Friedman–Marshall transport, Brent beta, & K1–K4 conductances
│   ├── kinetics.py              # State-based Page–Arrhenius rate Rw & non-linear curve_fit
│   ├── solver_1d.py             # 0D sizing, 1D ODE solver (RK4 / Shooting–Brent / BVP), & Rating Mode
│   ├── sensitivity.py           # Mechanical parameter sweeps (Nrpm, Cgs) & Tornado (±20% OAT)
│   └── exporter.py              # Multi-sheet Excel (.xlsx), CSV, A4 PDF, & JSON persistence
├── ui/                          # Desktop Graphical User Interface (Presentation Layer)
│   └── gui.py                   # Tkinter + Matplotlib 2-pane, 3-tab diagnostic interface
├── library/materials/           # Saved coffee variety thermophysical & sorption JSON profiles
├── projects/                    # Saved simulation project cases (.json) & PDF reports (.pdf)
└── tests/                       # Automated unit & regression test suite
    └── test_regression.py
```

---

## Installation & Quick Start

1. **Clone the repository and install dependencies:**
   ```bash
   git clone https://github.com/<your-username>/RotaryDryerDesigner_Coffee_v4_2_EN.git
   cd RotaryDryerDesigner_Coffee_v4_2_EN
   pip install -r requirements.txt
   ```

2. **Run automated verification tests:**
   ```bash
   python -m unittest discover -s tests -v
   ```

3. **Run headless CLI benchmark (2,500 kg/h Arabica coffee case study):**
   ```bash
   python main.py --cli
   ```

4. **Launch the interactive Desktop GUI:**
   ```bash
   python main.py
   ```

---

## License & Acknowledgment

This project is released under the **MIT License** (see [LICENSE](LICENSE)). The 1D axial heat- and mass-transfer formulation builds upon the open-source rotary dryer framework introduced by Zalazar Oliva et al. (*SoftwareX*, 2026, DOI: `10.1016/j.softx.2026.103015`), extended here with moist-air psychrometrics, Arabica coffee equilibrium sorption isotherms, hydrodynamic bed-holdup coupling, counter-current BVP solvers, fixed-geometry equipment rating, and coffee thermal quality guardrails.
