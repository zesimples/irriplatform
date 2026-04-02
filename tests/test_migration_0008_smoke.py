from pathlib import Path
from unittest import TestCase


class Migration0008SmokeTests(TestCase):
    def test_revision_declared(self):
        p = Path(__file__).resolve().parents[1] / 'database' / 'migrations' / 'versions' / '0008_layer_registry_and_trust.py'
        content = p.read_text(encoding='utf-8')

        self.assertIn("revision = '0008_layer_registry_and_trust'", content)
        self.assertIn("down_revision = '0007_hybrid_eta_metadata_fields'", content)

    def test_creates_required_tables(self):
        p = Path(__file__).resolve().parents[1] / 'database' / 'migrations' / 'versions' / '0008_layer_registry_and_trust.py'
        content = p.read_text(encoding='utf-8')

        required_tables = [
            'layer_definitions',
            'layer_runs',
            'field_layer_timeseries',
            'field_layer_current',
            'raster_assets',
            'layer_quality_flags',
            'layer_provenance',
        ]
        for table in required_tables:
            self.assertIn(f"op.create_table(\n        '{table}'", content)
