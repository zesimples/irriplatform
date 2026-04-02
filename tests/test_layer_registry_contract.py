from unittest import TestCase

from core.layers import LAYER_REGISTRY


class LayerRegistryContractTests(TestCase):
    def test_required_layers_exist(self):
        required = {
            'eta',
            'et0',
            'soil_moisture_external',
            'rootzone_water_balance_estimate',
            'dry_matter_production',
            'uniformity',
            'leaf_nitrogen',
            'soil_organic_carbon_baseline',
            'soil_carbon_sequestration_estimate',
        }
        self.assertTrue(required.issubset(set(LAYER_REGISTRY.keys())))

    def test_required_trust_classification_by_layer(self):
        expected = {
            'eta': 'DERIVED_MODEL',
            'et0': 'EXTERNAL_PRODUCT',
            'soil_moisture_external': 'EXTERNAL_PRODUCT',
            'dry_matter_production': 'EXTERNAL_PRODUCT',
            'uniformity': 'DERIVED_MODEL',
            'leaf_nitrogen': 'EXPERIMENTAL_MODEL',
            'soil_carbon_sequestration_estimate': 'EXPERIMENTAL_MODEL',
            'soil_organic_carbon_baseline': 'EXTERNAL_PRODUCT',
        }
        for layer_key, trust in expected.items():
            self.assertEqual(LAYER_REGISTRY[layer_key].trust_classification, trust)

    def test_experimental_layers_are_flagged_experimental(self):
        for key in ['leaf_nitrogen', 'soil_carbon_sequestration_estimate']:
            self.assertTrue(LAYER_REGISTRY[key].experimental_flag)
            self.assertEqual(LAYER_REGISTRY[key].trust_classification, 'EXPERIMENTAL_MODEL')

    def test_baseline_soc_is_not_same_layer_as_sequestration(self):
        baseline = LAYER_REGISTRY['soil_organic_carbon_baseline']
        sequestration = LAYER_REGISTRY['soil_carbon_sequestration_estimate']

        self.assertNotEqual(baseline.layer_key, sequestration.layer_key)
        self.assertNotEqual(baseline.display_name, sequestration.display_name)
        self.assertNotEqual(baseline.trust_classification, sequestration.trust_classification)
