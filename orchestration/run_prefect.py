import argparse

from orchestration.prefect_flows import daily_all_fields_flow, field_pipeline_flow


def main():
    parser = argparse.ArgumentParser(description='Run Prefect orchestration flows for irri_platform')
    parser.add_argument('--mode', choices=['field', 'daily'], default='daily')
    parser.add_argument('--field-id', type=int, default=None)
    parser.add_argument('--days-back', type=int, default=45)
    parser.add_argument('--days-forward', type=int, default=7)
    args = parser.parse_args()

    if args.mode == 'field':
        if args.field_id is None:
            raise SystemExit('--field-id is required when --mode field')
        field_pipeline_flow(field_id=args.field_id, days_back=args.days_back, days_forward=args.days_forward)
    else:
        daily_all_fields_flow(days_back=args.days_back, days_forward=args.days_forward)


if __name__ == '__main__':
    main()
