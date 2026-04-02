from unittest import TestCase

from core.crop_profiles import (
    DEFAULT_CROP_PROFILES,
    DEFAULT_THRESHOLDS,
    crop_profile_dict,
    get_all_crop_profiles,
    get_crop_profile,
    get_eta_thresholds,
)


class CropProfilesTests(TestCase):
    def test_default_profiles_include_supported_crops(self):
        self.assertEqual(set(DEFAULT_CROP_PROFILES.keys()), {'olive', 'maize', 'almond'})

        olive = get_crop_profile('olive')
        self.assertAlmostEqual(olive.root_depth_m, 1.2)
        self.assertAlmostEqual(olive.depletion_fraction_p, 0.55)
        self.assertAlmostEqual(olive.target_refill_fraction, 0.70)

    def test_unknown_crop_falls_back_to_olive_profile(self):
        unknown = get_crop_profile('banana_orchard')
        olive = get_crop_profile('olive')
        self.assertEqual(unknown.crop_type, olive.crop_type)
        self.assertAlmostEqual(unknown.root_depth_m, olive.root_depth_m)

    def test_profile_override_applies_per_crop(self):
        overrides = {
            'maize': {
                'root_depth_m': 1.15,
                'target_refill_fraction': 0.95,
                'ignored_key': 999,
            }
        }
        maize = get_crop_profile('maize', profile_overrides=overrides)
        self.assertAlmostEqual(maize.root_depth_m, 1.15)
        self.assertAlmostEqual(maize.target_refill_fraction, 0.95)

        # Other crops stay on defaults.
        almond = get_crop_profile('almond', profile_overrides=overrides)
        self.assertAlmostEqual(almond.root_depth_m, DEFAULT_CROP_PROFILES['almond'].root_depth_m)

    def test_threshold_overrides_apply_and_keep_types(self):
        thresholds = get_eta_thresholds(
            {
                'max_interp_gap_days': 9,
                'peff_fraction': 0.72,
                'max_recommendation_mm': 44.0,
                'ignore': 1,
            }
        )
        self.assertEqual(thresholds.max_interp_gap_days, 9)
        self.assertAlmostEqual(thresholds.peff_fraction, 0.72)
        self.assertAlmostEqual(thresholds.max_recommendation_mm, 44.0)

    def test_public_crop_params_mapping_is_backward_compatible(self):
        cp = crop_profile_dict('maize')
        self.assertIn('zr', cp)
        self.assertIn('p', cp)
        self.assertIn('target_refill', cp)
        self.assertAlmostEqual(cp['zr'], DEFAULT_CROP_PROFILES['maize'].root_depth_m)

    def test_get_all_crop_profiles_returns_copy(self):
        profiles = get_all_crop_profiles()
        self.assertEqual(set(profiles.keys()), {'olive', 'maize', 'almond'})

        # Ensure callers can't mutate module defaults through returned mapping.
        profiles.pop('olive')
        fresh = get_all_crop_profiles()
        self.assertIn('olive', fresh)

    def test_default_thresholds_have_expected_values(self):
        self.assertAlmostEqual(DEFAULT_THRESHOLDS.default_irrigation_efficiency, 0.85)
        self.assertAlmostEqual(DEFAULT_THRESHOLDS.max_recommendation_mm, 40.0)
