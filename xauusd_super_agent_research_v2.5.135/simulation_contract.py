"""Bounded two-point IID research simulation; not broker or forecast evidence."""
import math
from decimal import Decimal, localcontext
from fractions import Fraction
from numbers import Real
import numpy as np
from research_statistics import finite_number, integer

MAX_SIMULATIONS=100_000
MAX_TRADES=100_000
MAX_STEPS=5_000_000
MODEL='two_point_iid_fixed_fraction'

def number(value,label):
    if not isinstance(value,Real):raise ValueError(label+' must be a real number')
    return finite_number(value,label)

def settings(win_rate,avg_win_r,avg_loss_r,n_trades,n_simulations,initial_balance,risk_pct,seed):
    rate=number(win_rate,'win_rate');win=number(avg_win_r,'avg_win_r');loss=number(avg_loss_r,'avg_loss_r')
    initial=number(initial_balance,'initial_balance');risk=number(risk_pct,'risk_pct')
    n=integer(n_trades,'n_trades',1);s=integer(n_simulations,'n_simulations',1)
    seed=None if seed is None else integer(seed,'seed',0)
    if not 0<=rate<=100 or win<0 or loss>0 or initial<=0 or not 0<risk<=100:
        raise ValueError('Invalid simulation probability, signed R, balance or risk')
    if n>MAX_TRADES or s>MAX_SIMULATIONS or n*s>MAX_STEPS:
        raise ValueError('Simulation exceeds supported workload budget')
    return rate,win,loss,n,s,initial,risk,seed

def percentile(ordered,percent):
    """Linear empirical percentile of ordered balances, rounded only once."""
    if len(ordered)==0:raise ValueError('Simulation percentile requires balances')
    percent=number(percent,'percentile')
    if not 0<=percent<=100:raise ValueError('Simulation percentile must be in 0..100')
    rank=(len(ordered)-1)*Fraction.from_float(percent)/100
    low=rank.numerator//rank.denominator
    high=min(low+1,len(ordered)-1)
    weight=rank-low
    left=Fraction.from_float(number(ordered[low],'simulation balance'))
    right=Fraction.from_float(number(ordered[high],'simulation balance'))
    return finite_number(float(left*(1-weight)+right*weight),'simulation percentile')


def _growth_factors(risk,win,loss):
    # Three finite binary64 operands and the /100 percentage conversion fit
    # within 4000 decimal digits across their full exponent range. Preserve
    # factors in Decimal, rather than first under/overflowing a float product.
    with localcontext() as context:
        context.prec=4000
        fraction=Decimal.from_float(risk)/100
        return tuple(Decimal(1)+fraction*Decimal.from_float(value) for value in (win,loss))


def _transition(balance,factor):
    """One fixed-fraction transition; round the final binary64 balance once."""
    with localcontext() as context:
        context.prec=4000
        result=float(Decimal.from_float(balance)*factor)
    if not math.isfinite(result):raise ValueError('Simulated balance exceeds finite reporting range')
    return result


def simulate(win_rate,avg_win_r,avg_loss_r,n_trades=100,n_simulations=1000,initial_balance=10000,risk_pct=1.,seed=42):
    rate,win,loss,n,s,initial,risk,seed=settings(win_rate,avg_win_r,avg_loss_r,n_trades,n_simulations,initial_balance,risk_pct,seed)
    rng=np.random.default_rng(seed);horizon=min(n,50)
    win_factor,loss_factor=_growth_factors(risk,win,loss)
    selected=[int(i) for i in np.linspace(0,s-1,min(s,10),dtype=int)]
    wanted=set(selected);curves={};finals=[]
    for i in range(s):
        balance=initial;curve=[balance] if i in wanted else None
        for step in range(1,n+1):
            if balance<=0:break
            factor=win_factor if rng.random()<rate/100. else loss_factor
            balance=_transition(balance,factor)
            if curve is not None and step<=horizon:curve.append(balance)
        finals.append(balance)
        if curve is not None:
            # Nonpositive balances are absorbed, not clamped: debt is retained.
            curve.extend([balance]*(horizon+1-len(curve)));curves[i]=curve
    ordered=sorted(finals)
    return {'simulation_schema_version':1,'model':MODEL,'n_simulations':s,'n_trades':n,
        'initial_balance':initial,'risk_pct':risk,'seed':seed,
        'win_rate_used':rate,'avg_win_r_used':win,'avg_loss_r_used':loss,
        **{'p'+str(p):percentile(ordered,p) for p in (5,25,50,75,95)},
        'prob_profit':round(100*sum(v>initial for v in finals)/s,1),
        'prob_ruin':round(100*sum(v<=0 or v<initial-v for v in finals)/s,1),
        'risk_measure':'terminal_balance_below_half_initial',
        'balance_policy':'absorb_nonpositive_without_clamping',
        'sample_selection':'evenly_spaced_simulation_indices',
        'sample_simulation_indices':selected,'sample_trade_indices':list(range(horizon+1)),
        'display_horizon_trades':horizon,'sample_curves':[curves[i] for i in selected]}

def validate_declared(row):
    """Validate explicit v1 packet; legacy packets retain their separate reader."""
    version=row.get('simulation_schema_version')
    if type(version) is not int or version!=1:raise ValueError('Unsupported simulation schema')
    rate,win,loss,n,s,initial,risk,seed=settings(row.get('win_rate_used'),row.get('avg_win_r_used'),row.get('avg_loss_r_used'),row.get('n_trades'),row.get('n_simulations'),row.get('initial_balance'),row.get('risk_pct'),row.get('seed'))
    required={'model':MODEL,'risk_measure':'terminal_balance_below_half_initial',
        'balance_policy':'absorb_nonpositive_without_clamping','sample_selection':'evenly_spaced_simulation_indices'}
    if any(row.get(k)!=v for k,v in required.items()):raise ValueError('Simulation semantics mismatch')
    h=min(n,50)
    if type(row.get('display_horizon_trades')) is not int or row['display_horizon_trades']!=h:
        raise ValueError('Simulation display horizon mismatch')
    trade_indices=row.get('sample_trade_indices');ids=row.get('sample_simulation_indices')
    expected=[int(i) for i in np.linspace(0,s-1,min(s,10),dtype=int)]
    if type(trade_indices) is not list or any(type(v) is not int for v in trade_indices) or trade_indices!=list(range(h+1)):
        raise ValueError('Simulation trade-index alignment mismatch')
    if type(ids) is not list or any(type(v) is not int for v in ids) or ids!=expected:
        raise ValueError('Simulation sample selection mismatch')
    curves=row.get('sample_curves')
    if type(curves) is not list or len(curves)!=len(ids):raise ValueError('Simulation sample count mismatch')
    win_factor,loss_factor=_growth_factors(risk,win,loss)
    for curve in curves:
        if type(curve) is not list or len(curve)!=h+1 or curve[0]!=initial:
            raise ValueError('Simulation curve alignment/start mismatch')
        absorbed=None;previous=None
        for value in curve:
            value=number(value,'sampled balance')
            if absorbed is not None and value!=absorbed:raise ValueError('Absorbed simulation balance changed')
            if previous is not None and previous>0:
                possible=[]
                for factor in ((loss_factor,) if rate==0 else (win_factor,) if rate==100 else (win_factor,loss_factor)):
                    try:possible.append(_transition(previous,factor))
                    except ValueError:continue
                if not any(math.isclose(value,candidate,rel_tol=1e-12,abs_tol=0.) for candidate in possible):
                    raise ValueError('Sampled balance contradicts two-point model')
            if value<=0:absorbed=value
            previous=value

    # A prefix is not a terminal observation. With every simulation retained,
    # full-horizon curves (or paths already absorbed) do identify all finals.
    if len(curves)==s and all(n==h or curve[-1]<=0 for curve in curves):
        finals=[number(curve[-1],'terminal sampled balance') for curve in curves]
        ordered=sorted(finals)
        for p in (5,25,50,75,95):
            actual=number(row.get('p'+str(p)),'simulation percentile')
            expected=percentile(ordered,p)
            # Retain the reader's established relative precision allowance for
            # historical v1 arithmetic; no absolute tolerance can invent zero.
            if not math.isclose(actual,expected,rel_tol=1e-12,abs_tol=0.):
                raise ValueError('Simulation percentile contradicts retained terminal population')
        expected_profit=round(100*sum(value>initial for value in finals)/s,1)
        expected_risk=round(100*sum(value<=0 or value<initial-value for value in finals)/s,1)
        if number(row.get('prob_profit'),'prob_profit')!=expected_profit:
            raise ValueError('Simulation profit probability contradicts retained terminal population')
        if number(row.get('prob_ruin'),'prob_ruin')!=expected_risk:
            raise ValueError('Simulation terminal risk contradicts retained terminal population')
