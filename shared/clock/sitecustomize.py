"""A pretend clock for Kit's own tests (1.8.49; kit_awkward). Python loads this by itself when its folder is on PYTHONPATH, and it
does nothing unless KIT_CLOCK names a moment ("2028-02-29T23:50:00", local time): then today, now, and time.time() start there
and run on from it. Only kit_awkward puts it on the path, and only for programs in a throwaway Kit.
"""
import os

if os.environ.get("KIT_CLOCK"):
    import datetime as _dt
    import time as _time
    _real_date, _real_datetime = _dt.date, _dt.datetime
    _start = _time.time()
    _base = _real_datetime.fromisoformat(os.environ["KIT_CLOCK"]).timestamp()
    _true_time, _true_local, _true_gm, _true_strftime, _true_ns = _time.time, _time.localtime, _time.gmtime, _time.strftime, _time.time_ns

    def _now():
        return _base + (_true_time() - _start)

    class _DateMeta(type):
        def __instancecheck__(cls, x):
            return isinstance(x, _real_date)

        def __subclasscheck__(cls, c):
            return issubclass(c, _real_date)

    class _DatetimeMeta(type):
        def __instancecheck__(cls, x):
            return isinstance(x, _real_datetime)

        def __subclasscheck__(cls, c):
            return issubclass(c, _real_datetime)

    class date(_real_date, metaclass=_DateMeta):
        def __new__(cls, *a, **k):
            return _real_date(*a, **k)

        @classmethod
        def today(cls):
            return _real_date.fromtimestamp(_now())

    class datetime(_real_datetime, metaclass=_DatetimeMeta):
        def __new__(cls, *a, **k):
            return _real_datetime(*a, **k)

        @classmethod
        def now(cls, tz=None):
            return _real_datetime.fromtimestamp(_now(), tz)

        @classmethod
        def today(cls):
            return _real_datetime.fromtimestamp(_now())

        @classmethod
        def utcnow(cls):
            return _real_datetime.fromtimestamp(_now(), _dt.timezone.utc).replace(tzinfo=None)

    for _name in ("fromisoformat", "fromtimestamp", "fromordinal", "strptime", "combine", "utcfromtimestamp", "fromisocalendar"):
        for _cls, _real in ((date, _real_date), (datetime, _real_datetime)):
            if hasattr(_real, _name):
                setattr(_cls, _name, staticmethod(getattr(_real, _name)))
    _dt.date, _dt.datetime = date, datetime
    _time.time = _now
    _time.time_ns = lambda: int(_now() * 1e9)
    _time.localtime = lambda secs=None: _true_local(_now() if secs is None else secs)
    _time.gmtime = lambda secs=None: _true_gm(_now() if secs is None else secs)
    _time.strftime = lambda fmt, t=None: _true_strftime(fmt, _true_local(_now()) if t is None else t)
