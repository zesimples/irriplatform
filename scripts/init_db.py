from database.session import Base, engine
from models import ETResult, Field, IrrigationEvent, Recommendation, SatelliteObservation, WaterBalanceDaily, WeatherDaily  # noqa: F401


def main():
    Base.metadata.create_all(bind=engine)
    print('DB tables created')


if __name__ == '__main__':
    main()
