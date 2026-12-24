"""Time is minutes since Monday 4 January 2027, so four weeks can run in seconds and every run is repeatable."""
from datetime import datetime, timedelta

START = datetime(2027, 1, 4)
DAY, WEEK = 1440, 10080


def stamp(at):
    return (START + timedelta(minutes=at)).strftime("%a %d %b, %H:%M")


def at_time(day, hour, minute=0):
    return day * DAY + hour * 60 + minute


def workday(at):
    """The same time, moved past a weekend."""
    while (at // DAY) % 7 >= 5:
        at += DAY
    return at
