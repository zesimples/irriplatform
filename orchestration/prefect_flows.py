from datetime import date

from prefect import flow, get_run_logger, task
from sqlalchemy import select

from database.session import SessionLocal
from models import Field
from workers.daily_compute import run_daily
from workers.ingest_satellite_observations import run_ingest


@task(retries=2, retry_delay_seconds=20)
def task_ingest_field(field_id: int, days_back: int = 45) -> None:
    logger = get_run_logger()
    logger.info(f'Ingesting satellite observations for field={field_id}, days_back={days_back}')
    run_ingest(field_id=field_id, days_back=days_back)


@task(retries=1, retry_delay_seconds=10)
def task_recompute_field(field_id: int, days_back: int = 45, days_forward: int = 7) -> None:
    logger = get_run_logger()
    logger.info(f'Recomputing ET/water balance for field={field_id}')
    run_daily(field_id=field_id, days_back=days_back, days_forward=days_forward)


@task
def task_list_field_ids() -> list[int]:
    db = SessionLocal()
    try:
        ids = [r[0] for r in db.execute(select(Field.id)).all()]
        return ids
    finally:
        db.close()


@flow(name='field-pipeline-flow')
def field_pipeline_flow(field_id: int, days_back: int = 45, days_forward: int = 7):
    logger = get_run_logger()
    logger.info(f'Start field pipeline for field={field_id}')
    task_ingest_field.submit(field_id=field_id, days_back=days_back).result()
    task_recompute_field.submit(field_id=field_id, days_back=days_back, days_forward=days_forward).result()
    logger.info(f'Completed field pipeline for field={field_id}')


@flow(name='daily-all-fields-flow')
def daily_all_fields_flow(days_back: int = 45, days_forward: int = 7):
    logger = get_run_logger()
    ids = task_list_field_ids.submit().result()
    logger.info(f'Running pipeline for {len(ids)} fields on {date.today().isoformat()}')

    futures = []
    for field_id in ids:
        f = task_ingest_field.submit(field_id=field_id, days_back=days_back)
        futures.append((field_id, f))

    for field_id, f in futures:
        f.result()
        task_recompute_field.submit(field_id=field_id, days_back=days_back, days_forward=days_forward)
