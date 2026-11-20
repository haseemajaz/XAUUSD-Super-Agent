"""Synthetic tests of the legacy currency and Tk freshness presentation."""
import importlib.util
import io
import math
import re
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from account_display import account_display

ROOT = Path(__file__).resolve().parents[1]

def packet(**kwargs):
    return dict({'equity':10020.125,'profit':-20.25,'free_margin':9000.,'currency':'EUR','server':'Demo-Server','leverage':100}, **kwargs)

def load_gui():
    spec=importlib.util.spec_from_file_location('gui_legacy_test',ROOT/'gui_dashboard.py')
    m=importlib.util.module_from_spec(spec)
    tk=MagicMock(); tk.TclError=RuntimeError
    with patch.dict(sys.modules,{'tkinter':tk}): spec.loader.exec_module(m)
    return m

def make_gui():
    m=load_gui(); d=m.GUIDashboard()
    for name in ('lbl_acc','lbl_price','lbl_spread','lbl_time','lbl_scans','lbl_uptime','lbl_status','lbl_logfile'):
        setattr(d,name,MagicMock())
    for name in ('_refresh_bias','_refresh_signals','_refresh_guidance','_refresh_history','_schedule_refresh'):
        setattr(d,name,MagicMock())
    return m,d

def tick(seconds=0):
    return {'mid':2700., 'spread':0.25, 'time':datetime.now(timezone.utc)+timedelta(seconds=seconds)}

class FormatTests(unittest.TestCase):
    def test_actual_currency_never_converted(self):
        for c in ['USD','EUR','JPY','USCent','eur']:
            with self.subTest(currency=c):
                v=account_display(packet(currency=c)); self.assertEqual(v['currency'],c); self.assertEqual(v['equity'],'10,020.125'); self.assertEqual(v['profit'],'-20.25');self.assertEqual(v['free_margin'],'9,000.00')
    def test_missing_or_malformed_currency_is_unavailable(self):
        for c in [None,'','<script>','USD EUR','x'*17,'\x1b[31mUSD',42,{}]:
            with self.subTest(currency=c): self.assertEqual(account_display(packet(currency=c))['currency'],'unavailable')
    def test_invalid_required_amounts_never_become_zero(self):
        for field in ['equity','profit','free_margin']:
            for bad in [None,'100',True,float('nan'),float('inf'),-float('inf')]:
                with self.subTest(field=field,bad=bad):self.assertIsNone(account_display(packet(**{field:bad})))
        self.assertIsNone(account_display(None));self.assertIsNone(account_display({}))
    def test_zero_negative_and_extremes(self):
        v=account_display(packet(equity=-2.,profit=-0.,free_margin=0.));self.assertEqual((v['equity'],v['profit'],v['free_margin']),('-2.00','0.00','0.00'))
        v=account_display(packet(equity=1e-12,profit=1e-12,free_margin=1e16));self.assertEqual((v['equity'],v['profit'],v['free_margin']),('1.000000e-12','+1.000000e-12','1.000000e+16'))
        self.assertEqual(account_display(packet(equity=1e-8))['equity'],'0.00000001')
    def test_control_characters_and_long_server_are_sanitized(self):
        v=account_display(packet(server='Broker\x1b[31m\n'+'x'*40,leverage=True));self.assertNotIn('\x1b',v['server']);self.assertNotIn('\n',v['server']);self.assertLessEqual(len(v['server']),24);self.assertEqual(v['leverage'],'unavailable')
    def test_does_not_mutate_input(self):
        p=packet(currency=' EUR ');before=p.copy();account_display(p);self.assertEqual(p,before)

class TkSafetyTests(unittest.TestCase):
    def test_currency_display_and_missing_values(self):
        _,d=make_gui();d._refresh_account(packet());v=d.lbl_acc.config.call_args.kwargs['text'];self.assertIn('currency: EUR',v);self.assertIn('Equity: 10,020.125',v);self.assertIn('P&L: -20.25',v);self.assertNotIn('$',v)
        d._refresh_account(packet(currency=None));self.assertIn('currency: unavailable',d.lbl_acc.config.call_args.kwargs['text'])
        d._refresh_account(packet(equity=None));self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
    def test_fresh_then_stale_hides_quote_and_account_and_recovers(self):
        _,d=make_gui();d.update(tick(),{},packet());d._refresh();self.assertIn('currency: EUR',d.lbl_acc.config.call_args.kwargs['text']);self.assertEqual(d.lbl_price.config.call_args.kwargs['text'],'$2,700.00')
        d.update(tick(-300),{},packet());d._refresh();self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable');self.assertEqual(d.lbl_price.config.call_args.kwargs['text'],'$-.--');self.assertIn('UNAVAILABLE',d.lbl_status.config.call_args.kwargs['text'])
        d.update(tick(),{},packet(currency='GBP'));d._refresh();self.assertIn('currency: GBP',d.lbl_acc.config.call_args.kwargs['text'])
    def test_expiry_without_new_scan_clears_visible_snapshot(self):
        m,d=make_gui();d.update(tick(),{},packet());d._refresh()
        with patch.object(m,'require_fresh_tick',side_effect=ValueError('stale')):d._refresh()
        self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
        self.assertEqual(d.lbl_price.config.call_args.kwargs['text'],'$-.--')
        self.assertIn('UNAVAILABLE',d.lbl_status.config.call_args.kwargs['text'])
    def test_future_or_missing_timestamp_hides_account(self):
        for t in [tick(300),{'mid':2700.,'spread':.25},{}]:
            with self.subTest(tick=t):
                _,d=make_gui();d.update(t,{},packet());d._refresh();self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable');self.assertEqual(d.lbl_price.config.call_args.kwargs['text'],'$-.--')
    def test_missing_tick_hides_scan_and_account_instead_of_reusing_them(self):
        _,d=make_gui();d.update(tick(),{},packet());d._refresh()
        d.update(None,{'M5':[]},packet());d._refresh()
        d._refresh_signals.assert_called_with({})
        d._refresh_guidance.assert_called_with({}, {})
        self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
        self.assertEqual(d.lbl_price.config.call_args.kwargs['text'],'$-.--')
    def test_malformed_outer_snapshot_containers_fail_closed(self):
        _,d=make_gui();d.update(tick(),{},packet());d._refresh()
        d.update(None,None,packet(),42);d._refresh()
        self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
        d._refresh_signals.assert_called_with({})
        d._refresh_guidance.assert_called_with({}, {})
    def test_empty_and_omitted_account_replace_previous_observation(self):
        _,d=make_gui();d.update(tick(),{},packet());d.update(tick(),{},{});d._refresh();self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
        d.update(tick(),{},packet());d.update(tick(),{});d._refresh();self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
    def test_account_is_copied_and_invalidation_clears(self):
        _,d=make_gui();p=packet();d.update(tick(),{},p);p['equity']=999.;self.assertEqual(d._account['equity'],10020.125);d.invalidate('offline');d._refresh();self.assertEqual(d.lbl_acc.config.call_args.kwargs['text'],'Account observation unavailable')
    def test_unchanging_price_change_is_not_fabricated(self):
        text=(ROOT/'gui_dashboard.py').read_text();self.assertIn('text="Change unavailable"',text);self.assertNotIn('text="+0.00 (0.00%)"',text)

class ConsoleTests(unittest.TestCase):
    def test_real_render_prints_currency_and_not_dollars_for_account(self):
        spec=importlib.util.spec_from_file_location('dashboard',ROOT/'archive/legacy/dashboard.py')
        dashboard=importlib.util.module_from_spec(spec);spec.loader.exec_module(dashboard)
        d=dashboard.TerminalDashboard();d.account=packet();out=io.StringIO()
        with patch.object(dashboard,'clr'),redirect_stdout(out):d.render(tick(),{})
        text=re.sub(r'\x1b\[[0-9;]*m','',out.getvalue());self.assertIn('Account currency: EUR',text);self.assertIn('Eq: 10,020.125',text);self.assertIn('P&L: -20.25',text);self.assertNotIn('Eq: $',text);self.assertIn('Caller-supplied snapshot',text)
    def test_real_render_rejects_invalid_account_values(self):
        spec=importlib.util.spec_from_file_location('dashboard',ROOT/'archive/legacy/dashboard.py')
        dashboard=importlib.util.module_from_spec(spec);spec.loader.exec_module(dashboard)
        d=dashboard.TerminalDashboard();d.account=packet(equity=None);out=io.StringIO()
        with patch.object(dashboard,'clr'),redirect_stdout(out):d.render(tick(),{})
        self.assertIn('Account observation unavailable',out.getvalue())

if __name__=='__main__': unittest.main()
