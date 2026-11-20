"""Fail-closed views of completed web scanner publications, not trade approval."""
from __future__ import annotations
import copy
import json
import math
import time
from runtime_identity import validate_identity_digest
from research_geometry import midpoint

LISTS=('signals','research_context','alligator_context','opportunities','opportunity_events','fib_fvg_events')
MAPS=('candles','radar','candle_matrix','fib_fvg','fib_fvg_research','smc_price_action','ma_rsi','gold_intelligence','ai_export_snapshot')


def _number(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError('Non-finite or nonnumeric live value')
    return float(value)


def safe_live_view(raw, *, scan_interval, as_of=None, include_ai=False):
    raw=raw if isinstance(raw,dict) else {}
    now=time.time() if as_of is None else as_of
    age=quote_age=None
    reason='No verified completed live scanner cycle'
    try:
        now=_number(now);interval=_number(scan_interval)
        if interval<=0:raise ValueError('Invalid scan interval')
        max_age=max(interval*3,15)
        if not math.isfinite(max_age):raise ValueError('Invalid scan interval')
        if raw.get('connected') is not True or raw.get('error'):
            raise ValueError(str(raw.get('error') or reason))
        age=now-_number(raw.get('last_scan_epoch'))
        quote_age=now-_number(raw.get('last_quote_epoch'))
        if not -1<=age<=max_age or not -1<=quote_age<=30:
            raise ValueError('Completed scanner cycle or broker quote is stale/future')
        identity=validate_identity_digest(raw.get('account_identity_sha256'))
        symbol=raw.get('symbol')
        if not isinstance(symbol,str) or not symbol.strip() or symbol!=symbol.strip():
            raise ValueError('Resolved live symbol is unavailable')
        if type(raw.get('scan_count')) is not int or raw['scan_count']<=0:
            raise ValueError('Invalid completed scan counter')
        price,bid,ask,spread=(_number(raw.get(k)) for k in ('price','bid','ask','spread'))
        if min(price,bid,ask)<=0 or ask<bid or not bid<=price<=ask or spread<0:
            raise ValueError('Invalid executable quote geometry')
        if not math.isclose(price,midpoint(bid, ask),rel_tol=1e-12,abs_tol=0.0) or not math.isclose(spread,ask-bid,rel_tol=1e-9,abs_tol=0.0):
            raise ValueError('Quote midpoint or spread contradicts bid/ask')
        account=raw.get('account')
        if account is None:account={}
        if not isinstance(account,dict) or (account.get('account_identity_sha256') not in (None,identity)):
            raise ValueError('Account context does not match quote publication')
        view=copy.deepcopy({k:v for k,v in raw.items() if include_ai or k!='ai_export_snapshot'})
        for key in LISTS:
            if not isinstance(view.get(key,[]),list):raise ValueError('Invalid live decision/event array')
            view.setdefault(key,[])
        for key in MAPS:
            if key=='ai_export_snapshot' and not include_ai:continue
            if not isinstance(view.get(key,{}),dict):raise ValueError('Invalid live analysis mapping')
            view.setdefault(key,{})
        # Keep an absent opportunity list distinct from an observed empty list.
        view['opportunities_available'] = 'opportunities' in raw
        view.update(ready=True,stale=False,execution_enabled=False)
        view['live_status']={'fresh':True,'reason':'Completed cycle and quote are fresh',
            'age_seconds':max(0,age),'quote_age_seconds':max(0,quote_age),'max_scan_age_seconds':max_age}
        view['publication']={'source':'COMPLETED_WEB_SCANNER_CYCLE','scan_count':raw['scan_count'],
            'publication_id':raw.get('publication_id'),'account_identity_sha256':identity,'symbol':symbol,
            'last_scan_epoch':raw['last_scan_epoch'],'last_quote_epoch':raw['last_quote_epoch'],
            'max_scan_age_seconds':max_age}
        json.dumps(view,allow_nan=False)
        return view
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:
        reason=str(exc)[:160]
    # Never return stale quote/account/decision fields as usable values. Keep
    # diagnostics only; the stored snapshot itself is not mutated here.
    diag=raw.get('diag') if isinstance(raw,dict) else {}
    try:json.dumps(diag,allow_nan=False)
    except (ValueError,TypeError,OverflowError,RecursionError):diag={}
    view={'price':0.,'bid':0.,'ask':0.,'spread':0.,'change':0.,'change_pct':0.,
        'account':{},'account_identity_sha256':None,'symbol':'','timestamp':'',
        'connected':False,'ready':False,'stale':True,'execution_enabled':False,
        'scan_count':0,'last_scan_epoch':0.,'last_quote_epoch':0.,'timeframes_ready':0,
        'scan_duration_ms':0,'error':reason,'diag':copy.deepcopy(diag or {}),
        'publication':None,'live_status':{'fresh':False,'reason':reason,
            'age_seconds':age if age is not None and math.isfinite(age) else None,
            'quote_age_seconds':quote_age if quote_age is not None and math.isfinite(quote_age) else None}}
    view.update({key:[] for key in LISTS});view.update({key:{} for key in MAPS if include_ai or key!='ai_export_snapshot'})
    return view
