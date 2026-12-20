# Stiffened Plate Calculator

An interactive Python application for evaluating rectangular steel plates with one-way stiffeners under a total force distributed uniformly over the plate area.

The calculator supports `CCCC` plates with all four edges clamped and `SSSS` plates with all four edges simply supported. Both scenarios support stiffeners along either span.

Deployment: https://stiffenedplatecalculator-5rjrsaeuqzvjrqsn99tgmj.streamlit.app

## Initial analysis scope

- Boundary condition: `CCCC`.
- Stiffener direction: long span or short span.
- Loading: total uniformly distributed force in lbf; pressure is calculated as force divided by full plate area.
- Units: imperial initially.
- Outputs: intermediate values, elastic deflections, bending stresses, utilization ratios, and clearly identified design checks.

## Initial stiffener library

- Flat bar.
- Equal-leg or unequal-leg angle.
- T-section.
- Rectangular hollow section (RHS), including square hollow sections (SHS).
- Channel/U-section.

Planned future additions include bulb flats, hat sections, trapezoidal ribs, and custom built-up sections.

Square and rectangular tubes share one calculation model. Angles require explicit handedness. Channels use symmetric web-face or both-flange-end attachment configurations and do not require handedness.

## Engineering scope and limitations

The initial version will reproduce the spreadsheets' elastic load-sharing, deflection, bending-stress, and yield checks. New section shapes also introduce possible local buckling, torsional or flexural-torsional buckling, stiffener tripping, lateral buckling, effective-width, connection, and weld limit states.

The application must never report overall code compliance based only on the spreadsheet checks. Each relevant check will be identified as `PASS`, `FAIL`, `NOT IMPLEMENTED`, or `NOT APPLICABLE`. Engineering review remains necessary before the program is used for final structural design.

## Design approach

The application will separate:

- The interactive user interface.
- Plate and load-sharing calculations.
- Boundary-condition coefficient data.
- Stiffener-section geometry and properties.
- Validation and applicability rules.
- Automated comparison tests.

This separation will allow new boundary conditions and stiffener shapes to be added without rewriting the complete calculator.

## Validation

The two `CCCC` workbooks will provide the initial regression cases. The Python implementation must reproduce their important intermediate and final results within defined tolerances. Every added stiffener shape will also receive independent section-property tests.

The spreadsheets establish calculation parity; they do not constitute independent verification of the engineering methodology.

## Run the interactive calculator

From PowerShell in this project directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m streamlit run app.py
```

The browser interface updates automatically as inputs change. Choose CCCC or SSSS under **Boundary condition**. Both scenarios include all five initial stiffener families, interactive front and cross-section side views with yellow centroid references, implemented-check utilization, detailed intermediate values, assumptions, and explicit unimplemented-check statuses.

## Comparing CCCC and SSSS

The Streamlit boundary selector uses `cccc_elastic_v1` and `ssss_elastic_v1`. Both use the same force-balanced spring model, with plate and beam stiffnesses determined by their support conditions. For the same geometry and positive uniform load, the clamped plate bays and fixed-end stiffeners give the CCCC model less deflection.

`cccc_elastic_v1` uses classical clamped plate coefficients normalized by `q b_panel⁴ / D` for deflection and `q b_panel²` for moment. The tabulated edge-moment coefficients use a Poisson ratio of 0.3; the input ratio still determines `D`. Above aspect ratio 2 the coefficients approach the fixed-strip limits by interpolation in reciprocal aspect ratio. The fixed-end stiffener under total allocated load `F_s` has center deflection `F_s L³ / (384 EI)` and peak moment magnitude `F_s L / 12` at the supports. [Clamped plate coefficients](https://files.engineering.com/files/e40f123f-053e-4747-8ce2-c7f6b302bfa1/Tab_35_from_Timoshenko_Plates.pdf) · [Fixed-end beam equations](https://optimalbeam.com/engineering-guides/fixed-beam)

The historical CCCC workbook model `total_force_v2` remains available through the Python API for reproducibility. Its plate coefficients and load-sharing equations differ from the comparable elastic models. To use the new CCCC calculation in the API, pass `calculation_model=CalculationModel.CCCC_ELASTIC_V1` to `CcccAnalysisInput`.

### SSSS elastic model

`ssss_elastic_v1` uses the Lévy thin-plate solution for uniform pressure on each simply supported panel. It evaluates center deflection and the larger absolute center bending moment in the two plate directions, including the input Poisson's ratio. Each stiffener is a simply supported composite beam under uniformly distributed load. [NASA plate formula reference](https://ntrs.nasa.gov/api/citations/19710015680/downloads/19710015680.pdf#page=154) · [Simply supported beam formulas](https://pont.ist/simply-supported-beam-uniformly-distributed-load/)

The load-sharing approximation in both elastic models treats the identical plate bays and stiffeners as parallel springs with a common center displacement. Total plate stiffness is `D A / (βw b_panel⁴)`, where `A` is full plate area. Each simply supported composite stiffener contributes `384 EI / (5 L³)`, and each fixed-end composite stiffener contributes `384 EI / L³`. The plate force becomes uniform bay pressure and the stiffener force is divided equally among stiffeners. With zero stiffeners, the full pressure acts on the whole plate. Internal bay edges are idealized with the selected support condition. A coupled plate-and-stiffener analysis is needed to resolve their actual restraint and deflected shape.

Automated checks compare square and rectangular plate coefficients with tabulated values, verify beam response and force balance in both orientations, and exercise the Streamlit scenario selector. Comparison against the two SSSS source workbooks is pending their availability. The model uses linear elastic response and idealized supports. Its plate stress check covers center normal bending. Corner twisting, combined stress, stability, and connection design are outside its scope. [Coefficient benchmarks](https://calchandbook.com/guides/plates)

## Project plan

See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the detailed scope, architecture, implementation phases, validation strategy, limitations, and future roadmap.

## Current phase

Phase 1 extraction of the two CCCC spreadsheets is documented in [docs/PHASE_1_CCCC_CALCULATION_SPEC.md](docs/PHASE_1_CCCC_CALCULATION_SPEC.md). Machine-readable regression values are stored in [reference/cccc_golden_cases.json](reference/cccc_golden_cases.json).

Phase 2 produced the reusable section-property engine described in [docs/PHASE_2_SECTION_ENGINE.md](docs/PHASE_2_SECTION_ENGINE.md). It supports flat bars, angles, T-sections, RHS/SHS, channels, attachment orientation, and composite action with a tributary plate strip.

Phase 3 produced the typed CCCC plate calculation engine described in [docs/PHASE_3_CALCULATION_ENGINE.md](docs/PHASE_3_CALCULATION_ENGINE.md). It supports both stiffener orientations, consumes every Phase 2 section family, validates inputs, preserves auditable intermediate values, and reproduces both CCCC workbook reference cases. Stability, connection, and combined-stress checks remain explicitly marked as not implemented.

Phase 4 completed the automated verification program documented in [docs/PHASE_4_VERIFICATION.md](docs/PHASE_4_VERIFICATION.md). The suite verifies workbook regression values, individual equations, both orientation strategies, section-family integration, validation behavior, and exact pass/fail boundaries. All 46 calculation, section, and validation tests pass with no unexplained spreadsheet differences.

Phase 5 produced the Streamlit application, presentation layer, and interactive front- and side-view diagrams documented in [docs/PHASE_5_INTERFACE.md](docs/PHASE_5_INTERFACE.md). The complete installed-environment suite now contains 70 passing tests, including native Streamlit interaction tests for input changes, failed results, zero stiffeners, every section family, centroid alignment, force-to-pressure conversion, and live diagram updates.

Phase 6 completed the formal CCCC prototype review documented in [docs/PHASE_6_CCCC_REVIEW.md](docs/PHASE_6_CCCC_REVIEW.md). The review compared both workbooks with the application, clarified load and coefficient terminology, resolved the engineering-review register by retaining parity assumptions or explicitly deferring incomplete limit states, and established `total_force_v2` as the CCCC expansion baseline. The installed-environment suite now contains 74 passing tests.
