from unittest import TestCase

from fastapi.testclient import TestClient

from api.main import app


class HybridRouteContractTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_openapi_daily_series_row_exposes_hybrid_optional_fields(self):
        spec = self.client.get('/openapi.json').json()
        row_schema = spec['components']['schemas']['DailySeriesRow']

        props = row_schema.get('properties', {})
        required = set(row_schema.get('required', []))

        # Legacy-required fields remain required.
        for key in [
            'day',
            'et0_mm',
            'eta_mm',
            'kc_act',
            'etf',
            'et_source',
            'confidence_score',
            'dr_mm',
            'taw_mm',
            'raw_mm',
            'rain_mm',
            'peff_mm',
            'ieff_mm',
            'stress_level',
        ]:
            self.assertIn(key, required)

        # Hybrid metadata is present but optional for backward compatibility.
        hybrid_optional = {
            'eta_engine_version',
            'etf_thermal',
            'etf_proxy',
            'interp_distance_days',
            'nearest_thermal_day',
            'days_since_clear_thermal',
            'thermal_valid_frac',
            'thermal_anchor_spread_c',
            'signal_agreement',
            'weather_ok',
            'confidence_components',
            'deep_perc_mm',
            'depletion_frac',
            'wb_explanation',
        }
        for key in hybrid_optional:
            self.assertIn(key, props)
            self.assertNotIn(key, required)

    def test_openapi_recommendation_response_exposes_strategy_optional_fields(self):
        spec = self.client.get('/openapi.json').json()
        rec_schema = spec['components']['schemas']['RecommendationResponse']

        props = rec_schema.get('properties', {})
        required = set(rec_schema.get('required', []))

        for key in ['field_id', 'day', 'recommended_mm', 'priority', 'reason', 'confidence_score']:
            self.assertIn(key, required)

        strategy_optional = {
            'strategy_code',
            'trigger',
            'target_refill_fraction',
            'target_depletion_mm',
            'gross_depth_mm',
            'net_depth_mm',
            'explanation',
        }
        for key in strategy_optional:
            self.assertIn(key, props)
            self.assertNotIn(key, required)
