"""Synthetic provenance/configuration regressions; no broker or account evidence."""
import contextlib
import hashlib
import inspect
import io
import json
import math
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import numpy as np
from build_info import configuration_fingerprint, provenance
from research_backtest import main
from walk_forward import run_walk_forward


class ProvenanceIntegrityTests(unittest.TestCase):
    def test_path_string_collision_refused(self):
        with self.assertRaises(ValueError):configuration_fingerprint({'path':Path('input.csv')})
        self.assertEqual(len(configuration_fingerprint({'path':'input.csv'})),64)

    def test_decimal_and_temporal_stringification_refused(self):
        for value in (Decimal('1.2'),datetime.now(timezone.utc),set([1]),object()):
            with self.subTest(kind=type(value)),self.assertRaises(ValueError):configuration_fingerprint({'v':value})

    def test_tuple_list_collision_refused(self):
        with self.assertRaises(ValueError):configuration_fingerprint({'v':(1,2)})
        configuration_fingerprint({'v':[1,2]})

    def test_nonstring_keys_refused(self):
        for key in (1,None,True,1.5):
            with self.subTest(key=key),self.assertRaises(ValueError):configuration_fingerprint({key:'value'})

    def test_nested_nonstring_keys_refused(self):
        with self.assertRaises(ValueError):configuration_fingerprint({'v':[{1:'x'}]})

    def test_nonfinite_configuration_refused(self):
        for value in (math.nan,math.inf,-math.inf):
            with self.subTest(value=value),self.assertRaises(ValueError):configuration_fingerprint({'v':[{'x':value}]})

    def test_top_level_requires_mapping(self):
        for value in (None,[],1,'config'):
            with self.subTest(value=value),self.assertRaises(ValueError):configuration_fingerprint(value)

    def test_native_json_hash_is_historically_compatible(self):
        value={'z':[None,True,False,3,1.2,'غیر ASCII'],'a':{'x':0.0}}
        expected=hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(configuration_fingerprint(value),expected)
        self.assertEqual(configuration_fingerprint(value),configuration_fingerprint(dict(reversed(list(value.items())))))

    def test_json_scalar_types_remain_distinguishable(self):
        hashes=[configuration_fingerprint({'v':v}) for v in (True,1,1.0,'1',None)]
        self.assertEqual(len(set(hashes)),len(hashes))

    def test_core_lineage_overrides_refused(self):
        for key in ('build_version','generated_utc','configuration_sha256','runtime'):
            with self.subTest(key=key),self.assertRaises(ValueError):provenance({},**{key:'forged'})

    def test_input_configuration_mutation_cannot_stale_hash(self):
        cfg={'frames':['M5'],'nested':{'threshold':72}}
        packet=provenance(cfg);cfg['frames'].append('H1');cfg['nested']['threshold']=90
        self.assertEqual(packet['configuration'],{'frames':['M5'],'nested':{'threshold':72}})
        self.assertEqual(packet['configuration_sha256'],configuration_fingerprint(packet['configuration']))

    def test_source_context_detached(self):
        source={'frames':[{'hash':'original'}]};packet=provenance({},source=source)
        source['frames'][0]['hash']='replaced'
        self.assertEqual(packet['source']['frames'][0]['hash'],'original')

    def test_context_nonfinite_refused(self):
        for value in (math.nan,math.inf,-math.inf):
            with self.subTest(value=value),self.assertRaises(ValueError):provenance({},source={'x':value})

    def test_context_nonjson_refused(self):
        with self.assertRaises(ValueError):provenance({},source={'path':Path('source.csv')})

    def test_cycle_configuration_and_context_refused(self):
        value={};value['self']=value
        for action in (lambda:configuration_fingerprint(value),lambda:provenance({},source=value)):
            with self.assertRaises(ValueError):action()

    def test_shared_acyclic_values_are_copied(self):
        shared=[{'n':1}];packet=provenance({'a':shared,'b':shared})
        self.assertEqual(packet['configuration']['a'],packet['configuration']['b'])
        self.assertIsNot(packet['configuration']['a'],packet['configuration']['b'])

    def test_numpy_and_native_subclasses_require_explicit_normalization(self):
        class CustomInt(int):pass
        for value in (np.int64(1),np.float64(1),np.bool_(True),CustomInt(1)):
            with self.subTest(kind=type(value)),self.assertRaises(ValueError):configuration_fingerprint({'v':value})

    def test_deep_nesting_fails_cleanly(self):
        value={};current=value
        for _ in range(2000):current['nested']={};current=current['nested']
        with self.assertRaises(ValueError):configuration_fingerprint(value)


class ResearchRunControlsTests(unittest.TestCase):
    def cli(self, extra=()):
        with tempfile.TemporaryDirectory() as folder:
            csv=Path(folder)/'input.csv';out=Path(folder)/'result.json'
            csv.write_text('time,Open,High,Low,Close\n2025-01-01T00:00:00Z,100,101,99,100\n')
            with patch('sys.argv',['research_backtest',str(csv),'--output',str(out),*extra]),patch('research_backtest.run_walk_forward',return_value=[]) as run,contextlib.redirect_stdout(io.StringIO()):
                main()
            return json.loads(out.read_text())['provenance'],run.call_args

    def test_experimental_and_base_timeframe_controls_hashed(self):
        base,_=self.cli();experimental,_=self.cli(['--include-experimental']);m5,_=self.cli(['--timeframe','M5'])
        self.assertNotEqual(base['configuration_sha256'],experimental['configuration_sha256'])
        self.assertNotEqual(base['configuration_sha256'],m5['configuration_sha256'])
        self.assertTrue(experimental['configuration']['research_controls']['include_experimental'])

    def test_walk_forward_train_validation_trials_change_hash(self):
        base,_=self.cli(['--walk-forward'])
        for extra in (['--train-bars','6000'],['--test-bars','2000'],['--min-selection-trades','30'],['--selection-validation-fraction','.4'],['--declared-trials','5']):
            with self.subTest(extra=extra):
                variant,_=self.cli(['--walk-forward',*extra])
                self.assertNotEqual(base['configuration_sha256'],variant['configuration_sha256'])

    def test_recorded_walk_controls_are_forwarded_unchanged(self):
        packet,call=self.cli(['--walk-forward','--declared-trials','5'])
        controls=packet['configuration']['research_controls']['walk_forward_parameters']
        self.assertEqual(call.kwargs,controls)
        parameters=inspect.signature(run_walk_forward).parameters
        for key in ('confidence_candidates','familywise_alpha','min_calibrated_probability'):
            expected=parameters[key].default
            self.assertEqual(controls[key],list(expected) if isinstance(expected,tuple) else expected)

    def test_inactive_fold_controls_do_not_change_single_run_hash(self):
        base,_=self.cli();variant,_=self.cli(['--train-bars','6000'])
        self.assertEqual(base['configuration_sha256'],variant['configuration_sha256'])
        self.assertIsNone(base['configuration']['research_controls']['walk_forward_parameters'])
