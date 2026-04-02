from datetime import date
from unittest import TestCase

from api.schemas import DailySeriesRow, RecommendationResponse


class ApiSchemaHybridFieldsTests(TestCase):
    def test_daily_series_row_backward_compatible_payload(self):
        row = DailySeriesRow(
            day=date(2026, 3, 10),
            et0_mm=4.5,
            eta_mm=3.2,
            kc_act=0.71,
            etf=0.72,
            et_source='thermal_anchor',
            confidence_score=78.3,
            dr_mm=25.0,
            taw_mm=82.0,
            raw_mm=42.0,
            rain_mm=0.0,
            peff_mm=0.0,
            ieff_mm=0.0,
            stress_level='mild',
        )
        self.assertIsNone(row.eta_engine_version)
        self.assertIsNone(row.interp_distance_days)

    def test_daily_series_row_accepts_hybrid_metadata_fields(self):
        row = DailySeriesRow(
            day=date(2026, 3, 10),
            et0_mm=4.5,
            eta_mm=3.2,
            kc_act=0.71,
            etf=0.72,
            et_source='interp',
            eta_engine_version='hybrid_v2',
            etf_thermal=0.69,
            etf_proxy=0.74,
            interp_distance_days=2,
            nearest_thermal_day=date(2026, 3, 9),
            days_since_clear_thermal=1,
            thermal_valid_frac=0.62,
            thermal_anchor_spread_c=9.4,
            signal_agreement=0.91,
            weather_ok=True,
            confidence_components='recency_days:1|valid_frac:0.620',
            confidence_score=78.3,
            dr_mm=25.0,
            taw_mm=82.0,
            raw_mm=42.0,
            rain_mm=0.0,
            peff_mm=0.0,
            ieff_mm=0.0,
            deep_perc_mm=0.0,
            depletion_frac=0.31,
            wb_explanation='Dr_t = clamp(...)',
            stress_level='mild',
        )
        self.assertEqual(row.eta_engine_version, 'hybrid_v2')
        self.assertEqual(row.interp_distance_days, 2)

    def test_recommendation_response_backward_compatible_payload(self):
        rec = RecommendationResponse(
            field_id=1,
            day=date(2026, 3, 10),
            recommended_mm=8.5,
            suggested_date=date(2026, 3, 11),
            priority='medium',
            reason='legacy reason',
            confidence_score=74.0,
        )
        self.assertIsNone(rec.strategy_code)
        self.assertIsNone(rec.explanation)

    def test_recommendation_response_accepts_strategy_fields(self):
        rec = RecommendationResponse(
            field_id=1,
            day=date(2026, 3, 10),
            recommended_mm=11.0,
            suggested_date=date(2026, 3, 11),
            priority='high',
            reason='stress_recovery_refill',
            confidence_score=80.0,
            strategy_code='stress_recovery_refill',
            trigger='severe_depletion',
            target_refill_fraction=0.93,
            target_depletion_mm=5.6,
            gross_depth_mm=11.0,
            net_depth_mm=9.35,
            explanation='strategy=stress_recovery_refill; trigger=severe_depletion',
        )
        self.assertEqual(rec.strategy_code, 'stress_recovery_refill')
        self.assertEqual(rec.trigger, 'severe_depletion')
