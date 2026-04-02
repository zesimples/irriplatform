from unittest import TestCase

from fastapi.testclient import TestClient

from api.main import app


class LayerApiContractTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_openapi_has_required_layer_endpoints(self):
        spec = self.client.get('/openapi.json').json()
        paths = spec.get('paths', {})

        required_paths = {
            '/v1/layers',
            '/v1/layers/{layer_key}',
            '/v1/fields/{field_id}/layers/current',
            '/v1/fields/{field_id}/layers/{layer_key}/timeseries',
            '/v1/fields/{field_id}/layers/{layer_key}/map',
            '/v1/fields/{field_id}/layers/{layer_key}/recompute',
        }
        for p in required_paths:
            self.assertIn(p, paths)

    def test_field_layer_value_response_exposes_scientific_honesty_fields(self):
        spec = self.client.get('/openapi.json').json()
        schema = spec['components']['schemas']['FieldLayerValueResponse']

        props = schema.get('properties', {})
        required = set(schema.get('required', []))

        for field in [
            'value',
            'unit',
            'timestamp',
            'trust_classification',
            'confidence',
            'experimental_flag',
            'provenance',
            'quality_flags',
            'status',
            'status_reason',
        ]:
            self.assertIn(field, props)

        # Safety-critical metadata should be mandatory in the response shape.
        for field in [
            'trust_classification',
            'experimental_flag',
        ]:
            self.assertIn(field, required)

    def test_layer_definition_response_has_trust_and_experimental_fields(self):
        spec = self.client.get('/openapi.json').json()
        schema = spec['components']['schemas']['LayerDefinitionResponse']
        props = schema.get('properties', {})

        for field in [
            'layer_key',
            'display_name',
            'unit',
            'trust_classification',
            'provider_or_model',
            'confidence_enabled',
            'experimental_flag',
            'legend_style',
        ]:
            self.assertIn(field, props)
