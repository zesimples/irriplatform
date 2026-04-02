from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.main import app
from api import layer_routes
from database.session import Base
from models import LayerDefinition, LayerRun


class LayerAdditionalEndpointsTests(TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        self.TestSession = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

        Base.metadata.tables['layer_definitions'].create(self.engine)
        Base.metadata.tables['layer_runs'].create(self.engine)
        Base.metadata.tables['field_layer_current'].create(self.engine)
        Base.metadata.tables['field_layer_timeseries'].create(self.engine)
        Base.metadata.tables['raster_assets'].create(self.engine)

        db = self.TestSession()
        db.add(
            LayerDefinition(
                layer_key='uniformity',
                display_name='Uniformity',
                unit='-',
                trust_classification='DERIVED_MODEL',
                category='analytics',
                source_type='derived_calculation',
                temporal_resolution='on_demand',
                spatial_mode='field',
                supports_raster=False,
                supports_field_values=True,
                provider_or_model='uniformity_v1',
                confidence_enabled=True,
                experimental_flag=False,
                legend_style='traffic_light',
            )
        )
        run = LayerRun(layer_key='uniformity', field_id=11, status='queued', triggered_by='api')
        db.add(run)
        db.commit()
        self.run_id = run.id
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

        self._field_patch = patch.object(layer_routes, '_field_or_404', return_value=type('F', (), {'farm_id': 'farm-test'})())
        self._field_patch.start()

        self.client = TestClient(app)

    def tearDown(self):
        self._field_patch.stop()
        app.dependency_overrides = {}

    def test_latest_and_map_metadata_endpoints_exist(self):
        latest = self.client.get('/v1/fields/11/layers/uniformity/latest')
        self.assertIn(latest.status_code, (200, 404))

        map_meta = self.client.get('/v1/fields/11/layers/uniformity/map-metadata')
        self.assertEqual(map_meta.status_code, 200)
        payload = map_meta.json()
        self.assertIn('raster_available', payload)
        self.assertIn('experimental_flag', payload)

    def test_layer_run_status_endpoint(self):
        resp = self.client.get(f'/v1/layer-runs/{self.run_id}')
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload['id'], self.run_id)
        self.assertEqual(payload['layer_key'], 'uniformity')
