"""Noticing power dips (no Pi needed: the readings are made up)."""
from bolt_body.power import PowerWatch


def watch(readings):
    seen = []
    w = PowerWatch(seen.append, read=lambda: readings.pop(0))
    return w, seen


def test_a_long_dip_counts_once():
    w, seen = watch([0x0, 0x50005, 0x50005, 0x50000, 0x50005])
    for _ in range(5):
        w.check()
    assert seen == [1, 2]                               # low, still low (same dip), fine, low again


def test_a_short_dip_between_checks_is_caught_by_the_since_start_up_bit():
    w, seen = watch([0x0, 0x50000])
    w.check(); w.check()
    assert seen == [1]


def test_an_old_dip_from_before_she_started_isnt_news():
    w, seen = watch([0x50000, 0x50000])
    w.check(); w.check()
    assert seen == []


def test_no_vcgencmd_no_fuss():
    w, seen = watch([None])
    assert w.check() is False and seen == []
