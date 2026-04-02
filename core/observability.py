from __future__ import annotations

import logging
import threading
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class RequestStat:
    count: int = 0
    error_count: int = 0
    total_duration_ms: float = 0.0

    def avg_duration_ms(self) -> float:
        if self.count <= 0:
            return 0.0
        return self.total_duration_ms / self.count


class InMemoryMetrics:
    def __init__(self):
        self._lock = threading.Lock()
        self._by_key: dict[tuple[str, str, int], RequestStat] = defaultdict(RequestStat)

    def record_http(self, *, method: str, path: str, status_code: int, duration_ms: float):
        key = (method.upper(), path, int(status_code))
        with self._lock:
            stat = self._by_key[key]
            stat.count += 1
            stat.total_duration_ms += float(duration_ms)
            if status_code >= 400:
                stat.error_count += 1

    def snapshot(self) -> dict:
        with self._lock:
            total_requests = sum(v.count for v in self._by_key.values())
            total_errors = sum(v.error_count for v in self._by_key.values())
            rows = []
            for (method, path, status_code), stat in sorted(self._by_key.items()):
                rows.append(
                    {
                        'method': method,
                        'path': path,
                        'status_code': status_code,
                        'count': stat.count,
                        'error_count': stat.error_count,
                        'avg_duration_ms': round(stat.avg_duration_ms(), 3),
                    }
                )
            return {
                'requests_total': total_requests,
                'errors_total': total_errors,
                'series': rows,
            }

    def render_prometheus(self) -> str:
        lines = [
            '# HELP irri_http_requests_total Total HTTP requests',
            '# TYPE irri_http_requests_total counter',
            '# HELP irri_http_errors_total Total HTTP requests with status >= 400',
            '# TYPE irri_http_errors_total counter',
            '# HELP irri_http_avg_duration_ms Average HTTP duration in milliseconds',
            '# TYPE irri_http_avg_duration_ms gauge',
        ]

        with self._lock:
            for (method, path, status_code), stat in sorted(self._by_key.items()):
                labels = f'method="{method}",path="{path}",status="{status_code}"'
                lines.append(f'irri_http_requests_total{{{labels}}} {stat.count}')
                lines.append(f'irri_http_errors_total{{{labels}}} {stat.error_count}')
                lines.append(f'irri_http_avg_duration_ms{{{labels}}} {round(stat.avg_duration_ms(), 3)}')

        return '\n'.join(lines) + '\n'


APP_METRICS = InMemoryMetrics()


def configure_logging(level_name: str = 'INFO') -> None:
    level = getattr(logging, str(level_name).upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format='%(asctime)s %(levelname)s %(name)s %(message)s',
    )
