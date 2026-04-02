from datetime import date
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.main import app
from api import layer_routes
from database.session import Base
from models import FieldLayerCurrent, LayerDefinition, LayerRun


class LayerEndpointsIntegrationTests(TestCase):
    def setUp(self):
        self.engine = create_engine(
            'sqlite:///:memory:',
            connect_args={'check_same_thread': False},
            poolclass=StaticPool,
        )
        self.TestSession = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

        # Create only the tables needed by the endpoints exercised below.
        Base.metadata.tables['layer_definitions'].create(self.engine)
        Base.metadata.tables['layer_runs'].create(self.engine)
        Base.metadata.tables['field_layer_current'].create(self.engine)
        Base.metadata.tables['field_layer_timeseries'].create(self.engine)

        db = self.TestSession()
        db.add(
            LayerDefinition(
                layer_key='dry_matter_production',
                display_name='Dry Matter Production',
                unit='kg/ha',
                trust_classification='EXTERNAL_PRODUCT',
                category='crop',
                source_type='raster_provider',
                temporal_resolution='irregular',
                spatial_mode='field+raster',
                supports_raster=True,
                supports_field_values=True,
                provider_or_model='external_productivity_raster',
                confidence_enabled=True,
                experimental_flag=False,
                legend_style='viridis',
            )
        )
        db.commit()
        db.close()

        def _override_get_db():
            db = self.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides = {}
        from database.session import get_db

        app.dependency_overrides[get_db] = _override_get_db

        # Avoid requiring the real fields table/PostGIS in this integration scope.
        self._field_patch = patch.object(layer_routes, '_field_or_404', return_value=type('F', (), {'farm_id': 'farm-test'})())
        self._field_patch.start()

        self.client = TestClient(app)

    def tearDown(self):
        self._field_patch.stop()
        app.dependency_overrides = {}

    def test_layers_current_returns_contract_with_trust_fields(self):
        resp = self.client.get('/v1/fields/123/layers/current')
        self.assertEqual(resp.status_code, 200)

        data = resp.json()
        self.assertEqual(len(data), 1)
        row = data[0]

        self.assertEqual(row['layer_key'], 'dry_matter_production')
        self.assertIn('trust_classification', row)
        self.assertIn('confidence', row)
        self.assertIn('experimental_flag', row)
        self.assertIn('provenance', row)
        self.assertIn('quality_flags', row)

    def test_recompute_creates_layer_run_record(self):
        with patch.object(layer_routes, 'ingest_dry_matter_product', return_value=None):
            resp = self.client.post('/v1/fields/123/layers/dry_matter_production/recompute')
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['layer_key'], 'dry_matter_production')

        db = self.TestSession()
        runs = db.scalars(select(LayerRun).where(LayerRun.layer_key == 'dry_matter_production')).all()
        self.assertGreaterEqual(len(runs), 1)
        db.close()
