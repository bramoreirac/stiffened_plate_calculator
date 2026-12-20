import unittest
from dataclasses import replace

from stiffened_plate import (
    BoundaryCondition,
    CalculationModel,
    CheckStatus,
    FlatBarSection,
    InputValidationError,
    SsssAnalysisInput,
    StiffenerOrientation,
    analyze_cccc,
    analyze_ssss,
    ssss_coefficients,
)
from stiffened_plate.coefficients import clamped_elastic_coefficients


class SsssCalculationTests(unittest.TestCase):
    def setUp(self):
        self.inputs = SsssAnalysisInput(
            long_span_in=72.0,
            short_span_in=36.0,
            plate_thickness_in=0.25,
            stiffener_count=2,
            elastic_modulus_ksi=29_000.0,
            poisson_ratio=0.3,
            yield_strength_ksi=36.0,
            uniform_force_lbf=2_592.0,
            stiffener_orientation=StiffenerOrientation.LONG_SPAN,
            stiffener=FlatBarSection(2.0, 0.25),
        )

    def test_plate_coefficients_match_published_benchmarks(self):
        for ratio, deflection, moment in (
            (1.0, 0.00406, 0.0479),
            (2.0, 0.01013, 0.1017),
            (4.0, 0.01282, 0.1235),
        ):
            with self.subTest(aspect_ratio=ratio):
                coefficients = ssss_coefficients(ratio, 0.3)
                self.assertAlmostEqual(coefficients.beta_w, deflection, delta=0.000005)
                self.assertAlmostEqual(coefficients.beta_m, moment, delta=0.00005)
        strip = ssss_coefficients(100.0, 0.3)
        self.assertAlmostEqual(strip.beta_w, 5.0 / 384.0)
        self.assertAlmostEqual(strip.beta_m, 1.0 / 8.0)

    def test_beam_response_and_force_balance_in_both_orientations(self):
        for orientation, span, spacing in (
            (StiffenerOrientation.LONG_SPAN, 72.0, 12.0),
            (StiffenerOrientation.SHORT_SPAN, 36.0, 24.0),
        ):
            with self.subTest(orientation=orientation):
                result = analyze_ssss(replace(self.inputs, stiffener_orientation=orientation))
                load = result.load_sharing
                section = result.composite_section
                self.assertIsNotNone(section)
                self.assertEqual(result.panel.stiffener_span_in, span)
                self.assertEqual(result.panel.spacing_in, spacing)
                self.assertEqual(result.pressure_psi, 1.0)
                force = load.tributary_stiffener_load_lbf
                self.assertGreater(force, 0.0)
                self.assertAlmostEqual(
                    force * self.inputs.stiffener_count
                    + load.effective_plate_pressure_psi * result.plate_area_in2,
                    self.inputs.uniform_force_lbf,
                )
                self.assertAlmostEqual(result.response.stiffener_moment_lbf_in, force * span / 8)
                self.assertAlmostEqual(
                    result.response.stiffener_deflection_in,
                    5 * force * span**3 / (384 * section.flexural_rigidity_lbf_in2),
                )
                self.assertAlmostEqual(
                    result.response.plate_deflection_in,
                    result.response.stiffener_deflection_in,
                )

    def test_unstiffened_plate_uses_full_pressure(self):
        result = analyze_ssss(replace(self.inputs, stiffener_count=0, stiffener=None))
        self.assertEqual(result.load_sharing.effective_plate_pressure_psi, 1.0)
        self.assertEqual(result.load_sharing.tributary_stiffener_load_lbf, 0.0)
        self.assertEqual(result.panel_coefficients, result.overall_coefficients)
        self.assertAlmostEqual(
            result.response.plate_moment_lbf_in_per_in, 0.1017 * 36**2, delta=0.00005 * 36**2
        )
        self.assertEqual(result.checks.stiffener_yield.status, CheckStatus.NOT_APPLICABLE)

    def test_models_reject_mismatched_boundary_or_version(self):
        for changes in (
            {"boundary_condition": BoundaryCondition.CCCC},
            {"calculation_model": CalculationModel.TOTAL_FORCE_V2},
        ):
            with self.subTest(changes=changes), self.assertRaises(InputValidationError):
                analyze_ssss(replace(self.inputs, **changes))
        with self.assertRaises(InputValidationError):
            analyze_cccc(self.inputs)

    def test_classical_clamped_plate_benchmarks(self):
        for ratio, deflection, moment in (
            (1.0, 0.00126, 0.0513),
            (1.5, 0.00220, 0.0757),
            (2.0, 0.00254, 0.0829),
        ):
            with self.subTest(aspect_ratio=ratio):
                result = clamped_elastic_coefficients(ratio)
                self.assertAlmostEqual(result.beta_w, deflection)
                self.assertAlmostEqual(result.beta_m, moment)
        limit = clamped_elastic_coefficients(1e12)
        self.assertAlmostEqual(limit.beta_w, 1.0 / 384.0)
        self.assertAlmostEqual(limit.beta_m, 1.0 / 12.0)

    def test_elastic_cccc_is_stiffer_than_ssss_for_matched_inputs(self):
        for orientation in StiffenerOrientation:
            for count in (0, 1, 2, 5):
                with self.subTest(orientation=orientation, count=count):
                    inputs = replace(
                        self.inputs,
                        stiffener_orientation=orientation,
                        stiffener_count=count,
                        stiffener=self.inputs.stiffener if count else None,
                    )
                    cccc = analyze_cccc(
                        replace(
                            inputs,
                            boundary_condition=BoundaryCondition.CCCC,
                            calculation_model=CalculationModel.CCCC_ELASTIC_V1,
                        )
                    )
                    ssss = analyze_ssss(inputs)
                    self.assertLess(
                        cccc.response.maximum_deflection_in,
                        ssss.response.maximum_deflection_in,
                    )
                    load = cccc.load_sharing
                    self.assertAlmostEqual(
                        load.tributary_stiffener_load_lbf * count
                        + load.effective_plate_pressure_psi * cccc.plate_area_in2,
                        inputs.uniform_force_lbf,
                    )
                    if count:
                        span = cccc.panel.stiffener_span_in
                        force = load.tributary_stiffener_load_lbf
                        ei = cccc.composite_section.flexural_rigidity_lbf_in2
                        self.assertAlmostEqual(
                            cccc.response.stiffener_deflection_in, force * span**3 / (384 * ei)
                        )
                        self.assertAlmostEqual(
                            cccc.response.stiffener_moment_lbf_in, force * span / 12
                        )
