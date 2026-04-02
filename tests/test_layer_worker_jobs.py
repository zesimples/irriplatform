from datetime import date, datetime, timezone
from unittest import TestCase
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.session import Base
from models import ETResult, FieldLayerCurrent, FieldLayerTimeseries, LayerDefinition, LayerRun
from services.dry_matter_provider import DryMatterProduct
from workers.layer_jobs import _store_dry_matter_product, compute_eta_layer, run_leaf_n_model


class LayerWorkerJobsTests(TestCase):
    def setUp(self):
        self.engine = create_engine(
            'sqlite:///:memory:',
            connect_args={'check_same_thread': False},
            poolclass=StaticPool,
        )
        self.TestSession = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

        # Create only tables touched by compute_eta_layer.
        Base.metadata.tables['layer_definitions'].create(self.engine)
        Base.metadata.tables['layer_runs'].create(self.engine)
        Base.metadata.tables['field_layer_current'].create(self.engine)
        Base.metadata.tables['field_layer_timeseries'].create(self.engine)
        Base.metadata.tables['raster_assets'].create(self.engine)
        Base.metadata.tables['et_results'].create(self.engine)

        db = self.TestSession()
        db.add(
            LayerDefinition(
                layer_key='eta',
                display_name='Actual Evapotranspiration',
                unit='mm/day',
                trust_classification='DERIVED_MODEL',
                category='water',
                source_type='internal_model',
                temporal_resolution='daily',
                spatial_mode='field',
                supports_raster=False,
                supports_field_values=True,
                provider_or_model='hybrid_v2_eta_pipeline',
                confidence_enabled=True,
                experimental_flag=False,
                legend_style='blue_red_linear',
            )
        )
        db.add(
            LayerDefinition(
                layer_key='leaf_nitrogen',
                display_name='Nitrogen in Leaves',
                unit='N %',
                trust_classification='EXPERIMENTAL_MODEL',
                category='nutrition',
                source_type='experimental_model',
                temporal_resolution='irregular',
                spatial_mode='field',
                supports_raster=False,
                supports_field_values=True,
                provider_or_model='leaf_n_spectral_model_v1',
                confidence_enabled=True,
                experimental_flag=True,
                legend_style='purple_yellow_linear',
            )
        )
        db.add(
            LayerDefinition(
                layer_key='dry_matter_production',
                display_name='Dry Matter Production',
                unit='kg DM/ha/day',
                trust_classification='EXTERNAL_PRODUCT',
                category='crop',
                source_type='raster_provider',
                temporal_resolution='10-daily',
                spatial_mode='field+raster',
                supports_raster=True,
                supports_field_values=True,
                provider_or_model='clms_dmp_stac',
                confidence_enabled=True,
                experimental_flag=False,
                legend_style='viridis',
            )
        )
        db.add(
            ETResult(
                field_id=7,
                day=date(2026, 3, 16),
                etf=0.72,
                eta_mm=3.4,
                kc_act=0.7,
                source_mode='thermal_anchor',
                confidence_score=82.0,
                confidence_score_raw=82.0,
                uncertainty_penalty=0.0,
                qa_status='ok',
                qa_flags='src:thermal_anchor',
            )
        )
        db.commit()
        db.close()

    def test_compute_eta_layer_writes_run_and_current_timeseries(self):
        with patch('workers.layer_jobs.SessionLocal', self.TestSession):
            compute_eta_layer(7)

        db = self.TestSession()
        run = db.scalar(select(LayerRun).where(LayerRun.layer_key == 'eta').order_by(LayerRun.id.desc()))
        self.assertIsNotNone(run)
        self.assertEqual(run.status, 'completed')

        cur = db.scalar(select(FieldLayerCurrent).where(FieldLayerCurrent.field_id == 7, FieldLayerCurrent.layer_key == 'eta'))
        self.assertIsNotNone(cur)
        self.assertEqual(cur.trust_classification, 'DERIVED_MODEL')
        self.assertAlmostEqual(cur.value, 3.4, places=4)
        self.assertEqual(cur.unit, 'mm/day')
        self.assertIsNotNone(cur.confidence)

        ts_rows = db.scalars(select(FieldLayerTimeseries).where(FieldLayerTimeseries.field_id == 7, FieldLayerTimeseries.layer_key == 'eta')).all()
        self.assertEqual(len(ts_rows), 1)
        self.assertEqual(ts_rows[0].trust_classification, 'DERIVED_MODEL')
        db.close()

    def test_leaf_n_unavailable_state_is_persisted(self):
        with patch('workers.layer_jobs.SessionLocal', self.TestSession):
            run_leaf_n_model(7)

        db = self.TestSession()
        cur = db.scalar(select(FieldLayerCurrent).where(FieldLayerCurrent.field_id == 7, FieldLayerCurrent.layer_key == 'leaf_nitrogen'))
        self.assertIsNotNone(cur)
        self.assertIsNone(cur.value)
        self.assertEqual(cur.trust_classification, 'EXPERIMENTAL_MODEL')
        self.assertEqual(cur.quality_flags, 'experimental_unavailable')
        self.assertIn('model_version=leaf_n_spectral_model_v1', cur.provenance or '')
        db.close()

    def test_dry_matter_product_persists_real_value_and_raster_metadata(self):
        db = self.TestSession()
        run = LayerRun(layer_key='dry_matter_production', field_id=7, status='running', triggered_by='test')
        db.add(run)
        db.commit()
        db.refresh(run)

        product = DryMatterProduct(
            asset_id='dmp::item-1',
            timestamp=datetime(2026, 3, 1, tzinfo=timezone.utc),
            period_start=datetime(2026, 2, 21, tzinfo=timezone.utc),
            period_end=datetime(2026, 2, 28, tzinfo=timezone.utc),
            storage_uri='https://example.com/dmp.tif',
            resolution_m=300.0,
            bounds=[-9.5, 38.5, -9.1, 38.8],
            source_dataset='CLMS-DMP',
            product_version='v2',
            processing_level='nrt',
            unit='kg DM/ha/day',
            aggregation_native='10-daily',
            field_value_hint=42.5,
            extraction_method='zonal_mean_300m_or_provider_hint',
        )

        with patch('workers.layer_jobs.extract_mean_from_raster_uri') as z:
            z.return_value.mean_value = 41.8
            z.return_value.valid_pixel_count = 5
            z.return_value.total_pixel_count = 8
            z.return_value.coverage_fraction = 0.625
            z.return_value.method = 'rasterio_mask'
            z.return_value.note = None
            _store_dry_matter_product(db, run, 7, {'type': 'Polygon', 'coordinates': []}, product)
            db.commit()

        cur = db.scalar(select(FieldLayerCurrent).where(FieldLayerCurrent.field_id == 7, FieldLayerCurrent.layer_key == 'dry_matter_production'))
        self.assertIsNotNone(cur)
        self.assertAlmostEqual(cur.value, 41.8, places=3)
        self.assertEqual(cur.unit, 'kg DM/ha/day')
        self.assertEqual(cur.trust_classification, 'EXTERNAL_PRODUCT')
        self.assertIn('aggregation_type=raw_10d', cur.provenance or '')

        ts = db.scalars(select(FieldLayerTimeseries).where(FieldLayerTimeseries.field_id == 7, FieldLayerTimeseries.layer_key == 'dry_matter_production')).all()
        self.assertGreaterEqual(len(ts), 1)

        db.close()
