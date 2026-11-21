"""Shared exec-scope builder for the AST exec-harness tests (v2.5.137).

Many regression tests exec individual function bodies from server.py /
scanner.py / scan_engine.py in hand-built scopes. When production code
started using `logging` (Step 4), every such scope needed the logger
names or the exec'd body failed with NameError. base_scope() centralises
those names: scopes start from base_scope() and add their fixtures, so
the next production rename is a one-file change here.
"""
import logging

_SERVER_LOG = logging.getLogger("xauusd.server")
_SCANNER_LOG = logging.getLogger("xauusd.scanner")


def base_scope(**overrides):
    """A scope with the logging names production modules use.

    `log` matches server.py's module logger name; `logger` is provided
    for modules that use that spelling. Caller fixtures win.
    """
    scope = {
        "logging": logging,
        "log": _SERVER_LOG,
        "logger": _SERVER_LOG,
        "scanner_log": _SCANNER_LOG,
    }
    scope.update(overrides)
    return scope


def merge_scope(scope):
    """Fill any missing base names into scope IN PLACE and return it.

    In-place matters: exec'd function definitions must land in the same
    dict the caller inspects afterwards.
    """
    for key, value in base_scope().items():
        scope.setdefault(key, value)
    return scope


def compile_production(nodes, production_path):
    """Compile AST nodes extracted from a production module under that
    module's real filename (v2.5.139, T6).

    The exec harnesses used to compile under pseudo filenames
    ('<server-functions>', '<real-routes>', ...), so coverage.py
    attributed the executed production lines to the pseudo-file and
    server.py's measured coverage was an artefact of the harness
    layout. AST nodes keep their original line numbers, so compiling
    under the production path attributes execution to the file that
    actually ran — making the coverage figure a true measure.
    """
    import ast

    if isinstance(nodes, ast.Module):
        tree = nodes
    else:
        tree = ast.Module(body=list(nodes), type_ignores=[])
    ast.fix_missing_locations(tree)
    return compile(tree, str(production_path), "exec")
