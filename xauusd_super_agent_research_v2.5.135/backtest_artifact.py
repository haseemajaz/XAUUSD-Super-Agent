"""Finite, internally consistent legacy backtest artifacts; not fill authentication."""
import json
import math
import sys
from pathlib import Path
from numbers import Real
from build_info import _mapping_snapshot, configuration_fingerprint
from ledger_identity import stored_stamp
from research_statistics import finite_number, integer, finite_sum, finite_mean, profit_factor, drawdown, finite_equity

MAX_RESULT_BYTES = 16 * 1024 * 1024
TIMEFRAMES = frozenset(('M1','M5','M15','M30','H1','H4','D1','W1'))



def simplify_strategy_name(name: str) -> str:
    for k in ["Resistance-Flip","Support-Flip"]:
        if k in name: return "S/R Flip Retest"
    if "Consolidation Breakout" in name: return "Consolidation Breakout"
    if "EMA Trend Pullback"     in name: return "EMA Trend Continuation"
    if "Stop-Hunt Reversal"     in name: return "Stop-Hunt Reversal"
    if "CHoCH"  in name: return "CHoCH"
    if "OTE"    in name: return "ICT OTE"
    if "Order Block" in name: return "Order Block"
    if "Alligator"   in name: return "Alligator"
    if "EMA "        in name: return "EMA Signal"
    if "RSI"         in name: return "RSI Signal"
    if "MACD"        in name: return "MACD Signal"
    if "OBV"         in name: return "OBV Signal"
    if "Volume Spike" in name: return "Volume Spike"
    return name[:30]

def _label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(field+' must be nonempty text')
    return str(value)


def _count(value, field, minimum=0):
    value = integer(value, field, minimum)
    if value > sys.maxsize:
        raise ValueError(field+' exceeds supported record range')
    return int(value)


def _number(value, field):
    if not isinstance(value, Real):
        raise ValueError(field+' must be a real number, not text')
    return finite_number(value, field)


def _timed_execution(row):
    """Internal coherence of the declared legacy fixed-bracket replay contract.

    Untimed historical rows lack this evidence and keep their compatibility path.
    These checks do not authenticate candles, intrabar order or broker execution.
    """
    if row['bars_held'] < 1 or row['exit_bar'] != row['bar_index'] + row['bars_held'] - 1:
        raise ValueError('Timed trade exit bar contradicts entry/holding count')
    entry, stop, target = (row[key] for key in ('entry', 'stop_loss', 'take_profit'))
    exit_price = row['exit_price']
    if exit_price <= 0:
        raise ValueError('Timed trade exit price must be positive')
    outcome = row['outcome']
    if outcome == 'win' and exit_price != target or outcome == 'loss' and exit_price != stop:
        raise ValueError('Timed trade exit price contradicts terminal bracket fill')
    if outcome == 'expired' and not min(stop, target) < exit_price < max(stop, target):
        raise ValueError('Timed expired mark must be inside the unhit bracket')
    risk = abs(entry - stop)
    ratio = abs(target - entry) / risk
    move = (exit_price - entry) * (1 if row['direction'] == 'BUY' else -1)
    pnl = move / risk
    if not math.isfinite(ratio) or not math.isfinite(pnl):
        raise ValueError('Timed trade geometry exceeds finite arithmetic')
    # Producer rr is a one-decimal display field; pnl_r is unrounded measured R.
    if row['rr'] != round(ratio, 1):
        raise ValueError('Timed trade rr contradicts displayed bracket geometry')
    if row['pnl_r'] != pnl:
        raise ValueError('Timed trade pnl_r contradicts exit geometry')
    if row['max_favorable'] < max(0.0, move) or row['max_adverse'] < max(0.0, -move):
        raise ValueError('Timed trade excursions do not cover its exit move')


def validate_trade_record(row):
    if type(row) is not dict:
        raise ValueError('Trade record must be a mapping')
    result = dict(row)
    for key, minimum in (('id',1),('bar_index',0),('exit_bar',0),('bars_held',0)):
        result[key] = _count(row.get(key), key, minimum)
    for key in ('strategy','ptype','direction','timeframe','timestamp','outcome'):
        result[key] = _label(row.get(key), key)
    if result['direction'] not in ('BUY','SELL') or result['timeframe'] not in TIMEFRAMES:
        raise ValueError('Trade direction/timeframe is unsupported')
    if result['outcome'] not in ('win','loss','expired'):
        raise ValueError('Trade is not a supported completed/censored outcome')
    for key in ('entry','stop_loss','take_profit','rr','confidence','exit_price','pnl_r','max_adverse','max_favorable'):
        result[key] = _number(row.get(key), key)
    entry,stop,target = (result[key] for key in ('entry','stop_loss','take_profit'))
    if (min(entry,stop,target) <= 0 or not
            (stop < entry < target if result['direction']=='BUY' else target < entry < stop)):
        raise ValueError('Trade has invalid directional geometry')
    if (not 0 <= result['confidence'] <= 100 or result['rr'] < 0 or
            min(result['exit_price'],result['max_adverse'],result['max_favorable']) < 0):
        raise ValueError('Trade has invalid numeric fields')
    pnl = result['pnl_r']
    if result['outcome']=='win' and pnl <= 0 or result['outcome']=='loss' and pnl >= 0:
        raise ValueError('Trade outcome contradicts pnl_r')
    decision=result.get('decision_time_utc');entry_open=result.get('entry_bar_open_utc')
    if decision is not None or entry_open is not None:
        from datetime import timedelta
        from data_manager import TIMEFRAME_MINUTES
        opened=stored_stamp(result['timestamp'],'signal source candle open')
        decided=stored_stamp(decision,'signal decision time')
        entered=stored_stamp(entry_open,'entry bar open')
        if decided!=opened+timedelta(minutes=TIMEFRAME_MINUTES[result['timeframe']]) or entered<decided:
            raise ValueError('Replay timing fields contradict nominal source/entry order')
        _timed_execution(result)
    return result


def _rate(value, wins, total, field='win_rate'):
    if total == 0:
        if value is not None:
            raise ValueError(field+' must be unknown without resolved support')
        return
    rate = _number(value, field)
    if not 0 <= rate <= 100 or not math.isclose(rate,round(100*wins/total,1),rel_tol=0,abs_tol=1e-9):
        raise ValueError(field+' contradicts counts')


def _group_stats(groups, total, wins, *, strategy):
    if type(groups) is not dict:
        raise ValueError('Breakdown must be a mapping')
    n_sum = low_wins = high_wins = 0
    for name, group in groups.items():
        _label(name,'group name')
        if type(group) is not dict:raise ValueError('Invalid breakdown row')
        n = _count(group.get('total'),'group total',1)
        _number(group.get('total_r'),'group total_r')
        if strategy or 'wins' in group or 'losses' in group:
            w = _count(group.get('wins'),'group wins')
            losses = _count(group.get('losses'),'group losses')
            if w+losses != n:raise ValueError('Group counts contradict')
            _rate(group.get('win_rate'),w,n,'group win_rate')
            low_wins += w;high_wins += w
        else:
            # Legacy type groups stored only a one-decimal percentage. Respect
            # its rounding interval rather than inventing an exact win count.
            rate = _number(group.get('win_rate'),'type win_rate')
            if not 0 <= rate <= 100:raise ValueError('Invalid type win rate')
            low=max(0,math.ceil((rate-.050000001)*n/100))
            high=min(n,math.floor((rate+.050000001)*n/100))
            if low > high:raise ValueError('Type win rate has no integer support')
            low_wins += low;high_wins += high
        if strategy:_number(group.get('avg_r'),'group avg_r')
        n_sum += n
    if n_sum != total or not low_wins <= wins <= high_wins:
        raise ValueError('Breakdown support contradicts overall support')


def _matches(value, expected, field):
    if expected is None:
        if value is not None:raise ValueError(field+' contradicts retained evidence')
    elif not math.isclose(_number(value,field),expected,rel_tol=1e-12,abs_tol=1e-12):
        raise ValueError(field+' contradicts retained evidence')


def _complete_tail(row, records):
    if len(records) != row['all_records']:return
    resolved=[item for item in records if item['outcome'] in ('win','loss')]
    wins=[item['pnl_r'] for item in resolved if item['outcome']=='win']
    losses=[item['pnl_r'] for item in resolved if item['outcome']=='loss']
    if len(wins) != row['wins'] or len(losses) != row['losses']:
        raise ValueError('Retained outcomes contradict counts')
    pnl=[item['pnl_r'] for item in resolved];factor=profit_factor(pnl)
    expected={'total_r':round(finite_sum(pnl),2),
        'avg_win_r':round(finite_mean(wins),2) if wins else 0.,
        'avg_loss_r':round(finite_mean(losses),2) if losses else 0.,
        'profit_factor':round(factor,2) if factor is not None else None,
        'expectancy':round(finite_mean(pnl),3) if pnl else None,
        'max_drawdown_r':round(drawdown(pnl),2)}
    for key,value in expected.items():_matches(row[key],value,key)
    for key, label in (('by_strategy',lambda item:simplify_strategy_name(item['strategy'])),('by_type',lambda item:item['ptype'])):
        groups={}
        for item in resolved:groups.setdefault(label(item),[]).append(item)
        if set(groups) != set(row[key]):raise ValueError('Breakdown names contradict retained evidence')
        for name,items in groups.items():
            group=row[key][name];values=[item['pnl_r'] for item in items]
            _matches(group['total'],len(items),'group support')
            _matches(group['total_r'],round(finite_sum(values),2),'group total_r')
            _rate(group['win_rate'],sum(item['outcome']=='win' for item in items),len(items),'group win_rate')
            if key=='by_strategy':_matches(group['avg_r'],round(finite_mean(values),2),'group avg_r')
    points=finite_equity(pnl)
    for point,record,equity in zip(row['equity_curve'],resolved,points):
        if point['bar'] != record['bar_index'] or point['outcome'] != record['outcome']:
            raise ValueError('Equity order contradicts retained evidence')
        _matches(point['cum_r'],round(equity,3),'equity prefix')


def _monte_carlo(row):
    if type(row) is not dict:raise ValueError('Invalid Monte Carlo mapping')
    _count(row.get('n_simulations'),'n_simulations',1)
    n = _count(row.get('n_trades'),'n_trades',1)
    if _number(row.get('initial_balance'),'initial_balance') <= 0:
        raise ValueError('Invalid simulation balance')
    if not 0 < _number(row.get('risk_pct'),'risk_pct') <= 100:
        raise ValueError('Invalid simulation risk')
    points=[_number(row.get(key),key) for key in ('p5','p25','p50','p75','p95')]
    if points != sorted(points):raise ValueError('Simulation percentiles are unordered')
    for key in ('prob_profit','prob_ruin'):
        if not 0 <= _number(row.get(key),key) <= 100:raise ValueError('Invalid simulation probability')
    curves=row.get('sample_curves')
    if type(curves) is not list or not 1 <= len(curves) <= 10:
        raise ValueError('Invalid sampled simulation curves')
    for curve in curves:
        if type(curve) is not list or not 2 <= len(curve) <= min(n+1,51):
            raise ValueError('Invalid simulation curve length')
        for value in curve:_number(value,'simulation balance')

    if 'simulation_schema_version' in row:
        from simulation_contract import validate_declared
        validate_declared(row)


def validate_backtest_results(payload, *, require_provenance=True):
    try:
        row = _mapping_snapshot(payload)
        stored_stamp(row.get('generated'),'generated')
        counts={key:_count(row.get(key),key) for key in ('all_records','total_trades','wins','losses','expired')}
        n,w,l,e=(counts[key] for key in ('total_trades','wins','losses','expired'))
        if n != w+l or counts['all_records'] != n+e:
            raise ValueError('Overall outcome counts contradict')
        _rate(row.get('win_rate'),w,n)
        for key in ('total_r','avg_win_r','avg_loss_r','max_drawdown_r'):
            _number(row.get(key),key)
        if row['avg_win_r'] < 0 or row['avg_loss_r'] > 0 or row['max_drawdown_r'] < 0:
            raise ValueError('Invalid signed statistics')
        if not w and row['avg_win_r'] != 0 or not l and row['avg_loss_r'] != 0:
            raise ValueError('Unsupported outcome-category average')
        if n:
            _number(row.get('expectancy'),'expectancy')
        elif row.get('expectancy') is not None or row['total_r'] != 0 or row['max_drawdown_r'] != 0:
            raise ValueError('Statistics without resolved support must be unknown/empty')
        factor=row.get('profit_factor')
        if not l:
            if factor is not None:raise ValueError('Profit factor undefined without losses')
        elif _number(factor,'profit_factor') < 0:
            raise ValueError('Invalid profit factor')
        _group_stats(row.get('by_strategy'),n,w,strategy=True)
        _group_stats(row.get('by_type'),n,w,strategy=False)
        curve=row.get('equity_curve')
        if type(curve) is not list or len(curve) != min(n,200):
            raise ValueError('Invalid equity curve support')
        for point in curve:
            if type(point) is not dict or point.get('outcome') not in ('win','loss'):
                raise ValueError('Invalid equity point')
            _count(point.get('bar'),'equity bar');_number(point.get('cum_r'),'cumulative R')
        tail=row.get('trades')
        if type(tail) is not list or len(tail) != min(counts['all_records'],100):
            raise ValueError('Invalid retained trade support')
        normalized=[];seen=set()
        for value in tail:
            item=validate_trade_record(value);key=(item['timeframe'],item['id'])
            if key in seen:raise ValueError('Duplicate retained trade identity')
            seen.add(key);normalized.append(item)
        row['trades']=normalized
        _complete_tail(row,normalized)
        if curve and not math.isclose(curve[-1]['cum_r'],row['total_r'],rel_tol=1e-12,abs_tol=.0056):
            raise ValueError('Final equity point contradicts total R')
        if 'monte_carlo' in row:
            mc=row['monte_carlo'];_monte_carlo(mc)
            if 'simulation_schema_version' in mc:
                if not n:raise ValueError('Simulation lacks resolved outcome support')
                for key,metric in (('win_rate_used','win_rate'),('avg_win_r_used','avg_win_r'),('avg_loss_r_used','avg_loss_r')):
                    _matches(mc[key],row[metric],'simulation input '+key)

        if row.get('ready') is False or row.get('error'):
            raise ValueError('Failed/unready packet is not a completed artifact')
        if require_provenance:
            meta=row.get('provenance')
            if type(meta) is not dict:raise ValueError('Missing result provenance')
            version=_label(meta.get('build_version'),'build version')
            if version.strip().upper()=='UNKNOWN':raise ValueError('Unknown build provenance')
            stored_stamp(meta.get('generated_utc'),'provenance generation')
            runtime=meta.get('runtime')
            if type(runtime) is not dict:raise ValueError('Missing runtime provenance')
            for key in ('python','implementation','platform'):_label(runtime.get(key),'runtime '+key)
            cfg=meta.get('configuration')
            if type(cfg) is not dict or configuration_fingerprint(cfg) != meta.get('configuration_sha256'):
                raise ValueError('Result configuration fingerprint mismatch')
            _label(cfg.get('symbol'),'configuration symbol')
            tfs=cfg.get('timeframes')
            if type(tfs) is not list or not tfs or any(type(tf) is not str or tf not in TIMEFRAMES for tf in tfs) or len(set(tfs)) != len(tfs):
                raise ValueError('Invalid configuration timeframes')
            if any(item['timeframe'] not in tfs for item in normalized):
                raise ValueError('Trade/configuration timeframe mismatch')
        return row
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:
        raise ValueError('Invalid backtest results: '+str(exc)) from exc


def _unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate result JSON key')
        result[key]=value
    return result


def _invalid_constant(value):
    raise ValueError('Non-finite result JSON constant: '+value)


def load_backtest_results(path):
    with Path(path).open('rb') as handle:
        raw=handle.read(MAX_RESULT_BYTES+1)
    if len(raw) > MAX_RESULT_BYTES:raise ValueError('Backtest result exceeds 16 MiB reader limit')
    try:
        packet=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=_unique_object,parse_constant=_invalid_constant)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise ValueError('Malformed backtest result JSON') from exc
    return validate_backtest_results(packet)
