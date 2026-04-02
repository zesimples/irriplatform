from datetime import date, datetime, timedelta
from typing import Any

from sentinelhub import BBox, CRS, DataCollection, Geometry, MimeType, SentinelHubCatalog, SentinelHubRequest, SHConfig, bbox_to_dimensions

from core.config import settings


class SentinelHubAdapter:
    def __init__(self):
        cfg = SHConfig()
        if settings.sentinelhub_client_id:
            cfg.sh_client_id = settings.sentinelhub_client_id
        if settings.sentinelhub_client_secret:
            cfg.sh_client_secret = settings.sentinelhub_client_secret
        if settings.sentinelhub_base_url:
            cfg.sh_base_url = settings.sentinelhub_base_url
        if settings.sentinelhub_token_url:
            cfg.sh_token_url = settings.sentinelhub_token_url
        self.config = cfg
        self.catalog = SentinelHubCatalog(config=cfg)

    def _dmp_config(self) -> SHConfig:
        cfg = SHConfig()
        cfg.sh_client_id = settings.dry_matter_client_id or settings.sentinelhub_client_id
        cfg.sh_client_secret = settings.dry_matter_client_secret or settings.sentinelhub_client_secret
        cfg.sh_base_url = settings.dry_matter_base_url or settings.sentinelhub_base_url
        cfg.sh_token_url = settings.dry_matter_token_url or settings.sentinelhub_token_url
        return cfg

    def _bbox_from_polygon(self, polygon_wgs84: dict) -> BBox:
        coords = []
        if polygon_wgs84.get('type') == 'Polygon':
            coords = polygon_wgs84.get('coordinates', [[]])[0]
        elif polygon_wgs84.get('type') == 'MultiPolygon':
            coords = (polygon_wgs84.get('coordinates') or [[[]]])[0][0]
        lons = [c[0] for c in coords if len(c) >= 2]
        lats = [c[1] for c in coords if len(c) >= 2]
        return BBox((min(lons), min(lats), max(lons), max(lats)), crs=CRS.WGS84)

    def search_s2(self, polygon_wgs84: dict, start_day: date, end_day: date, max_cloud: float = 60.0, limit: int = 50):
        bbox = self._bbox_from_polygon(polygon_wgs84)
        it = self.catalog.search(
            DataCollection.SENTINEL2_L2A,
            bbox=bbox,
            time=(start_day.isoformat(), end_day.isoformat()),
            filter=f"eo:cloud_cover < {max_cloud}",
            limit=limit,
        )
        return list(it)

    def search_landsat(self, polygon_wgs84: dict, start_day: date, end_day: date, max_cloud: float = 70.0, limit: int = 50):
        bbox = self._bbox_from_polygon(polygon_wgs84)
        it = self.catalog.search(
            DataCollection.LANDSAT_OT_L2,
            bbox=bbox,
            time=(start_day.isoformat(), end_day.isoformat()),
            filter=f"eo:cloud_cover < {max_cloud}",
            limit=limit,
        )
        return list(it)

    def stats_s2_for_date(self, polygon_wgs84: dict, day: date, resolution_m: int = 20) -> dict[str, Any]:
        bbox = self._bbox_from_polygon(polygon_wgs84)
        size = bbox_to_dimensions(bbox, resolution=resolution_m)
        evalscript = """
        //VERSION=3
        function setup(){
          return {input:["B04","B08","B05","B11","SCL"], output:[{id:"default",bands:5,sampleType:"FLOAT32"}]};
        }
        function evaluatePixel(s){
          let ndvi=(s.B08-s.B04)/(s.B08+s.B04+1e-6);
          let ndre=(s.B08-s.B05)/(s.B08+s.B05+1e-6);
          let ndmi=(s.B08-s.B11)/(s.B08+s.B11+1e-6);
          let valid=(s.SCL==4||s.SCL==5||s.SCL==6||s.SCL==7)?1:0;
          return [ndvi, ndre, ndmi, valid, s.SCL];
        }
        """
        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.SENTINEL2_L2A,
                    time_interval=(day.isoformat(), day.isoformat()),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.TIFF)],
            bbox=bbox,
            size=size,
            config=self.config,
        )
        data = req.get_data()
        if not data:
            return {}
        arr = data[0]  # H,W,5
        ndvi = arr[:, :, 0]
        ndre = arr[:, :, 1]
        ndmi = arr[:, :, 2]
        valid = arr[:, :, 3]
        import numpy as np

        m = valid > 0.5
        if m.sum() == 0:
            return {'valid_frac': 0.0}
        ndmi_p50 = float(np.nanpercentile(ndmi[m], 50))
        sm_proxy_p50 = max(0.0, min(1.0, (ndmi_p50 + 1.0) / 2.0))
        return {
            'ndvi_p50': float(np.nanpercentile(ndvi[m], 50)),
            'ndre_p50': float(np.nanpercentile(ndre[m], 50)),
            'ndmi_p50': ndmi_p50,
            'sm_proxy_p50': sm_proxy_p50,
            'valid_frac': float(m.mean()),
            'cloud_frac': float(1.0 - m.mean()),
        }

    def stats_landsat_for_date(
        self,
        polygon_wgs84: dict,
        day: date,
        resolution_m: int = 30,
        crop_type: str | None = None,
        use_contextual_anchor: bool = True,
    ) -> dict[str, Any]:
        bbox = self._bbox_from_polygon(polygon_wgs84)
        size = bbox_to_dimensions(bbox, resolution=resolution_m)
        evalscript = """
        //VERSION=3
        function setup(){
          return {input:["B04","B05","B10"], output:[{id:"default",bands:2,sampleType:"FLOAT32"}]};
        }
        function evaluatePixel(s){
          let ndvi=(s.B05-s.B04)/(s.B05+s.B04+1e-6);
          return [s.B10, ndvi];
        }
        """
        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.LANDSAT_OT_L2,
                    time_interval=(day.isoformat(), day.isoformat()),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.TIFF)],
            bbox=bbox,
            size=size,
            config=self.config,
        )
        data = req.get_data()
        if not data:
            return {}

        arr = data[0]
        lst = arr[:, :, 0]
        ndvi = arr[:, :, 1]

        from remote_sensing.etf_anchors import landsat_anchor_etf
        from remote_sensing.thermal import derive_contextual_anchor, extract_field_temperature_stats

        base_stats = extract_field_temperature_stats(lst, ndvi)
        if base_stats.valid_pixels <= 0:
            return {'valid_frac': 0.0, 'qa_flag': 'no_valid_pixels'}

        if use_contextual_anchor:
            contextual = derive_contextual_anchor(
                lst=lst,
                ndvi=ndvi,
                crop_type=crop_type,
                base_stats=base_stats,
            )
            lst_p10 = contextual.lst_p10
            lst_p50 = contextual.lst_p50
            lst_p90 = contextual.lst_p90
            contextual_diag = list(contextual.qa_diag)
            contextual_diag.append(f'anchor_method:{contextual.anchor_method}')
            contextual_diag.append(f'anchor_stability:{contextual.stability_score:.2f}')
            contextual_method = contextual.anchor_method
            contextual_source_mode = contextual.source_mode
            contextual_stability = contextual.stability_score
            contextual_cold_frac = contextual.cold_pixel_frac
            contextual_hot_frac = contextual.hot_pixel_frac
        else:
            lst_p10 = base_stats.lst_p10_raw
            lst_p50 = base_stats.lst_p50_raw
            lst_p90 = base_stats.lst_p90_raw
            contextual_diag = ['anchor_method:raw_legacy', 'anchor_stability:0.50']
            contextual_method = 'raw_legacy'
            contextual_source_mode = 'thermal_anchor_legacy'
            contextual_stability = 0.50
            contextual_cold_frac = 0.0
            contextual_hot_frac = 0.0

        anchor = landsat_anchor_etf(
            lst_p10=lst_p10,
            lst_p50=lst_p50,
            lst_p90=lst_p90,
            valid_frac=base_stats.valid_frac,
            cloud_frac=base_stats.cloud_frac,
        )

        qa_diag = list(anchor.qa_diag)
        qa_diag.extend(contextual_diag)

        if use_contextual_anchor and contextual_method == 'contextual':
            if anchor.source_mode == 'thermal_anchor_low_spread':
                thermal_source_mode = 'thermal_anchor_contextual_low_spread'
            elif anchor.source_mode.startswith('thermal_anchor'):
                thermal_source_mode = contextual_source_mode
            else:
                thermal_source_mode = anchor.source_mode
        elif not use_contextual_anchor and anchor.source_mode.startswith('thermal_anchor'):
            thermal_source_mode = 'thermal_anchor_legacy'
        else:
            thermal_source_mode = anchor.source_mode

        if anchor.etf is None:
            qa_flag = 'anchor_unusable'
        elif 'degraded' in thermal_source_mode or 'low_spread' in thermal_source_mode:
            qa_flag = 'degraded_anchor'
        elif any(
            f in qa_diag
            for f in [
                'high_cloud_fraction',
                'extreme_cloud_fraction',
                'low_valid_fraction',
                'moderate_valid_fraction',
                'contextual_unbalanced_classes',
                'contextual_spread_deviation',
            ]
        ):
            qa_flag = 'degraded_anchor'
        else:
            qa_flag = 'ok'

        return {
            'ndvi_p50': base_stats.ndvi_p50,
            'lst_p10': lst_p10,
            'lst_p50': lst_p50,
            'lst_p90': lst_p90,
            'valid_frac': base_stats.valid_frac,
            'cloud_frac': base_stats.cloud_frac,
            'thermal_anchor_etf': anchor.etf,
            'thermal_anchor_spread_c': anchor.anchor_spread_c,
            'thermal_source_mode': thermal_source_mode,
            'thermal_qa_diag': '|'.join(sorted(set(qa_diag))) if qa_diag else None,
            'qa_flag': qa_flag,
            'contextual_anchor_method': contextual_method,
            'contextual_stability_score': contextual_stability,
            'contextual_cold_pixel_frac': contextual_cold_frac,
            'contextual_hot_pixel_frac': contextual_hot_frac,
            'lst_p10_raw': base_stats.lst_p10_raw,
            'lst_p50_raw': base_stats.lst_p50_raw,
            'lst_p90_raw': base_stats.lst_p90_raw,
        }


    def _auto_contrast_range_s2(
        self,
        polygon_wgs84: dict,
        day: date,
        value_expr: str,
        resolution_m: int = 30,
        p_low: float = 5.0,
        p_high: float = 95.0,
    ) -> tuple[float, float] | None:
        bbox = self._bbox_from_polygon(polygon_wgs84)
        size = bbox_to_dimensions(bbox, resolution=max(10, int(resolution_m)))
        geom = Geometry(polygon_wgs84, crs=CRS.WGS84)
        evalscript = f"""
        //VERSION=3
        function setup() {{
          return {{input:["B02","B04","B05","B08","B11","SCL","dataMask"], output:[{{id:"default",bands:2,sampleType:"FLOAT32"}}]}};
        }}
        function evaluatePixel(s) {{
          let ok=(s.SCL==4||s.SCL==5||s.SCL==6||s.SCL==7);
          if(s.dataMask==0 || !ok) return [NaN, 0];
          let v={value_expr};
          return [v, 1];
        }}
        """
        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.SENTINEL2_L2A,
                    time_interval=(day.isoformat(), day.isoformat()),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.TIFF)],
            bbox=bbox,
            geometry=geom,
            size=size,
            config=self.config,
        )
        data = req.get_data()
        if not data:
            return None

        import numpy as np

        arr = data[0]
        vals = arr[:, :, 0]
        valid = arr[:, :, 1] > 0.5
        m = valid & np.isfinite(vals)
        if m.sum() < 20:
            return None

        lo = float(np.nanpercentile(vals[m], p_low))
        hi = float(np.nanpercentile(vals[m], p_high))
        if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo + 1e-6:
            return None
        return lo, hi

    def render_layer_png(
        self,
        polygon_wgs84: dict,
        day: date,
        layer: str = 'ndvi',
        resolution_m: int = 20,
        auto_contrast: bool = False,
    ) -> bytes | None:
        if layer == 'dmp':
            return self.render_dmp_layer_png(polygon_wgs84, day, resolution_m=max(60, resolution_m))
        return self.render_s2_layer_png(
            polygon_wgs84,
            day,
            layer=layer,
            resolution_m=resolution_m,
            auto_contrast=auto_contrast,
        )

    def render_s2_layer_png(
        self,
        polygon_wgs84: dict,
        day: date,
        layer: str = 'ndvi',
        resolution_m: int = 20,
        auto_contrast: bool = False,
    ) -> bytes | None:
        bbox = self._bbox_from_polygon(polygon_wgs84)
        size = bbox_to_dimensions(bbox, resolution=resolution_m)
        geom = Geometry(polygon_wgs84, crs=CRS.WGS84)

        style_by_layer = {
            'ndvi': {
                'value_expr': '(s.B08-s.B04)/(s.B08+s.B04+1e-6)',
                'vmin': 0.12,
                'vmax': 0.88,
                'gamma': 0.85,
                'classes': 10,
                # IRRIWatch-like: stressed red -> healthy green with top-end cool tones for extra separation.
                'stops': [
                    [0.00, 127 / 255, 29 / 255, 29 / 255],
                    [0.14, 215 / 255, 48 / 255, 39 / 255],
                    [0.28, 252 / 255, 141 / 255, 89 / 255],
                    [0.42, 254 / 255, 224 / 255, 139 / 255],
                    [0.58, 217 / 255, 239 / 255, 139 / 255],
                    [0.72, 102 / 255, 189 / 255, 99 / 255],
                    [0.86, 26 / 255, 152 / 255, 80 / 255],
                    [1.00, 44 / 255, 127 / 255, 184 / 255],
                ],
            },
            'ndmi': {
                'value_expr': '(s.B08-s.B11)/(s.B08+s.B11+1e-6)',
                'vmin': -0.38,
                'vmax': 0.42,
                'gamma': 0.95,
                'classes': 9,
                'stops': [
                    [0.00, 165 / 255, 0 / 255, 38 / 255],
                    [0.18, 239 / 255, 98 / 255, 63 / 255],
                    [0.34, 254 / 255, 224 / 255, 139 / 255],
                    [0.52, 171 / 255, 221 / 255, 164 / 255],
                    [0.70, 102 / 255, 194 / 255, 165 / 255],
                    [0.86, 50 / 255, 136 / 255, 189 / 255],
                    [1.00, 43 / 255, 84 / 255, 165 / 255],
                ],
            },
            'sm': {
                'value_expr': '((s.B08-s.B11)/(s.B08+s.B11+1e-6)+1.0)/2.0',
                'vmin': 0.10,
                'vmax': 0.90,
                'gamma': 0.90,
                'classes': 9,
                'stops': [
                    [0.00, 92 / 255, 52 / 255, 31 / 255],
                    [0.18, 140 / 255, 81 / 255, 10 / 255],
                    [0.36, 223 / 255, 194 / 255, 125 / 255],
                    [0.52, 246 / 255, 232 / 255, 195 / 255],
                    [0.70, 166 / 255, 217 / 255, 106 / 255],
                    [0.86, 26 / 255, 150 / 255, 65 / 255],
                    [1.00, 0 / 255, 109 / 255, 44 / 255],
                ],
            },
            'ndre': {
                'value_expr': '(s.B08-s.B05)/(s.B08+s.B05+1e-6)',
                'vmin': 0.05,
                'vmax': 0.58,
                'gamma': 0.90,
                'classes': 10,
                'stops': [
                    [0.00, 103 / 255, 0 / 255, 31 / 255],
                    [0.14, 178 / 255, 24 / 255, 43 / 255],
                    [0.30, 239 / 255, 138 / 255, 98 / 255],
                    [0.46, 253 / 255, 219 / 255, 127 / 255],
                    [0.62, 230 / 255, 245 / 255, 152 / 255],
                    [0.78, 120 / 255, 198 / 255, 121 / 255],
                    [1.00, 35 / 255, 132 / 255, 67 / 255],
                ],
            },
            'evi': {
                'value_expr': '2.5*((s.B08-s.B04)/(s.B08+6.0*s.B04-7.5*s.B02+1.0+1e-6))',
                'vmin': 0.03,
                'vmax': 0.78,
                'gamma': 0.88,
                'classes': 10,
                'stops': [
                    [0.00, 49 / 255, 54 / 255, 149 / 255],
                    [0.14, 69 / 255, 117 / 255, 180 / 255],
                    [0.30, 116 / 255, 173 / 255, 209 / 255],
                    [0.46, 171 / 255, 217 / 255, 233 / 255],
                    [0.62, 224 / 255, 243 / 255, 248 / 255],
                    [0.78, 199 / 255, 233 / 255, 180 / 255],
                    [1.00, 65 / 255, 171 / 255, 93 / 255],
                ],
            },
            'dmp_proxy': {
                'value_expr': 'Math.max(0.0, 0.55*((s.B08-s.B04)/(s.B08+s.B04+1e-6)) + 0.30*(2.5*((s.B08-s.B04)/(s.B08+6.0*s.B04-7.5*s.B02+1.0+1e-6))) + 0.15*((s.B08-s.B05)/(s.B08+s.B05+1e-6)))',
                'vmin': 0.08,
                'vmax': 0.88,
                'gamma': 0.90,
                'classes': 10,
                'stops': [
                    [0.00, 68 / 255, 1 / 255, 84 / 255],
                    [0.16, 72 / 255, 36 / 255, 117 / 255],
                    [0.33, 59 / 255, 82 / 255, 139 / 255],
                    [0.50, 44 / 255, 127 / 255, 142 / 255],
                    [0.66, 33 / 255, 145 / 255, 140 / 255],
                    [0.82, 94 / 255, 201 / 255, 98 / 255],
                    [1.00, 253 / 255, 231 / 255, 37 / 255],
                ],
            },
        }
        style = style_by_layer.get(layer, style_by_layer['ndvi'])
        value_expr = style['value_expr']

        vmin = float(style['vmin'])
        vmax = float(style['vmax'])
        if auto_contrast:
            auto_rng = self._auto_contrast_range_s2(
                polygon_wgs84=polygon_wgs84,
                day=day,
                value_expr=value_expr,
                resolution_m=max(20, resolution_m),
                p_low=5.0,
                p_high=95.0,
            )
            if auto_rng is not None:
                lo, hi = auto_rng
                pad = max(1e-4, (hi - lo) * 0.08)
                vmin = lo - pad
                vmax = hi + pad

        stops_js = ','.join(f"[{s[0]:.4f},{s[1]:.6f},{s[2]:.6f},{s[3]:.6f}]" for s in style['stops'])

        evalscript = f"""
        //VERSION=3
        function setup() {{
          return {{input:["B02","B04","B05","B08","B11","SCL","dataMask"], output:{{bands:4}} }};
        }}

        const STOPS = [{stops_js}];
        const VMIN = {vmin};
        const VMAX = {vmax};
        const GAMMA = {style['gamma']};
        const CLASSES = {style['classes']};

        function clamp01(x) {{
          return Math.max(0.0, Math.min(1.0, x));
        }}

        function quantize(t) {{
          let idx = Math.floor(clamp01(t) * CLASSES);
          if (idx >= CLASSES) idx = CLASSES - 1;
          return CLASSES <= 1 ? clamp01(t) : idx / (CLASSES - 1);
        }}

        function rampColor(t) {{
          if (t <= STOPS[0][0]) return [STOPS[0][1], STOPS[0][2], STOPS[0][3]];
          for (let i = 1; i < STOPS.length; i++) {{
            const a = STOPS[i - 1];
            const b = STOPS[i];
            if (t <= b[0]) {{
              const f = (t - a[0]) / (b[0] - a[0] + 1e-9);
              return [
                a[1] + (b[1] - a[1]) * f,
                a[2] + (b[2] - a[2]) * f,
                a[3] + (b[3] - a[3]) * f,
              ];
            }}
          }}
          const z = STOPS[STOPS.length - 1];
          return [z[1], z[2], z[3]];
        }}

        function evaluatePixel(s) {{
          let ok=(s.SCL==4||s.SCL==5||s.SCL==6||s.SCL==7);
          if(s.dataMask==0 || !ok) return [0,0,0,0];
          let v={value_expr};
          let t = clamp01((v - VMIN) / (VMAX - VMIN + 1e-9));
          t = Math.pow(t, GAMMA);
          t = quantize(t);
          const rgb = rampColor(t);
          return [rgb[0], rgb[1], rgb[2], 1];
        }}
        """

        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.SENTINEL2_L2A,
                    time_interval=(day.isoformat(), day.isoformat()),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.PNG)],
            bbox=bbox,
            geometry=geom,
            size=size,
            config=self.config,
        )
        data = req.get_data(decode_data=False)
        if not data:
            return None

        first = data[0]
        # sentinelhub-py may return either raw bytes (older behavior) or
        # DownloadResponse objects (newer behavior when decode_data=False).
        if isinstance(first, (bytes, bytearray)):
            return bytes(first)

        content = getattr(first, 'content', None)
        if isinstance(content, (bytes, bytearray)):
            return bytes(content)

        return None

    def render_dmp_layer_png(self, polygon_wgs84: dict, day: date, resolution_m: int = 300) -> bytes | None:
        bbox = self._bbox_from_polygon(polygon_wgs84)
        size = bbox_to_dimensions(bbox, resolution=resolution_m)
        geom = Geometry(polygon_wgs84, crs=CRS.WGS84)

        evalscript = """
        //VERSION=3
        function setup() {
          return {input:["DMP","dataMask"], output:{bands:4}};
        }

        const STOPS = [
          [0.00, 68/255, 1/255, 84/255],
          [0.16, 72/255, 36/255, 117/255],
          [0.33, 59/255, 82/255, 139/255],
          [0.50, 44/255, 127/255, 142/255],
          [0.66, 33/255, 145/255, 140/255],
          [0.82, 94/255, 201/255, 98/255],
          [1.00, 253/255, 231/255, 37/255],
        ];

        function clamp01(x) { return Math.max(0.0, Math.min(1.0, x)); }

        function quantize(t) {
          const classes = 9;
          let idx = Math.floor(clamp01(t) * classes);
          if (idx >= classes) idx = classes - 1;
          return idx / (classes - 1);
        }

        function rampColor(t) {
          if (t <= STOPS[0][0]) return [STOPS[0][1], STOPS[0][2], STOPS[0][3]];
          for (let i = 1; i < STOPS.length; i++) {
            const a = STOPS[i - 1];
            const b = STOPS[i];
            if (t <= b[0]) {
              const f = (t - a[0]) / (b[0] - a[0] + 1e-9);
              return [
                a[1] + (b[1] - a[1]) * f,
                a[2] + (b[2] - a[2]) * f,
                a[3] + (b[3] - a[3]) * f,
              ];
            }
          }
          const z = STOPS[STOPS.length - 1];
          return [z[1], z[2], z[3]];
        }

        function evaluatePixel(s) {
          if (s.dataMask == 0) return [0,0,0,0];
          let v = s.DMP;
          // Robust stretch tuned for most BYOC DMP scenes.
          let t = clamp01((v - 250.0) / (2550.0 - 250.0 + 1e-9));
          t = Math.pow(t, 0.90);
          t = quantize(t);
          let c = rampColor(t);
          return [c[0], c[1], c[2], 1];
        }
        """

        cfg = self._dmp_config()
        req = SentinelHubRequest(
            evalscript=evalscript,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.define_byoc(settings.dry_matter_collection),
                    time_interval=((day - timedelta(days=12)).isoformat(), (day + timedelta(days=1)).isoformat()),
                    mosaicking_order='mostRecent',
                )
            ],
            responses=[SentinelHubRequest.output_response('default', MimeType.PNG)],
            bbox=bbox,
            geometry=geom,
            size=size,
            config=cfg,
        )
        data = req.get_data(decode_data=False)
        if not data:
            return None

        first = data[0]
        if isinstance(first, (bytes, bytearray)):
            return bytes(first)
        content = getattr(first, 'content', None)
        if isinstance(content, (bytes, bytearray)):
            return bytes(content)
        return None


def feature_datetime_day(feature: dict[str, Any]) -> date | None:
    props = feature.get('properties') or {}
    dt = props.get('datetime')
    if not dt:
        return None
    return datetime.fromisoformat(dt.replace('Z', '+00:00')).date()
