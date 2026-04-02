from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict
from datetime import date

from sqlalchemy import and_, select

from database.session import SessionLocal
from models import Field, SatelliteObservation
from remote_sensing.sentinelhub import SentinelHubAdapter


_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix='map-layer-prep')
_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}


@dataclass
class PrepJob:
    job_id: str
    field_id: int
    requested_day: str
    status: str
    progress: float
    message: str
    started_at: float
    updated_at: float
    finished_at: float | None = None
    result: dict | None = None


def _job_key(field_id: int, requested_day: str) -> str:
    return f'{field_id}:{requested_day}'


def _set_job(job: PrepJob):
    with _LOCK:
        _JOBS[job.job_id] = asdict(job)


def get_job(job_id: str) -> dict | None:
    with _LOCK:
        return _JOBS.get(job_id)


def _candidate_days(field_id: int, requested_day: str, lookback: int = 20) -> list[date]:
    db = SessionLocal()
    try:
        rows = db.scalars(
            select(SatelliteObservation.day)
            .where(
                and_(
                    SatelliteObservation.field_id == field_id,
                    SatelliteObservation.sensor == 's2',
                )
            )
            .order_by(SatelliteObservation.day.desc())
            .limit(max(5, lookback))
        ).all()
        if not rows:
            return [date.fromisoformat(requested_day)]

        unique_days = []
        seen = set()
        for d in rows:
            if d not in seen:
                unique_days.append(d)
                seen.add(d)

        target = date.fromisoformat(requested_day)
        unique_days.sort(key=lambda d: abs((d - target).days))
        if target not in unique_days:
            unique_days.insert(0, target)
        return unique_days[:lookback]
    finally:
        db.close()


def _run_prepare(job_id: str, field_id: int, requested_day: str, layers: list[str]):
    db = SessionLocal()
    adapter = SentinelHubAdapter()
    started = time.time()

    base = PrepJob(
        job_id=job_id,
        field_id=field_id,
        requested_day=requested_day,
        status='running',
        progress=0.0,
        message='Preparing map layers...',
        started_at=started,
        updated_at=started,
    )
    _set_job(base)

    try:
        field = db.scalar(select(Field).where(Field.id == field_id))
        if not field:
            raise RuntimeError('Field not found')

        gj = db.scalar(select(Field.geom.ST_AsGeoJSON()).where(Field.id == field_id))
        if not gj:
            raise RuntimeError('Field geometry missing')

        import json

        geom = json.loads(gj)
        candidates = _candidate_days(field_id, requested_day, lookback=16)
        total = max(1, len(layers) * len(candidates))
        checked = 0
        matches: dict[str, str | None] = {layer: None for layer in layers}

        for layer in layers:
            for d in candidates:
                checked += 1
                png = adapter.render_layer_png(geom, d, layer=layer)
                if png:
                    matches[layer] = d.isoformat()
                    break
                progress = min(0.98, checked / total)
                _set_job(
                    PrepJob(
                        job_id=job_id,
                        field_id=field_id,
                        requested_day=requested_day,
                        status='running',
                        progress=progress,
                        message=f'Checking availability for {layer.upper()}...',
                        started_at=started,
                        updated_at=time.time(),
                    )
                )

        finished = time.time()
        _set_job(
            PrepJob(
                job_id=job_id,
                field_id=field_id,
                requested_day=requested_day,
                status='completed',
                progress=1.0,
                message='Layer prep completed',
                started_at=started,
                updated_at=finished,
                finished_at=finished,
                result={'resolved_days': matches, 'requested_day': requested_day},
            )
        )
    except Exception as exc:
        now = time.time()
        _set_job(
            PrepJob(
                job_id=job_id,
                field_id=field_id,
                requested_day=requested_day,
                status='failed',
                progress=1.0,
                message=f'Layer prep failed: {exc}',
                started_at=started,
                updated_at=now,
                finished_at=now,
                result=None,
            )
        )
    finally:
        db.close()


def start_prepare_layers_job(field_id: int, requested_day: str, layers: list[str]) -> str:
    job_id = _job_key(field_id, requested_day)
    with _LOCK:
        existing = _JOBS.get(job_id)
        if existing and existing.get('status') == 'running':
            return job_id

    _EXECUTOR.submit(_run_prepare, job_id, field_id, requested_day, layers)
    return job_id
