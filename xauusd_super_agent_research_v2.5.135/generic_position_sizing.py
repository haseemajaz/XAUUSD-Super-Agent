"""Finite, conservative generic pip-value estimates; not broker trade approval."""
import math
from decimal import Decimal, localcontext, ROUND_FLOOR

DEFAULTS = {'balance':0, 'risk_pct':1., 'entry':0, 'sl':0, 'pip_size':.01,
            'pip_value':1., 'min_lot':.01, 'max_lot':100., 'lot_step':.01}


def estimate_position_size(**settings):
    if set(settings).difference(DEFAULTS):
        raise ValueError('Unsupported sizing input')
    values={}
    for name, default in DEFAULTS.items():
        value=settings.get(name,default)
        if type(value) not in (int,float,str):
            raise ValueError(f'{name} must be a scalar real number')
        try:
            value=float(value)
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError(f'{name} must be finite') from exc
        if not math.isfinite(value) or value<=0:
            raise ValueError(f'{name} must be finite and positive')
        values[name]=value
    if values['risk_pct']>100:
        raise ValueError('risk_pct must be within (0, 100]')
    if values['max_lot']<values['min_lot']:
        raise ValueError('max_lot must not be below min_lot')
    if values['entry']==values['sl']:
        raise ValueError('Stop distance must be positive')
    try:
        with localcontext() as context:
            context.prec=2000  # Covers exponent spans of finite binary64 inputs.
            d={name:Decimal(str(value)) for name,value in values.items()}
            distance=abs(d['entry']-d['sl'])
            pips=distance/d['pip_size']
            budget=d['balance']*d['risk_pct']/100
            cost=pips*d['pip_value']
            cap=min(budget/cost,d['max_lot'])
            units=(cap/d['lot_step']).to_integral_value(rounding=ROUND_FLOOR)
            lots=units*d['lot_step']
            approved=lots>=d['min_lot'] and lots>0
            reason='Generic advisory estimate only' if approved else 'Minimum step-aligned lot exceeds budget or volume cap'
            if not approved:lots=Decimal(0)
            # The actual returned float, not an ideal pre-conversion lot, must
            # satisfy grid/cap/minimum and requested risk after serialization.
            lot_value=float(lots);reported_lots=Decimal(str(lot_value))
            if approved and (not math.isfinite(lot_value) or lot_value<=0
                    or reported_lots % d['lot_step'] != 0
                    or reported_lots<d['min_lot'] or reported_lots>d['max_lot']):
                raise ValueError('Lot cannot be represented on the specified volume grid')
            actual=reported_lots*cost
            actual_value=float(actual)
            if approved and (not math.isfinite(actual_value) or actual_value<=0
                    or actual>budget or Decimal(str(actual_value))>budget):
                raise ValueError('Returned lot risk cannot be represented within budget')
            def report(value,label,positive=True):
                number=float(value)
                if not math.isfinite(number) or positive and number<=0:
                    raise ValueError(f'{label} exceeds finite positive reporting range')
                return number
            return {
                'approved':bool(approved),'reason':reason,
                'model':'generic_pip_value_estimate',
                'warning':'Generic estimate only; pip value must use the same currency units as balance. No currency conversion is performed. Verify contract size, tick value, costs and volume limits with your broker. Not broker qualification or execution approval.',
                'lot_size':lot_value,'sl_distance':report(distance,'Stop distance'),
                'sl_pips':report(pips,'Stop pips'),'risk_usd':report(budget,'Risk budget'),
                'risk_budget':report(budget,'Risk budget'),'risk_units':'CALLER_BALANCE_UNITS',
                'risk_actual':report(actual,'Actual risk',positive=approved),
                'risk_pct':values['risk_pct'],'balance':values['balance'],
                'pip_size':values['pip_size'],'pip_value':values['pip_value'],
                'min_lot':values['min_lot'],'max_lot':values['max_lot'],'lot_step':values['lot_step'],
                'micro_lots':report(reported_lots*100,'Micro-lot equivalent',positive=approved),
                'execution_enabled':False,
            }
    except (ArithmeticError,OverflowError) as exc:
        raise ValueError('Sizing arithmetic exceeds supported range') from exc
