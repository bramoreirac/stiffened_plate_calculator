"""Boundary-condition coefficient data and interpolation."""

from __future__ import annotations

from math import cosh, isfinite, pi, tanh

from .models import PlateCoefficients


# All-edges-clamped plate under uniform pressure. The data and limiting
# behavior reproduce the two source CCCC spreadsheets.
CCCC_COEFFICIENT_TABLE: tuple[tuple[float, float, float], ...] = (
    (1.0, 0.0138, 0.0513),
    (1.1, 0.0163, 0.0538),
    (1.2, 0.0188, 0.0554),
    (1.5, 0.0249, 0.0573),
    (2.0, 0.0284, 0.0568),
    (3.0, 0.0290, 0.0551),
    (4.0, 0.0291, 0.0547),
)

# Timoshenko and Woinowsky-Krieger, Theory of Plates and Shells, Table 35.
# Deflection is normalized as q b_short^4 / D. The moment coefficient
# is the larger edge-midpoint normal moment magnitude, per q b_short^2.
_CLAMPED_ELASTIC_TABLE = (
    (1.0, 0.00126, 0.0513),
    (1.1, 0.00150, 0.0581),
    (1.2, 0.00172, 0.0639),
    (1.3, 0.00191, 0.0687),
    (1.4, 0.00207, 0.0726),
    (1.5, 0.00220, 0.0757),
    (1.6, 0.00230, 0.0780),
    (1.7, 0.00238, 0.0799),
    (1.8, 0.00245, 0.0812),
    (1.9, 0.00249, 0.0822),
    (2.0, 0.00254, 0.0829),
)


def cccc_coefficients(aspect_ratio: float) -> PlateCoefficients:
    """Return linearly interpolated CCCC deflection and moment coefficients.

    Values at or below the first tabulated ratio and at or above the last
    ratio are clamped, matching the spreadsheets.
    """

    return _interpolate(aspect_ratio, CCCC_COEFFICIENT_TABLE)


def clamped_elastic_coefficients(aspect_ratio: float) -> PlateCoefficients:
    """Return classical clamped plate coefficients for uniform pressure."""
    if not isfinite(aspect_ratio) or aspect_ratio < 1.0:
        raise ValueError("aspect ratio must be finite and at least one")
    if aspect_ratio <= 2.0:
        return _interpolate(aspect_ratio, _CLAMPED_ELASTIC_TABLE)

    # Blend from the last published finite ratio to the fixed strip limit
    # in reciprocal aspect ratio.
    weight = 2.0 / aspect_ratio
    _, beta_w, beta_m = _CLAMPED_ELASTIC_TABLE[-1]
    return PlateCoefficients(
        aspect_ratio,
        weight * beta_w + (1.0 - weight) / 384.0,
        weight * beta_m + (1.0 - weight) / 12.0,
    )


def _interpolate(
    aspect_ratio: float, table: tuple[tuple[float, float, float], ...]
) -> PlateCoefficients:
    if not isfinite(aspect_ratio) or aspect_ratio <= 0:
        raise ValueError("aspect ratio must be a finite value greater than zero")

    first = table[0]
    last = table[-1]
    if aspect_ratio <= first[0]:
        return PlateCoefficients(aspect_ratio, first[1], first[2])
    if aspect_ratio >= last[0]:
        return PlateCoefficients(aspect_ratio, last[1], last[2])

    for lower, upper in zip(table, table[1:]):
        if aspect_ratio <= upper[0]:
            fraction = (aspect_ratio - lower[0]) / (upper[0] - lower[0])
            beta_w = lower[1] + fraction * (upper[1] - lower[1])
            beta_m = lower[2] + fraction * (upper[2] - lower[2])
            return PlateCoefficients(aspect_ratio, beta_w, beta_m)

    raise RuntimeError("unreachable CCCC coefficient interpolation state")


def ssss_coefficients(aspect_ratio: float, poisson_ratio: float) -> PlateCoefficients:
    """Return center deflection and governing normal moment coefficients.

    Use Lévy's single series for a uniformly loaded, simply supported
    Kirchhoff plate. Coefficients are normalized by the short side.
    """
    if not isfinite(aspect_ratio) or aspect_ratio < 1.0:
        raise ValueError("aspect ratio must be finite and at least one")
    if not -1.0 < poisson_ratio < 0.5:
        raise ValueError("Poisson's ratio must be finite and between -1 and 0.5")

    # Start with the exact infinite-strip solution and sum the corrections
    # for the two short edges. Corrections decay exponentially with alpha.
    beta_w = 5.0 / 384.0
    short_curvature = 1.0 / 8.0
    long_curvature = 0.0
    for mode in range(1, 26, 2):
        wave = mode * pi
        alpha = (wave / 2.0) * aspect_ratio
        if alpha >= 40.0:
            break
        sign = (-1) ** (mode // 2)
        sech = 1.0 / cosh(alpha)
        coupling = alpha * tanh(alpha) * sech / 2.0
        beta_w -= 4.0 * sign * (sech + coupling) / wave**5
        short_curvature -= 4.0 * sign * (sech + coupling) / wave**3
        long_curvature += 4.0 * sign * coupling / wave**3

    short_moment = short_curvature + poisson_ratio * long_curvature
    long_moment = long_curvature + poisson_ratio * short_curvature
    return PlateCoefficients(
        aspect_ratio, beta_w, max(abs(short_moment), abs(long_moment))
    )

