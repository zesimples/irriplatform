import logging
import time
import uuid

from fastapi import FastAPI, Request

from api.routes import router
from core.config import settings
from core.observability import APP_METRICS, configure_logging

configure_logging(settings.log_level)
logger = logging.getLogger('irri_platform.api')

app = FastAPI(title=settings.app_name)


@app.middleware('http')
async def observability_middleware(request: Request, call_next):
    request_id = request.headers.get('X-Request-Id') or str(uuid.uuid4())
    start = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - start) * 1000.0
        if settings.observability_enabled:
            APP_METRICS.record_http(
                method=request.method,
                path=request.url.path,
                status_code=500,
                duration_ms=duration_ms,
            )
        logger.exception(
            'request_failed request_id=%s method=%s path=%s duration_ms=%.2f',
            request_id,
            request.method,
            request.url.path,
            duration_ms,
        )
        raise

    duration_ms = (time.perf_counter() - start) * 1000.0
    if settings.observability_enabled:
        APP_METRICS.record_http(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )

    response.headers['X-Request-Id'] = request_id
    response.headers['X-Process-Time-Ms'] = f'{duration_ms:.2f}'

    logger.info(
        'request_completed request_id=%s method=%s path=%s status=%s duration_ms=%.2f',
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


app.include_router(router, prefix=settings.api_prefix)
