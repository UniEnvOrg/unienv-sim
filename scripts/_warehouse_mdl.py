"""Strict data-only subset of the Warehouse-01 material syntax. No MDL evaluator."""
import math
import re

from pxr import Sdf

_NUMBER = r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
_TOKEN = re.compile(rf'{_NUMBER}|[a-zA-Z_]\w*|"[^"\\\n\r]*"|::|[(),:;*=]|\S', re.ASCII)
_IMPORTS = {'::tex::gamma_mode', '::state::normal', '::base::mono_mode'}


def parse_wrapper(text, name):
    """Parse a single named export with literal OmniPBR inputs or fail closed."""
    tokens = iter(_TOKEN.findall(text))
    token = next(tokens, None)

    def take(expected=None):
        nonlocal token
        if token is None or (expected is not None and token != expected):
            raise ValueError(f'mdl-wrapper: expected {expected!r} in {name}')
        current = token
        token = next(tokens, None)
        return current

    def number():
        literal = take()
        if not re.fullmatch(_NUMBER, literal) or not math.isfinite(value := float(literal)):
            raise ValueError('mdl-wrapper: expected finite number')
        return value

    def constant():
        if token in ('true', 'false'):
            return take() == 'true'
        if token in ('color', 'float2', 'float3'):
            size = 2 if take() == 'float2' else 3
            take('(')
            values = [number()]
            while token == ',':
                take(',')
                values.append(number())
            take(')')
            if len(values) not in (1, size):
                raise ValueError('mdl-wrapper: invalid vector')
            return tuple(values * size if len(values) == 1 else values)
        if token == 'texture_2d':
            take()
            take('(')
            if token == ')':
                take(')')
                return Sdf.AssetPath()
            path = take()
            if not re.fullmatch(r'"[a-zA-Z0-9_./ <>-]+"', path):
                raise ValueError('mdl-wrapper: invalid texture literal')
            if token == ',':
                for symbol in [',', '::', 'tex', '::']:
                    take(symbol)
                if take() not in ('gamma_srgb', 'gamma_linear', 'gamma_default'):
                    raise ValueError('mdl-wrapper: unknown gamma')
            take(')')
            return Sdf.AssetPath(path[1:-1])
        if token == '::':
            for symbol in ['::', 'base', '::', 'mono_average']:
                take(symbol)
            return '::base::mono_average'
        return number()

    if token == 'mdl':
        take()
        number()
        take(';')
    while token in ('using', 'import'):
        if take() == 'using':
            for symbol in ['::', 'OmniPBR', 'import', 'OmniPBR']:
                take(symbol)
        elif ''.join(take() for _ in range(4)) not in _IMPORTS:
            raise ValueError('mdl-wrapper: unexpected import')
        take(';')
    for symbol in ['export', 'material', name, '(', '*', ')', '=']:
        take(symbol)
    if token == '::':
        take()
    take('OmniPBR')
    take('(')
    inputs = {}
    while True:
        key = take()
        if not key.isidentifier() or key in inputs:
            raise ValueError('mdl-wrapper: invalid or repeated argument')
        take(':')
        inputs[key] = constant()
        if token != ',':
            break
        take(',')
    take(')')
    take(';')
    if token is not None:
        raise ValueError('mdl-wrapper: multiple exports or trailing tokens')
    return inputs
