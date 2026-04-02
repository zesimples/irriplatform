from datetime import date
from unittest import TestCase
from unittest.mock import patch

from weather.et0_provider import _compute_fao56_et0_daily, fetch_et0_rain_daily


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class WeatherEt0ProviderTests(TestCase):
    def test_compute_fao56_daily_returns_plausible_et0(self):
        et0 = _compute_fao56_et0_daily(
            day=date(2026, 7, 15),
            lat_deg=38.72,
            elevation_m=120.0,
            tmin_c=17.8,
            tmax_c=31.4,
            tmean_c=24.6,
            rh_mean_pct=57.0,
            wind_10m_ms=3.1,
            rs_mj_m2_day=24.0,
        )
        self.assertGreater(et0, 2.5)
        self.assertLess(et0, 9.0)

    @patch('weather.et0_provider.requests.get')
    def test_fetch_prefers_driver_based_fao56_when_inputs_present(self, mock_get):
        mock_get.return_value = _FakeResponse(
            {
                'elevation': 100,
                'daily': {
                    'time': ['2026-03-01'],
                    'temperature_2m_max': [22.0],
                    'temperature_2m_min': [12.0],
                    'temperature_2m_mean': [17.0],
                    'relative_humidity_2m_mean': [60.0],
                    'wind_speed_10m_mean': [2.5],
                    'shortwave_radiation_sum': [15.0],
                    'precipitation_sum': [1.2],
                    'et0_fao_evapotranspiration': [3.9],
                },
            }
        )

        out = fetch_et0_rain_daily(38.72, -8.82, date(2026, 3, 1), date(2026, 3, 1))
        row = out['2026-03-01']

        self.assertEqual(row['qa_flag'], 'ok')
        self.assertEqual(row['et0_source'], 'fao56_pm')
        self.assertIsNotNone(row['fao56_et0'])
        self.assertEqual(float(row['provider_et0']), 3.9)
        self.assertEqual(float(row['elevation_m']), 100.0)
        self.assertIsNotNone(row['rh_mean'])
        self.assertIsNotNone(row['wind_2m'])
        self.assertIsNotNone(row['rs'])
        self.assertGreater(float(row['et0']), 0.0)

    @patch('weather.et0_provider.requests.get')
    def test_fetch_falls_back_to_provider_et0_when_driver_inputs_missing(self, mock_get):
        mock_get.return_value = _FakeResponse(
            {
                'elevation': 50,
                'daily': {
                    'time': ['2026-03-02'],
                    'temperature_2m_max': [20.0],
                    'temperature_2m_min': [10.0],
                    'temperature_2m_mean': [15.0],
                    'relative_humidity_2m_mean': [None],
                    'wind_speed_10m_mean': [None],
                    'shortwave_radiation_sum': [11.0],
                    'precipitation_sum': [0.0],
                    'et0_fao_evapotranspiration': [2.8],
                },
            }
        )

        out = fetch_et0_rain_daily(38.72, -8.82, date(2026, 3, 2), date(2026, 3, 2))
        row = out['2026-03-02']

        self.assertEqual(row['qa_flag'], 'fallback_provider_et0')
        self.assertEqual(row['et0_source'], 'openmeteo_et0_fallback')
        self.assertIsNone(row['fao56_et0'])
        self.assertEqual(float(row['provider_et0']), 2.8)
        self.assertEqual(float(row['et0']), 2.8)

    @patch('weather.et0_provider.requests.get')
    def test_fetch_marks_missing_when_both_driver_and_provider_et0_missing(self, mock_get):
        mock_get.return_value = _FakeResponse(
            {
                'elevation': 20,
                'daily': {
                    'time': ['2026-03-03'],
                    'temperature_2m_max': [None],
                    'temperature_2m_min': [None],
                    'temperature_2m_mean': [None],
                    'relative_humidity_2m_mean': [None],
                    'wind_speed_10m_mean': [None],
                    'shortwave_radiation_sum': [None],
                    'precipitation_sum': [0.4],
                    'et0_fao_evapotranspiration': [None],
                },
            }
        )

        out = fetch_et0_rain_daily(38.72, -8.82, date(2026, 3, 3), date(2026, 3, 3))
        row = out['2026-03-03']

        self.assertEqual(row['qa_flag'], 'missing_weather_data')
        self.assertEqual(row['et0_source'], 'missing')
        self.assertIsNone(row['fao56_et0'])
        self.assertIsNone(row['provider_et0'])
        self.assertEqual(float(row['et0']), 0.0)
