"""HTTP boundary regressions using real Flask requests and mocked mutations."""
import ast
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from flask import Flask, request, jsonify, g
from http_safety import same_origin, remote_write_allowed
from runtime_workers import RuntimeWorkers

ROOT=Path(__file__).resolve().parents[1]
from scope_builder import compile_production


class OriginAndTokenTests(unittest.TestCase):
    def test_malformed_ipv6_origin_fails_closed_without_exception(self):
        for origin in ('http://[::1','http://[not-ip]:5000'):
            with self.subTest(origin=origin):self.assertFalse(same_origin('localhost:5000',origin))

    def test_paths_queries_fragments_and_userinfo_refused(self):
        for tail in ('/','/path','?q=1','?','#x','#'):
            with self.subTest(tail=tail):self.assertFalse(same_origin('localhost:5000','http://localhost:5000'+tail))
        self.assertFalse(same_origin('user@localhost:5000','http://user@localhost:5000'))

    def test_control_whitespace_origin_and_host_refused(self):
        for value in ('\thttp://localhost:5000','http://localhost:5000\n','http://local\thost:5000'):
            with self.subTest(value=value):self.assertFalse(same_origin('localhost:5000',value))
        self.assertFalse(same_origin('localhost:5000\t',None))

    def test_invalid_origin_types_and_empty_origin_refused(self):
        for value in ('','null',[],1,False):
            with self.subTest(value=value):self.assertFalse(same_origin('localhost:5000',value))
        self.assertTrue(same_origin('localhost:5000',None))

    def test_scheme_is_part_of_origin(self):
        self.assertFalse(same_origin('localhost:5000','https://localhost:5000',scheme='http'))
        self.assertTrue(same_origin('localhost:5000','https://localhost:5000',scheme='https'))

    def test_default_ports_and_case_are_canonical(self):
        self.assertTrue(same_origin('LOCALHOST:80','http://localhost',scheme='http'))
        self.assertTrue(same_origin('example.test:443','https://EXAMPLE.test',scheme='https'))
        self.assertFalse(same_origin('localhost:5000','http://localhost',scheme='http'))
        self.assertFalse(same_origin('localhost:5000','http://localhost.evil:5000',scheme='http'))

    def test_bad_host_authorities_refused(self):
        for host in ('','localhost..','localhost:','localhost:99999','[::1]junk:5000','[::1','user@localhost:5000','localhost:5000/path'):
            with self.subTest(host=host):self.assertFalse(same_origin(host,None))

    def test_unicode_tokens_compare_without_server_exception(self):
        self.assertTrue(remote_write_allowed('192.0.2.1','café','café'))
        self.assertFalse(remote_write_allowed('192.0.2.1','café','cafe'))
        self.assertFalse(remote_write_allowed('192.0.2.1','token','café'))

    def test_invalid_token_types_fail_closed(self):
        for configured,supplied in ((None,'x'),('x',None),('x',b'x'),('x',1),('x','\ud800')):
            with self.subTest(types=(type(configured),type(supplied))):self.assertFalse(remote_write_allowed('192.0.2.1',configured,supplied))


class FlaskMutationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.clear=Mock(return_value={'deleted':True})
        self.workers=RuntimeWorkers(Mock(),lambda:None)
        self.app=Flask('http-boundary');self.app.config['MAX_CONTENT_LENGTH']=64*1024
        self.app.logger.disabled=True
        scope={'request':request,'jsonify':jsonify,'g':g,'os':os,
            'same_origin':same_origin,'remote_write_allowed':remote_write_allowed,
            'DB_AVAILABLE':True,'clear_research_data':self.clear,'runtime_workers':self.workers}
        tree=ast.parse((ROOT/'server.py').read_text())
        names={'protect_mutating_routes','api_db_clear','request_too_large','reserve_runtime_request','release_runtime_request'}
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        for node in nodes:node.decorator_list=[]
        exec(compile_production(nodes,ROOT/'server.py'),scope)
        self.app.before_request(scope['reserve_runtime_request']);self.app.teardown_request(scope['release_runtime_request'])
        self.app.before_request(scope['protect_mutating_routes'])
        self.app.add_url_rule('/api/db/clear',view_func=scope['api_db_clear'],methods=['POST'])
        self.app.register_error_handler(413,scope['request_too_large'])
        self.client=self.app.test_client()

    def post(self, body=b'{"confirm":"CLEAR"}', *, host='localhost:5000', origin=None, peer='127.0.0.1', token='', supplied='', scheme='http', mime='application/json'):
        headers={}
        if origin is not None:headers['Origin']=origin
        if supplied:headers['X-XAUUSD-Token']=supplied
        with patch.dict(os.environ,{'XAUUSD_API_TOKEN':token}):
            response=self.client.post('/api/db/clear',base_url=f'{scheme}://{host}',data=body,content_type=mime,headers=headers,environ_overrides={'REMOTE_ADDR':peer})
        self.assertEqual(self.workers._active,0)
        return response

    def test_loopback_arbitrary_host_no_longer_bypasses_token(self):
        response=self.post(host='attacker.example:5000',origin='http://attacker.example:5000')
        self.assertEqual(response.status_code,403);self.clear.assert_not_called()

    def test_loopback_arbitrary_host_without_origin_requires_token(self):
        self.assertEqual(self.post(host='attacker.example:5000').status_code,403);self.clear.assert_not_called()

    def test_local_dashboard_and_ipv6_loopback_are_compatible(self):
        self.assertEqual(self.post(origin='http://localhost:5000').status_code,200)
        self.assertEqual(self.post(host='[::1]:5000',origin='http://[::1]:5000',peer='::1').status_code,200)
        self.assertEqual(self.clear.call_count,2)

    def test_custom_host_with_valid_token_is_authorized(self):
        self.assertEqual(self.post(host='dashboard.example:5000',origin='http://dashboard.example:5000',token='secret',supplied='secret').status_code,200)
        self.clear.assert_called_once()

    def test_scheme_mismatch_forbidden_before_mutation(self):
        self.assertEqual(self.post(origin='https://localhost:5000').status_code,403);self.clear.assert_not_called()

    def test_malformed_origin_is_403_not_500(self):
        self.assertEqual(self.post(origin='http://[::1').status_code,403);self.clear.assert_not_called()

    def test_remote_unicode_token_response_is_controlled(self):
        self.assertEqual(self.post(peer='192.0.2.1',token='café',supplied='café').status_code,200)
        self.assertEqual(self.post(peer='192.0.2.1',token='secret',supplied='café').status_code,403)
        self.assertEqual(self.clear.call_count,1)

    def test_remote_missing_and_wrong_token_are_forbidden(self):
        for supplied in ('','bad'):
            with self.subTest(supplied=supplied):self.assertEqual(self.post(peer='192.0.2.1',token='secret',supplied=supplied).status_code,403)
        self.clear.assert_not_called()

    def test_duplicate_confirmation_never_deletes(self):
        self.assertEqual(self.post(b'{"confirm":"CANCEL","confirm":"CLEAR"}').status_code,400)
        self.clear.assert_not_called()

    def test_extra_confirmation_fields_never_delete(self):
        self.assertEqual(self.post(b'{"confirm":"CLEAR","extra":true}').status_code,400);self.clear.assert_not_called()

    def test_nonfinite_json_and_numeric_overflow_refused(self):
        for value in ('NaN','Infinity','-Infinity','1e999'):
            with self.subTest(value=value):self.assertEqual(self.post(('{"confirm":"CLEAR","extra":'+value+'}').encode()).status_code,400)
        self.clear.assert_not_called()

    def test_wrong_content_type_and_utf16_refused(self):
        self.assertEqual(self.post(mime='text/plain').status_code,400)
        self.assertEqual(self.post('{"confirm":"CLEAR"}'.encode('utf-16')).status_code,400)
        self.clear.assert_not_called()

    def test_nonobject_broken_and_unconfirmed_bodies_refused(self):
        for body in (b'[]',b'null',b'"CLEAR"',b'{}',b'{',b'{"confirm":true}',b'{"confirm":"clear"}'):
            with self.subTest(body=body):self.assertEqual(self.post(body).status_code,400)
        self.clear.assert_not_called()

    def test_oversize_body_has_json_413_without_mutation(self):
        response=self.post(b' '*(64*1024+1))
        self.assertEqual(response.status_code,413);self.assertFalse(response.get_json()['ok']);self.clear.assert_not_called()

    def test_success_and_mutation_failure_keep_request_accounting_balanced(self):
        self.assertEqual(self.post().status_code,200)
        self.clear.side_effect=OSError('fixture')
        self.assertEqual(self.post().status_code,500)
        self.assertTrue(self.workers.shutdown(0))
