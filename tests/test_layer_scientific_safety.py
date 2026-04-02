from unittest import TestCase

from core.layers import LAYER_REGISTRY


class LayerScientificSafetyTests(TestCase):
    def test_experimental_layers_are_never_measured(self):
        experimental = [k for k, v in LAYER_REGISTRY.items() if v.experimental_flag]
        self.assertGreater(len(experimental), 0)

        for key in experimental:
            spec = LAYER_REGISTRY[key]
            self.assertEqual(spec.trust_classification, 'EXPERIMENTAL_MODEL')
            self.assertNotEqual(spec.trust_classification, 'MEASURED')

    def test_sequestration_is_explicitly_separate_from_baseline(self):
        baseline = LAYER_REGISTRY['soil_organic_carbon_baseline']
        sequestration = LAYER_REGISTRY['soil_carbon_sequestration_estimate']

        self.assertEqual(baseline.trust_classification, 'EXTERNAL_PRODUCT')
        self.assertEqual(sequestration.trust_classification, 'EXPERIMENTAL_MODEL')

        self.assertNotEqual(baseline.layer_key, sequestration.layer_key)
        self.assertIn('Baseline', baseline.display_name)
        self.assertIn('Sequestration', sequestration.display_name)

    def test_soil_moisture_external_and_rootzone_estimate_are_not_conflated(self):
        sm = LAYER_REGISTRY['soil_moisture_external']
        rz = LAYER_REGISTRY['rootzone_water_balance_estimate']

        self.assertEqual(sm.trust_classification, 'EXTERNAL_PRODUCT')
        self.assertEqual(rz.trust_classification, 'DERIVED_MODEL')

        self.assertNotEqual(sm.layer_key, rz.layer_key)
        self.assertNotEqual(sm.unit, rz.unit)
        self.assertIn('External', sm.display_name)
        self.assertIn('Root-zone', rz.display_name)
