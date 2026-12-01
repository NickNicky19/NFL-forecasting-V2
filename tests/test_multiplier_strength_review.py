"""Synthetic arithmetic checks, not NFL comparisons or strength selection."""
import unittest
from nfl_v2.multiplier_strength_review import factor_at_strength, forecast_at_strength, validate_control_views

class StrengthTests(unittest.TestCase):
    def test_alpha_one_preserves_every_saved_valid_factor(self):
        for i in range(750, 1251):
            f = i / 1000
            self.assertEqual(factor_at_strength(f, 1.0), f)
            self.assertEqual(factor_at_strength(f, 0.0), 1.0)

    def test_uses_production_rounding(self):
        self.assertEqual(forecast_at_strength(2.675, 1.0, 1.0), round(2.675, 2))

    def test_provider_and_zero_are_same_view(self):
        r = dict(control_version='synthetic', input_SHA256='synthetic',
                 source_cutoff_UTC='synthetic', base_source='PROVIDER',
                 base=10.0, raw_provider_point=10.0, saved_factor=1.1,
                 control_forecast=11.0, published_forecast=99.0)
        v = validate_control_views(r)
        self.assertEqual(v['raw_provider'], v['corrected_base_alpha_0'])
        self.assertEqual(v['corrected_base_alpha_0_5'], 10.5)
        self.assertEqual(v['immutable_published_reference'], 99.0)
        r['control_forecast'] = False
        with self.assertRaises(ValueError): validate_control_views(r)

    def test_no_inferred_base_or_fourth_alpha(self):
        with self.assertRaises(ValueError): forecast_at_strength(None, 1.1, 1.0)
        with self.assertRaises(ValueError): factor_at_strength(1.1, 0.75)
        with self.assertRaises(ValueError): factor_at_strength(1.1001, 1.0)

if __name__ == '__main__': unittest.main()
