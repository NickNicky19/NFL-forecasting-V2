"""Independent arithmetic for the frozen three-setting strength review.

This validates supplied control records. It neither admits history nor ranks,
selects, grades, tunes, or releases a forecasting product. Native Python round
is intentional: spreadsheet ROUND is not the production arithmetic contract.
"""
import math

ALPHAS = (0.0, 0.5, 1.0)

def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)

def factor_at_strength(saved_factor, alpha):
    if not finite_number(saved_factor) or not 0.75 <= saved_factor <= 1.25:
        raise ValueError('A valid saved clipped control factor is required')
    if alpha not in ALPHAS or isinstance(alpha, bool):
        raise ValueError('Only the three frozen strength settings are admitted')
    if saved_factor != round(saved_factor, 3):
        raise ValueError('Use the actual saved three-decimal control factor')
    return round(min(max(1 + alpha * (saved_factor - 1), 0.75), 1.25), 3)

def forecast_at_strength(base, saved_factor, alpha):
    if not finite_number(base):
        raise ValueError('Explicit control base required; never infer by division')
    return round(base * factor_at_strength(saved_factor, alpha), 2)

def validate_control_views(record):
    """Check one actual control; published reference parity remains separate."""
    for key in ('control_version', 'input_SHA256', 'source_cutoff_UTC',
                'base_source', 'base', 'saved_factor', 'control_forecast'):
        if record.get(key) is None:
            raise ValueError('Missing control binding ' + key)
    base, factor = record['base'], record['saved_factor']
    if not finite_number(record['control_forecast']):
        raise ValueError('Finite typed control forecast required')
    if forecast_at_strength(base, factor, 1.0) != record['control_forecast']:
        raise ValueError('Alpha=1 must reproduce this exact control')
    out = {'control_version': record['control_version'],
           'corrected_same_formula_alpha_1': record['control_forecast'],
           'corrected_base_alpha_0': forecast_at_strength(base, factor, 0.0),
           'corrected_base_alpha_0_5': forecast_at_strength(base, factor, 0.5),
           'immutable_published_reference': record.get('published_forecast'),
           'raw_provider': None}
    if record['base_source'] == 'PROVIDER':
        raw = record.get('raw_provider_point')
        if not finite_number(raw) or raw != base:
            raise ValueError('Provider control base must bind the literal provider point')
        if out['corrected_base_alpha_0'] != raw:
            raise ValueError('Raw provider and alpha=0 disagree under this contract')
        out['raw_provider'] = raw
    elif record['base_source'] != 'HISTORICAL_FALLBACK':
        raise ValueError('Unqualified base-source stratum')
    return out
