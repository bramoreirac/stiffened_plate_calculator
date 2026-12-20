"""Stiffened-plate calculation engine."""

from __future__ import annotations

from math import isfinite
from typing import TypeVar

from .coefficients import cccc_coefficients, clamped_elastic_coefficients, ssss_coefficients
from .models import (
    AnalysisChecks,
    BoundaryCondition,
    CalculationModel,
    CheckResult,
    CheckStatus,
    CcccAnalysisInput,
    CcccAnalysisResult,
    CompositeSectionResult,
    LoadSharingResult,
    PanelGeometry,
    ResponseResult,
    SsssAnalysisInput,
    SsssAnalysisResult,
    StiffenerOrientation,
)
from .sections import CompositeSection


class InputValidationError(ValueError):
    """Raised when an analysis input is outside the supported model domain."""


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool):
        return False
    try:
        return isfinite(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def _require_finite_positive(name: str, value: float) -> None:
    if not _is_finite_number(value) or value <= 0:
        raise InputValidationError(f"{name} must be a finite value greater than zero")


def _require_finite_nonnegative(name: str, value: float) -> None:
    if not _is_finite_number(value) or value < 0:
        raise InputValidationError(f"{name} must be a finite value not less than zero")


def validate_cccc_input(data: CcccAnalysisInput) -> None:
    """Validate inputs before any engineering calculations are performed."""

    if data.boundary_condition is not BoundaryCondition.CCCC:
        raise InputValidationError("the CCCC analysis requires CCCC boundaries")
    if (
        data.calculation_model is not CalculationModel.TOTAL_FORCE_V2
        and data.calculation_model is not CalculationModel.CCCC_ELASTIC_V1
    ):
        raise InputValidationError("select total_force_v2 or cccc_elastic_v1 for CCCC")
    _validate_inputs(data)


def _validate_inputs(data: CcccAnalysisInput) -> None:
    if not isinstance(data.stiffener_orientation, StiffenerOrientation):
        raise InputValidationError("stiffener orientation is not supported")

    _require_finite_positive("long span", data.long_span_in)
    _require_finite_positive("short span", data.short_span_in)
    if data.long_span_in < data.short_span_in:
        raise InputValidationError("long span must be greater than or equal to short span")
    _require_finite_positive("plate thickness", data.plate_thickness_in)

    if isinstance(data.stiffener_count, bool) or not isinstance(data.stiffener_count, int):
        raise InputValidationError("stiffener count must be an integer")
    if data.stiffener_count < 0:
        raise InputValidationError("stiffener count must not be negative")
    if data.stiffener_count > 0 and data.stiffener is None:
        raise InputValidationError("a stiffener section is required when count is positive")

    _require_finite_positive("elastic modulus", data.elastic_modulus_ksi)
    if (
        not _is_finite_number(data.poisson_ratio)
        or not -1.0 < data.poisson_ratio < 0.5
    ):
        raise InputValidationError("Poisson's ratio must be finite and between -1 and 0.5")
    _require_finite_positive("yield strength", data.yield_strength_ksi)
    _require_finite_nonnegative("uniform force", data.uniform_force_lbf)
    _require_finite_positive(
        "deflection-limit denominator", data.deflection_limit_denominator
    )

    if data.stiffener is not None:
        try:
            data.stiffener.geometry()
        except (AttributeError, TypeError, ValueError) as exc:
            raise InputValidationError(f"invalid stiffener section: {exc}") from exc


def _panel_geometry(data: CcccAnalysisInput) -> PanelGeometry:
    if data.stiffener_orientation is StiffenerOrientation.LONG_SPAN:
        stiffener_span = data.long_span_in
        spacing = data.short_span_in / (data.stiffener_count + 1)
        if data.stiffener_count > 0:
            long_side = data.long_span_in
            short_side = spacing
        else:
            long_side = data.long_span_in
            short_side = data.short_span_in
    else:
        stiffener_span = data.short_span_in
        spacing = data.long_span_in / (data.stiffener_count + 1)
        long_side = max(data.short_span_in, spacing)
        short_side = min(data.short_span_in, spacing)

    return PanelGeometry(
        stiffener_span_in=stiffener_span,
        spacing_in=spacing,
        long_side_in=long_side,
        short_side_in=short_side,
        aspect_ratio=max(long_side / short_side, 1.0),
    )


def _evaluated_check(
    name: str, demand: float, limit: float, unit: str, note: str = ""
) -> CheckResult:
    return CheckResult(
        name=name,
        status=CheckStatus.PASS if demand <= limit else CheckStatus.FAIL,
        demand=demand,
        limit=limit,
        utilization=demand / limit,
        unit=unit,
        note=note,
    )


def _pending_check(name: str, *, applicable: bool, note: str) -> CheckResult:
    return CheckResult(
        name=name,
        status=(CheckStatus.NOT_IMPLEMENTED if applicable else CheckStatus.NOT_APPLICABLE),
        note=note,
    )


def analyze_cccc(data: CcccAnalysisInput) -> CcccAnalysisResult:
    """Analyze a CCCC plate from a total uniformly distributed force.

    Pressure is the entered total force divided by the full plate area. The
    Select cccc_elastic_v1 to compare with SSSS using the same load-sharing
    model, or total_force_v2 to reproduce the source workbook calculations.
    """

    validate_cccc_input(data)
    return _analyze(data, CcccAnalysisResult)


def analyze_ssss(data: SsssAnalysisInput) -> SsssAnalysisResult:
    """Analyze simply supported panels and stiffeners under uniform loading."""
    if data.boundary_condition is not BoundaryCondition.SSSS:
        raise InputValidationError("the SSSS analysis requires SSSS boundaries")
    if data.calculation_model is not CalculationModel.SSSS_ELASTIC_V1:
        raise InputValidationError("the SSSS analysis requires ssss_elastic_v1")
    _validate_inputs(data)
    return _analyze(data, SsssAnalysisResult)


_Result = TypeVar("_Result", bound=CcccAnalysisResult)


def _analyze(data: CcccAnalysisInput, result_type: type[_Result]) -> _Result:
    simply_supported = data.boundary_condition is BoundaryCondition.SSSS
    workbook_model = data.calculation_model is CalculationModel.TOTAL_FORCE_V2
    elastic_modulus_psi = data.elastic_modulus_ksi * 1000.0
    plate_area_in2 = data.long_span_in * data.short_span_in
    pressure_psi = data.uniform_force_lbf / plate_area_in2
    plate_rigidity = (
        elastic_modulus_psi
        * data.plate_thickness_in**3
        / (12.0 * (1.0 - data.poisson_ratio**2))
    )
    panel = _panel_geometry(data)
    overall_ratio = data.long_span_in / data.short_span_in
    if simply_supported:
        overall = ssss_coefficients(overall_ratio, data.poisson_ratio)
        panel_coefficients = ssss_coefficients(panel.aspect_ratio, data.poisson_ratio)
    elif workbook_model:
        overall = cccc_coefficients(overall_ratio)
        panel_coefficients = cccc_coefficients(panel.aspect_ratio)
    else:
        overall = clamped_elastic_coefficients(overall_ratio)
        panel_coefficients = clamped_elastic_coefficients(panel.aspect_ratio)

    composite_result: CompositeSectionResult | None = None
    composite_inertia = 0.0
    composite_ei = 0.0
    bottom_fibre_distance = 0.0
    stress_fibre_distance = 0.0
    warnings: list[str] = []

    if data.stiffener_count > 0:
        assert data.stiffener is not None
        bare = data.stiffener.geometry()
        composite = CompositeSection(
            plate_width=panel.spacing_in,
            plate_thickness=data.plate_thickness_in,
            stiffener=data.stiffener,
        ).geometry()
        props = composite.properties
        bare_props = bare.properties
        plate_area = panel.spacing_in * data.plate_thickness_in
        plate_centroid = data.plate_thickness_in / 2.0
        stiffener_centroid = data.plate_thickness_in + bare_props.centroid_y
        plate_inertia = (
            panel.spacing_in * data.plate_thickness_in**3 / 12.0
            + plate_area * (props.centroid_y - plate_centroid) ** 2
        )
        stiffener_inertia = (
            bare_props.ix
            + bare_props.area * (stiffener_centroid - props.centroid_y) ** 2
        )
        composite_inertia = props.ix
        composite_ei = elastic_modulus_psi * composite_inertia
        bottom_fibre_distance = props.c_bottom
        stress_fibre_distance = (
            props.c_bottom if workbook_model else max(props.c_top, props.c_bottom)
        )
        composite_result = CompositeSectionResult(
            shape=bare.shape,
            attachment=bare.attachment,
            plate_area_in2=plate_area,
            stiffener_area_in2=bare_props.area,
            plate_centroid_in=plate_centroid,
            stiffener_centroid_in=stiffener_centroid,
            centroid_x_in=props.centroid_x,
            centroid_y_in=props.centroid_y,
            plate_inertia_in4=plate_inertia,
            stiffener_inertia_in4=stiffener_inertia,
            inertia_x_in4=composite_inertia,
            inertia_y_in4=props.iy,
            product_inertia_in4=props.ixy,
            bottom_fibre_distance_in=bottom_fibre_distance,
            elastic_section_modulus_bottom_in3=(
                composite_inertia / bottom_fibre_distance
            ),
            flexural_rigidity_lbf_in2=composite_ei,
        )
        if abs(props.ixy) > max(1e-12, 1e-10 * composite_inertia):
            warnings.append(
                "The composite section has nonzero product inertia; the analysis "
                "uses Ix only and does not evaluate unsymmetrical-bending coupling."
            )

    if workbook_model:
        beam_stiffness_factor = 192.0
    else:
        beam_stiffness_factor = 384.0 / 5.0 if simply_supported else 384.0
    stiffener_spring = (
        data.stiffener_count
        * beam_stiffness_factor
        * composite_ei
        / panel.stiffener_span_in**3
        if data.stiffener_count > 0
        else 0.0
    )
    if not workbook_model:
        plate_spring = (
            plate_rigidity * plate_area_in2
            / (panel_coefficients.beta_w * panel.short_side_in**4)
        )
    else:
        plate_spring = (
            384.0
            * plate_rigidity
            * panel.stiffener_span_in
            / (5.0 * panel.spacing_in**4)
        )
    if data.stiffener_count > 0:
        stiffener_fraction = stiffener_spring / (stiffener_spring + plate_spring)
    else:
        stiffener_fraction = 0.0
    plate_fraction = (
        1.0 - stiffener_fraction if workbook_model
        else plate_spring / (stiffener_spring + plate_spring)
    )
    effective_plate_pressure = plate_fraction * pressure_psi
    tributary_load = pressure_psi * panel.spacing_in * panel.stiffener_span_in
    if not workbook_model:
        tributary_load = (
            data.uniform_force_lbf * stiffener_fraction / data.stiffener_count
            if data.stiffener_count > 0
            else 0.0
        )

    plate_deflection = (
        panel_coefficients.beta_w
        * effective_plate_pressure
        * panel.short_side_in**4
        / plate_rigidity
    )
    plate_moment = (
        panel_coefficients.beta_m
        * effective_plate_pressure
        * panel.short_side_in**2
    )
    plate_stress = 6.0 * plate_moment / data.plate_thickness_in**2 / 1000.0

    if data.stiffener_count > 0:
        stiffener_deflection = (
            tributary_load * panel.stiffener_span_in**3
            / (beam_stiffness_factor * composite_ei)
        )
        moment_divisor = 8.0 if workbook_model or simply_supported else 12.0
        stiffener_moment = tributary_load * panel.stiffener_span_in / moment_divisor
        stiffener_stress = (
            stiffener_moment
            * stress_fibre_distance
            / composite_inertia
            / 1000.0
        )
    else:
        stiffener_deflection = 0.0
        stiffener_moment = 0.0
        stiffener_stress = 0.0

    maximum_deflection = max(plate_deflection, stiffener_deflection)
    if not workbook_model and plate_deflection >= data.plate_thickness_in:
        warnings.append(
            "Calculated plate deflection reaches or exceeds the plate thickness. "
            "Large-deflection effects may be significant."
        )
    allowable_deflection = (
        data.short_span_in / data.deflection_limit_denominator
    )
    response = ResponseResult(
        plate_deflection_in=plate_deflection,
        stiffener_deflection_in=stiffener_deflection,
        maximum_deflection_in=maximum_deflection,
        allowable_deflection_in=allowable_deflection,
        plate_moment_lbf_in_per_in=plate_moment,
        plate_stress_ksi=plate_stress,
        stiffener_moment_lbf_in=stiffener_moment,
        stiffener_stress_ksi=stiffener_stress,
    )

    stiffener_exists = data.stiffener_count > 0
    checks = AnalysisChecks(
        deflection=_evaluated_check(
            "Deflection", maximum_deflection, allowable_deflection, "in"
        ),
        plate_yield=_evaluated_check(
            "Plate elastic bending yield",
            plate_stress,
            data.yield_strength_ksi,
            "ksi",
        ),
        stiffener_yield=(
            _evaluated_check(
                "Stiffener elastic bending yield",
                stiffener_stress,
                data.yield_strength_ksi,
                "ksi",
            )
            if stiffener_exists
            else _pending_check(
                "Stiffener elastic bending yield",
                applicable=False,
                note="No stiffeners are present.",
            )
        ),
        plate_stability=_pending_check(
            "Plate stability",
            applicable=True,
            note="Effective-width and plate-buckling checks are not implemented.",
        ),
        stiffener_stability=_pending_check(
            "Stiffener section stability",
            applicable=stiffener_exists,
            note=(
                "Local, torsional, flexural-torsional, lateral, and tripping "
                "checks are not implemented."
                if stiffener_exists
                else "No stiffeners are present."
            ),
        ),
        connection=_pending_check(
            "Plate-to-stiffener connection",
            applicable=stiffener_exists,
            note=(
                "Weld and load-transfer checks are not implemented."
                if stiffener_exists
                else "No stiffeners are present."
            ),
        ),
        combined_stress=_pending_check(
            "Combined plate and stiffener stress",
            applicable=stiffener_exists,
            note=(
                "The analysis checks local plate and composite stiffener "
                "stresses separately."
                if stiffener_exists
                else "No composite stiffener stress exists to combine."
            ),
        ),
    )

    elastic_assumptions = (
        "The plate and stiffeners share the total force in proportion to their "
        "aggregate spring stiffnesses based on the panel center and beam midspan "
        "deflections under uniform loads.",
        "The allocated force per stiffener is distributed uniformly along its span. "
        "Stiffener stress uses the governing composite extreme fibre.",
    )
    if simply_supported:
        boundary_assumptions = (
            "All four outer plate edges and all calculated subpanel edges are "
            "idealized as simply supported. Each stiffener has simply supported ends.",
            *elastic_assumptions,
            "Plate stress uses the larger absolute normal bending moment at the "
            "panel center from the Lévy thin-plate solution.",
        )
    elif workbook_model:
        boundary_assumptions = (
            "All four plate edges and all calculated subpanel edges are clamped.",
            "The plate pressure is reduced by spring load sharing; the stiffener "
            "response uses the full tributary pressure.",
            "The tributary pressure resultant is treated as a fixed-fixed "
            "center point load using the spreadsheet constants 192 and 8.",
        )
    else:
        boundary_assumptions = (
            "All four outer plate edges and all calculated subpanel edges are "
            "idealized as clamped. Each stiffener has fixed ends.",
            *elastic_assumptions,
            "Plate stress uses the governing edge-midpoint normal moment from "
            "the classical clamped plate table. The beam support moment governs.",
        )
    return result_type(
        inputs=data,
        elastic_modulus_psi=elastic_modulus_psi,
        plate_area_in2=plate_area_in2,
        pressure_psi=pressure_psi,
        plate_rigidity_lbf_in=plate_rigidity,
        overall_coefficients=overall,
        panel=panel,
        panel_coefficients=panel_coefficients,
        composite_section=composite_result,
        load_sharing=LoadSharingResult(
            stiffener_spring_stiffness_lbf_per_in=stiffener_spring,
            plate_spring_stiffness_lbf_per_in=plate_spring,
            stiffener_load_fraction=stiffener_fraction,
            plate_load_fraction=plate_fraction,
            effective_plate_pressure_psi=effective_plate_pressure,
            tributary_stiffener_load_lbf=tributary_load,
        ),
        response=response,
        checks=checks,
        assumptions=(
            boundary_assumptions[0],
            "The entered total force is distributed uniformly over the full plate "
            "area; pressure equals force divided by area.",
            "The effective plate width equals the full stiffener spacing.",
            *boundary_assumptions[1:],
            "Governing deflection is the larger, not the sum, of plate-panel and "
            "stiffener deflections; material and response behavior are elastic.",
        ),
        warnings=tuple(warnings),
    )
