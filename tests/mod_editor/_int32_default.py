"""Counts like NumPy 1.26 on Windows, where the default whole number of an array has 32 bits, not 64.

``install(root)`` goes first in a fresh process. Modules below ``root`` that are imported afterwards get their array
calls without a dtype (cumsum, sum, arange, array, astype(int) and so on) answered in 32 bits, which wraps as there."""
import ast, builtins, importlib.machinery, os, sys


def install(root):
    ROOT = os.path.realpath(root) + os.sep
    CALLS = {'sum', 'cumsum', 'prod', 'cumprod', 'arange', 'array', 'asarray', 'full', 'indices', 'fromiter', 'asanyarray', 'stack', 'concatenate', 'trace'}
    class Fix(ast.NodeTransformer):
        def visit_Call(self, n):
            self.generic_visit(n)
            for k in n.keywords:
                if k.arg == 'dtype' and isinstance(k.value, ast.Name) and k.value.id == 'int': k.value = ast.Name('__wi_int', ast.Load())
            if isinstance(n.func, ast.Attribute):
                a = n.func.attr
                if a == 'astype' and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id == 'int': n.args[0] = ast.Name('__wi_int', ast.Load())
                if a in CALLS or a in ('zeros', 'ones', 'empty', 'randint', 'integers'):
                    return ast.copy_location(ast.Call(ast.Name('__wi_call', ast.Load()), [n.func.value, ast.Constant(a), *n.args], n.keywords), n)
            return n
        def visit_Subscript(self, n):
            self.generic_visit(n)
            if isinstance(n.value, ast.Attribute) and n.value.attr in ('mgrid', 'ogrid', 'r_') and isinstance(n.ctx, ast.Load):
                return ast.copy_location(ast.Call(ast.Name('__wi_small', ast.Load()), [n], []), n)
            return n
    def small(r, like=None):
        np = sys.modules['numpy']
        if isinstance(r, list): return [small(x) for x in r]
        if isinstance(r, (np.ndarray, np.int64)) and r.dtype == np.int64:
            return r.astype(np.int32)                                                     # wraps like the real thing
        if isinstance(r, (np.ndarray, np.uint64)) and r.dtype == np.uint64: return r.astype(np.uint32)
        return r
    def has64(x, np):
        if isinstance(x, (np.ndarray, np.generic)): return x.dtype.kind in 'iu' and x.dtype.itemsize == 8
        if isinstance(x, (list, tuple)): return any(has64(y, np) for y in x[:64]) or any(isinstance(y, int) and not -2**31 <= y < 2**31 for y in x)
        return isinstance(x, int) and not -2**31 <= x < 2**31
    def call(obj, name, *a, **k):
        r = getattr(obj, name)(*a, **k); np = sys.modules.get('numpy')
        if np is None or not isinstance(r, (np.ndarray, np.generic)) or r.dtype not in (np.int64, np.uint64): return r
        if k.get('dtype') is not None or (name == 'astype'): return r
        mod = obj is np
        if name in ('sum', 'cumsum', 'prod', 'cumprod', 'trace'):
            x = a[0] if mod and a else obj
            if any(isinstance(y, (type, np.dtype)) for y in a[1:]): return r
            if isinstance(x, (np.ndarray, np.generic)): return r if x.dtype.itemsize == 8 and x.dtype.kind in 'iu' else small(r)
            return r if has64(x, np) else small(r)
        if not mod: return r
        if name in ('array', 'asarray', 'asanyarray', 'stack', 'concatenate', 'arange', 'full', 'fromiter'):
            if any(isinstance(y, (type, np.dtype)) for y in a[1:]) or any(has64(y, np) for y in a) or not a: return r
            if hasattr(a[0], '__array_interface__') or (name in ('array', 'asarray') and isinstance(a[0], memoryview)): return r
            return r if name != 'arange' and r.size and not (-2**31 <= int(r.min()) and int(r.max()) < 2**31) else small(r)
        return small(r) if name == 'indices' else r
    builtins.__wi_call, builtins.__wi_small = call, small
    class Int32:                                                                          # numpy is not imported yet
        def __getattr__(self, k): return getattr(sys.modules['numpy'].int32, k)
        @property
        def dtype(self): import numpy; return numpy.dtype('int32')
    builtins.__wi_int = Int32()
    def build(data, path):
        t = ast.parse(data, path); t = ast.fix_missing_locations(Fix().visit(t)); return compile(t, path, 'exec', dont_inherit=True)
    builtins.__wi_build = build
    old = importlib.machinery.SourceFileLoader.source_to_code
    def source_to_code(self, data, path, **k):
        p = os.path.realpath(os.fspath(path)) if isinstance(path, (str, bytes, os.PathLike)) else ''
        if str(p).startswith(ROOT) and (b'numpy' in bytes(data) if not isinstance(data, str) else 'numpy' in data): return build(data, path)
        return old(self, data, path, **k)
    importlib.machinery.SourceFileLoader.source_to_code = source_to_code
    importlib.machinery.SourceFileLoader.get_code = lambda self, name: self.source_to_code(self.get_data(self.get_filename(name)), self.get_filename(name))   # never a .pyc
