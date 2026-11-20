"""Point-in-time multi-timeframe snapshots with validated source alignment."""
from datetime import timedelta
import numpy as np
from data_manager import TIMEFRAME_MINUTES, normalize_ohlc, inspect_quality, assert_usable
from ledger_identity import utc_stamp
from research_statistics import finite_number
from detectors import run_detectors
from signal_filter import SignalFilter


def timeframe_delta(timeframe):
    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MINUTES:
        raise ValueError('Unsupported timeframe')
    return timedelta(minutes=TIMEFRAME_MINUTES[timeframe])


def _normalized_values(df):
    result = normalize_ohlc(df)
    result.index = result.index.tz_convert('UTC').as_unit('us')
    for name in ('Open', 'High', 'Low', 'Close', 'Volume', 'Spread'):
        if name in result:
            column = result[name]
            if column.dtype.kind in ('i', 'u', 'f'):
                result[name] = column.astype(float)
            else:
                def scalar(value):
                    if isinstance(value, (np.datetime64, np.timedelta64, np.ndarray, list, tuple, dict)):
                        raise ValueError('Non-scalar/temporal '+name)
                    return finite_number(value, name)
                result[name] = column.map(scalar)
            if not np.isfinite(result[name]).all():
                raise ValueError('Non-finite '+name)
    return result


def _validated_frame(df, timeframe):
    quality = inspect_quality(df, timeframe)
    assert_usable(quality, allow_missing=quality.missing_intervals)
    normalized = normalize_ohlc(df)
    for name in ('Volume', 'Spread'):
        if name in normalized:
            values = [finite_number(value, name) for value in normalized[name]]
            if any(value < 0 for value in values):
                raise ValueError(name+' must be nonnegative')
    return _normalized_values(normalized)


def closed_history(df, timeframe, decision_time):
    """Only bars with opening+fixed UTC duration <= aware decision time.

    Whole missing slots are retained as gaps, not filled. This checks declared
    cadence, not actual broker candle finality or daily/weekly DST scheduling.
    """
    delta = timeframe_delta(timeframe)
    cutoff = utc_stamp(decision_time, 'decision_time') - delta
    validated = _validated_frame(df, timeframe)
    return validated.loc[validated.index <= cutoff]


class MTFDecisionFunction:
    """EventBacktester callback with copied, validated source frames.

    Supplied base histories must match a contiguous window of that source.
    Copying caller frames prevents later caller mutation changing model evidence.
    """
    def __init__(self, frames, *, base_timeframe='M15',
                 scan_timeframes=('M5','M15','H1'), htf_timeframes=('H1','H4'),
                 min_confidence=72, min_grade='B', router=None, news_gate=None,
                 include_experimental=False):
        timeframe_delta(base_timeframe)
        if not isinstance(frames, dict) or base_timeframe not in frames or frames[base_timeframe] is None:
            raise ValueError('A base source frame is required')
        def configured(values, label):
            if isinstance(values, str):
                raise ValueError(label+' must be a timeframe sequence')
            result = tuple(values)
            if len(result) != len(set(result)):
                raise ValueError('Duplicate '+label)
            for tf in result: timeframe_delta(tf)
            return result
        self.scan_timeframes = configured(scan_timeframes, 'scan_timeframes')
        self.htf_timeframes = configured(htf_timeframes, 'htf_timeframes')
        if base_timeframe not in self.scan_timeframes:
            raise ValueError('Base timeframe must be scanned')
        self.frames = {}
        for tf, df in frames.items():
            timeframe_delta(tf)
            self.frames[tf] = None if df is None else _validated_frame(df, tf)
        self.base_timeframe = base_timeframe
        self.min_confidence, self.min_grade = min_confidence, min_grade
        self.router, self.news_gate = router, news_gate
        self.include_experimental = include_experimental

    def __call__(self, base_history):
        # The backtester can pass train/test windows, not just an archive prefix.
        # Compare a vectorized normalized window instead of revalidating entire
        # auxiliary archives on every decision. No unverified history substitutes
        # different prices for an already validated source.
        history = _normalized_values(base_history)
        if history.empty:
            raise ValueError('Base history must be nonempty')
        source = self.frames[self.base_timeframe]
        expected = source.loc[(source.index >= history.index[0]) & (source.index <= history.index[-1])]
        if any(name not in history for name in source.columns) or not history[list(source.columns)].equals(expected):
            raise ValueError('Base history disagrees with validated source frame')
        decision_time = history.index[-1] + timeframe_delta(self.base_timeframe)
        raw, htf = {}, {}
        for tf in dict.fromkeys(self.scan_timeframes + self.htf_timeframes):
            source = history if tf == self.base_timeframe else self.frames.get(tf)
            if source is None:
                current = None
            elif tf == self.base_timeframe:
                current = source
            else:
                current = source.loc[source.index <= decision_time - timeframe_delta(tf)]
            if tf in self.htf_timeframes:
                htf[tf] = current if current is not None and len(current) >= 50 else None
            if tf in self.scan_timeframes:
                raw[tf] = run_detectors(current, tf, include_experimental=self.include_experimental) if current is not None and len(current) >= 250 else []
        signal_filter = SignalFilter(min_confidence=self.min_confidence, min_grade=self.min_grade)
        filtered, _, regime, _, _ = signal_filter.process(raw, htf, as_of=decision_time.to_pydatetime(), apply_dedup=False)
        if self.router is not None:
            filtered, _ = self.router.filter_results(filtered, regime)
        if self.news_gate is not None and self.news_gate.evaluate(decision_time.to_pydatetime()).blocked:
            return []
        return filtered.get(self.base_timeframe, [])
