from datetime import date, timedelta


def _iter_days(start_day: date, end_day: date):
    d = start_day
    while d <= end_day:
        yield d
        d += timedelta(days=1)


def compute_daily_etf(
    start_day: date,
    end_day: date,
    thermal_etf_by_day: dict[str, float],
    proxy_etf_by_day: dict[str, float],
) -> dict[str, tuple[float, str]]:
    days = [d.isoformat() for d in _iter_days(start_day, end_day)]
    thermal_days = sorted(thermal_etf_by_day.keys())
    out: dict[str, tuple[float, str]] = {}
    last_known: float | None = None

    for day in days:
        if day in thermal_etf_by_day:
            e = max(0.05, min(1.2, float(thermal_etf_by_day[day])))
            out[day] = (e, 'thermal')
            last_known = e
            continue

        prev = max([td for td in thermal_days if td < day], default=None)
        nxt = min([td for td in thermal_days if td > day], default=None)
        if prev and nxt:
            dp = date.fromisoformat(prev)
            dn = date.fromisoformat(nxt)
            dd = date.fromisoformat(day)
            span = (dn - dp).days
            if 1 <= span <= 12:
                ep = float(thermal_etf_by_day[prev])
                en = float(thermal_etf_by_day[nxt])
                frac = (dd - dp).days / span
                e = ep + frac * (en - ep)
                e = max(0.05, min(1.2, e))
                out[day] = (e, 'interp')
                last_known = e
                continue

        if day in proxy_etf_by_day:
            e = max(0.05, min(1.2, float(proxy_etf_by_day[day])))
            out[day] = (e, 'proxy')
            last_known = e
            continue

        if last_known is not None:
            out[day] = (last_known, 'carry')
        else:
            out[day] = (0.55, 'default')

    return out


def eta_kc(etf: float, et0: float) -> tuple[float, float]:
    eta = etf * max(0.0, et0)
    kc = (eta / et0) if et0 > 0.1 else 0.0
    return eta, kc
