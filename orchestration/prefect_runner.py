from __future__ import annotations

from typing import Any

from prefect import get_client
from prefect.deployments import run_deployment


DEPLOYMENT_NAME = 'field-pipeline/field-pipeline'


async def trigger_field_pipeline_deployment(field_id: int, days_back: int = 45, days_forward: int = 7) -> str:
    flow_run = await run_deployment(
        name=DEPLOYMENT_NAME,
        parameters={'field_id': field_id, 'days_back': days_back, 'days_forward': days_forward},
        timeout=0,
    )
    return str(flow_run.id)


async def get_flow_run_status(flow_run_id: str) -> dict[str, Any]:
    async with get_client() as client:
        fr = await client.read_flow_run(flow_run_id)
        return {
            'flow_run_id': str(fr.id),
            'name': fr.name,
            'state_type': str(fr.state_type.value) if fr.state_type else None,
            'state_name': fr.state_name,
            'created': fr.created.isoformat() if fr.created else None,
            'start_time': fr.start_time.isoformat() if fr.start_time else None,
            'end_time': fr.end_time.isoformat() if fr.end_time else None,
            'deployment_id': str(fr.deployment_id) if fr.deployment_id else None,
        }


async def get_flow_run_logs(flow_run_id: str, limit: int = 200) -> dict[str, Any]:
    async with get_client() as client:
        logs = await client.read_logs(
            log_filter={
                'flow_run_id': {'any_': [flow_run_id]},
            },
            sort='TIMESTAMP_ASC',
            limit=limit,
        )
        items = []
        for lg in logs or []:
            items.append(
                {
                    'timestamp': lg.timestamp.isoformat() if getattr(lg, 'timestamp', None) else None,
                    'level': str(getattr(lg, 'level', 'INFO')),
                    'message': getattr(lg, 'message', ''),
                    'task_run_id': str(getattr(lg, 'task_run_id', '') or ''),
                }
            )

        return {
            'flow_run_id': flow_run_id,
            'count': len(items),
            'logs': items,
        }
