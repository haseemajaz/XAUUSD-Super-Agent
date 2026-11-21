"""Exec-scope harness for production server/scanner functions
(v2.5.139, T5 consolidation tranche).

Extracted verbatim from test_v2517_startup_hotfix, which re-exports
the names: several suites import `node_from`/`run_nodes` through that
module, and one suite patches `test_v2517_startup_hotfix.run_nodes`
and relies on importers resolving the name through the module at call
time — the re-export preserves exactly that behaviour.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def node_from(filename, predicate):
    return next(n for n in ast.walk(ast.parse((ROOT / filename).read_text())) if predicate(n))


def run_nodes(nodes, scope, filename=None):
    # v2.5.139 (T6): when the caller knows which production file the
    # nodes came from, compile under that file's real path so coverage
    # attributes the execution correctly (see scope_builder).
    from scope_builder import compile_production, merge_scope
    if filename is None:
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(ROOT), 'exec'), merge_scope(scope))
    else:
        exec(compile_production(nodes, ROOT / filename), merge_scope(scope))
