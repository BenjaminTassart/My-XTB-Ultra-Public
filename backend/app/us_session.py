"""Séance ordinaire des actions américaines. Aucune requête au fournisseur."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo('America/New_York')
# https://www.nyse.com/trade/hours-calendars
# Les dates incluent les jours de fermeture observés en semaine.
HOLIDAYS = {
    2026: {'01-01', '01-19', '02-16', '04-03', '05-25', '06-19', '07-03', '09-07', '11-26', '12-25'},
    2027: {'01-01', '01-18', '02-15', '03-26', '05-31', '06-18', '07-05', '09-06', '11-25', '12-24'},
    2028: {'01-17', '02-21', '04-14', '05-29', '06-19', '07-04', '09-04', '11-23', '12-25'},
}
SHORT_DAYS = {'2026-11-27', '2026-12-24', '2027-11-26', '2028-07-03', '2028-11-24'}


def now():
    return datetime.now(timezone.utc)


def bounds(day: date):
    if day.weekday() >= 5 or day.isoformat()[5:] in HOLIDAYS.get(day.year, ()):
        return None
    end = 13 if day.isoformat() in SHORT_DAYS else 16
    return (datetime.combine(day, time(9, 30), NEW_YORK),
            datetime.combine(day, time(end), NEW_YORK))


def is_open(instant: datetime):
    local = instant.astimezone(NEW_YORK)
    hours = bounds(local.date())
    return bool(hours and hours[0] <= local < hours[1])


def window():
    """Plage en cours ou prochaine plage, en secondes Unix pour le fuseau du client."""
    local = now().astimezone(NEW_YORK)
    day = local.date()
    while True:
        hours = bounds(day)
        if hours and local < hours[1]:
            start, end = hours
            return dict(open=local >= start, opens_at=int(start.timestamp()), closes_at=int(end.timestamp()),
                        short=end.hour == 13, calendar_known=day.year in HOLIDAYS)
        day += timedelta(days=1)
