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


def cccc_coefficients(aspect_ratio: float) -> PlateCoefficients:
    """Return linearly interpolated CCCC deflection and moment coefficients.

    Values at or below the first tabulated ratio and at or above the last
    ratio are clamped, matching the spreadsheets.
    """

    if not isfinite(aspect_ratio) or aspect_ratio <= 0:
        raise ValueError("aspect ratio must be a finite value greater than zero")

    first = CCCC_COEFFICIENT_TABLE[0]
    last = CCCC_COEFFICIENT_TABLE[-1]
    if aspect_ratio <= first[0]:
        return PlateCoefficients(aspect_ratio, first[1], first[2])
    if aspect_ratio >= last[0]:
        return PlateCoefficients(aspect_ratio, last[1], last[2])

    for lower, upper in zip(CCCC_COEFFICIENT_TABLE, CCCC_COEFFICIENT_TABLE[1:]):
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

