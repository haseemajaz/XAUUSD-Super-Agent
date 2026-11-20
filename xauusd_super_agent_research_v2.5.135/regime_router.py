"""Explicit strategy-family routing, not full signal/trade qualification.

Unknown context is not NEUTRAL. Routing preserves the existing family policies;
confidence, freshness, geometry, account binding and admission remain separate.
"""

from __future__ import annotations

from dataclasses import dataclass
import copy


@dataclass(frozen=True)
class RouteDecision:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class _RoutingMetadata:
    name: str
    ptype: str
    grade: str


def _regime_name(regime):
    if not isinstance(regime, dict):raise ValueError('Routing regime must be a dictionary')
    name = regime.get('name')
    if type(name) is not str or name not in ('NEUTRAL', 'TRENDING_UP', 'TRENDING_DOWN', 'RANGING', 'VOLATILE'):
        raise ValueError('An explicit known routing regime is required')
    return name


def _metadata(pattern, expected_timeframe=None):
    from patterns import PatternType
    from data_manager import TIMEFRAME_MINUTES
    try:
        name = pattern.name
        ptype = pattern.ptype.value
        grade = getattr(pattern, '_grade', 'C')
        if type(name) is not str or not name.strip():raise ValueError('Routing pattern name must be nonempty text')
        if type(ptype) is not str:raise ValueError('Unknown routing pattern type')
        PatternType(ptype)  # Validate known model categories, preserving the input protocol.
        if type(grade) is not str or grade not in ('A', 'B', 'C', 'D', 'X'):
            raise ValueError('Unknown routing grade')
        if hasattr(pattern, 'timeframe'):
            timeframe = pattern.timeframe
            if type(timeframe) is not str or timeframe not in TIMEFRAME_MINUTES:
                raise ValueError('Unsupported pattern routing timeframe')
            if expected_timeframe is not None and timeframe != expected_timeframe:
                raise ValueError('Signal/routing timeframe mismatch')
        return _RoutingMetadata(name, ptype, grade)
    except (AttributeError, TypeError, OverflowError) as exc:
        raise ValueError('Malformed routing pattern metadata') from exc


class RegimeRouter:
    TREND_TYPES = {"SMC", "CHART", "INDICATOR", "HTF_BIAS", "PROBABILITY"}
    RANGE_TYPES = {"SR", "CANDLE", "SMC", "FIBONACCI", "PROBABILITY"}
    VOLATILE_TYPES = {"SMC", "HTF_BIAS", "PROBABILITY"}
    BREAKOUT_WORDS = {"breakout", "trendline break", "continuation", "ema stack"}

    def _evaluate(self, metadata, regime_name) -> RouteDecision:
        ptype, grade = metadata.ptype, metadata.grade
        # Same configured phrases, insensitive to ordinary whitespace/case
        # variation. This is lexical routing, not semantic strategy inference.
        lowered = ' '.join(metadata.name.casefold().split())
        if regime_name in {'TRENDING_UP', 'TRENDING_DOWN'} and ptype not in self.TREND_TYPES:
            return RouteDecision(False, f'{ptype} disabled in {regime_name}')
        if regime_name == 'RANGING':
            if ptype not in self.RANGE_TYPES:
                return RouteDecision(False, f'{ptype} disabled in range')
            if any(word in lowered for word in self.BREAKOUT_WORDS):
                return RouteDecision(False, 'Breakout-style pattern disabled in range')
        if regime_name == 'VOLATILE':
            if grade != 'A':
                return RouteDecision(False, 'Volatile regime requires Grade A')
            if ptype not in self.VOLATILE_TYPES:
                return RouteDecision(False, f'{ptype} disabled in volatile regime')
        return RouteDecision(True, f'{ptype} allowed in {regime_name}')

    def evaluate(self, pattern, regime: dict) -> RouteDecision:
        name = _regime_name(regime)
        return self._evaluate(_metadata(pattern), name)

    def filter_results(self, results: dict, regime: dict):
        from data_manager import TIMEFRAME_MINUTES
        name = _regime_name(regime)  # One context for the complete batch, even if empty.
        if not isinstance(results, dict):raise ValueError('Routing results must be a dictionary')
        try:
            context = copy.deepcopy(dict(regime))
        except (TypeError, ValueError, AttributeError, RecursionError) as exc:
            raise ValueError('Routing context cannot be copied safely') from exc
        context['name'] = name
        prepared = {}
        for tf, patterns in results.items():
            if type(tf) is not str or tf not in TIMEFRAME_MINUTES:
                raise ValueError('Unsupported routing timeframe')
            if not isinstance(patterns, (list, tuple)):
                raise ValueError('Routing candidates must be a sequence')
            prepared[tf] = []
            for pattern in tuple(patterns):
                try:
                    owned = copy.deepcopy(pattern)
                except (TypeError, ValueError, AttributeError, RecursionError) as exc:
                    raise ValueError('Routing candidate cannot be copied safely') from exc
                prepared[tf].append((owned, _metadata(owned, tf)))
        routed, reasons = {}, []
        for tf, candidates in prepared.items():
            routed[tf] = []
            for pattern, metadata in candidates:
                # Preserve public evaluate overrides while isolating each
                # call from caller context and earlier callback mutations.
                decision = self.evaluate(pattern, copy.deepcopy(context))
                try:
                    allowed, reason = decision.allowed, decision.reason
                except (AttributeError, TypeError) as exc:
                    raise ValueError('Malformed routing decision') from exc
                if type(allowed) is not bool or type(reason) is not str or not reason.strip():
                    raise ValueError('Routing permission must be boolean with a text reason')
                reasons.append({'timeframe': tf, 'pattern': metadata.name,
                                'allowed': allowed, 'reason': reason})
                if allowed:routed[tf].append(pattern)
        return routed, reasons
