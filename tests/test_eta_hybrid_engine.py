from datetime import date
from unittest import TestCase

from core.config import settings
from core.crop_profiles import get_eta_thresholds
from eta_engine.eta_pipeline import run_eta_pipeline
from eta_engine.etf_gapfill import gapfill_etf_series
from eta_engine.etf_thermal import ThermalEtfPoint
from eta_engine.etf_vegetation import vegetation_proxy_etf
from workers.daily_compute import _use_hybrid_v2_eta_engine


class EtaHybridEngineTests(TestCase):
    def test_vegetation_proxy_etf_clips_values(self):
        self.assertAlmostEqual(float(vegetation_proxy_etf(0.0)), 0.15)
        self.assertAlmostEqual(float(vegetation_proxy_etf(-1.0)), 0.05)
        self.assertAlmostEqual(float(vegetation_proxy_etf(2.0)), 1.2)
        self.assertIsNone(vegetation_proxy_etf(None))

    def test_gapfill_prefers_interp_then_proxy_then_default(self):
        out = gapfill_etf_series(
            start_day=date(2026, 3, 1),
            end_day=date(2026, 3, 5),
            thermal_etf_by_day={
                '2026-03-01': 0.40,
                '2026-03-05': 0.80,
            },
            proxy_etf_by_day={
                '2026-03-03': 0.66,
            },
            max_interp_gap_days=6,
        )
        self.assertEqual(out['2026-03-01'].source_mode, 'thermal')
        self.assertEqual(out['2026-03-02'].source_mode, 'interp')
        self.assertEqual(out['2026-03-03'].source_mode, 'interp')
        self.assertEqual(out['2026-03-04'].source_mode, 'interp')
        self.assertEqual(out['2026-03-05'].source_mode, 'thermal')

        # If interpolation window is constrained, proxy/default path is used.
        out_tight = gapfill_etf_series(
            start_day=date(2026, 3, 1),
            end_day=date(2026, 3, 5),
            thermal_etf_by_day={
                '2026-03-01': 0.40,
                '2026-03-05': 0.80,
            },
            proxy_etf_by_day={
                '2026-03-03': 0.66,
            },
            max_interp_gap_days=2,
        )
        self.assertEqual(out_tight['2026-03-03'].source_mode, 'proxy')

    def test_eta_pipeline_computes_eta_kc_confidence(self):
        thresholds = get_eta_thresholds()
        out = run_eta_pipeline(
            start_day=date(2026, 3, 1),
            end_day=date(2026, 3, 3),
            thermal_points_by_day={
                '2026-03-01': ThermalEtfPoint(
                    day='2026-03-01',
                    etf=0.52,
                    source_mode='thermal_anchor',
                    valid_frac=0.72,
                    anchor_spread_c=11.0,
                    qa_diag=[],
                ),
                '2026-03-03': ThermalEtfPoint(
                    day='2026-03-03',
                    etf=0.64,
                    source_mode='thermal_anchor',
                    valid_frac=0.66,
                    anchor_spread_c=9.5,
                    qa_diag=[],
                ),
            },
            ndvi_by_day={
                '2026-03-01': 0.35,
                '2026-03-02': 0.42,
                '2026-03-03': 0.48,
            },
            et0_by_day={
                '2026-03-01': 4.1,
                '2026-03-02': 4.2,
                '2026-03-03': 4.0,
            },
            thresholds=thresholds,
        )
        self.assertEqual(len(out), 3)
        mid = out['2026-03-02']
        self.assertIn(mid.source_mode, {'interp', 'proxy', 'carry'})
        self.assertGreater(mid.eta_mm, 0.0)
        self.assertGreaterEqual(mid.kc_act, 0.0)
        self.assertGreaterEqual(mid.confidence_raw, 0.0)
        self.assertLessEqual(mid.confidence_raw, 100.0)

    def test_engine_version_gate(self):
        prev = settings.eta_engine_version
        try:
            settings.eta_engine_version = 'hybrid_v2'
            self.assertTrue(_use_hybrid_v2_eta_engine())

            settings.eta_engine_version = 'v1'
            self.assertFalse(_use_hybrid_v2_eta_engine())
        finally:
            settings.eta_engine_version = prev
