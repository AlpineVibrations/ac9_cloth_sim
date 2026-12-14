# SPDX-License-Identifier: GPL-3.0-or-later
"""Product messages keep their source and data until the final display boundary.

User names and external errors are raw arguments, never dictionary keys. The saved
record owns full/brief/snapshot together; drawing never edits saved data.
"""
from dataclasses import dataclass
import json
import re
import numbers
import math

from . import i18n


@dataclass(frozen=True)
class Message:
    node: dict

    def __str__(self):
        return render(self)

    def __bool__(self):
        return _has_content(self.node)

    def __add__(self, other):
        return concat(self, other)

    def __radd__(self, other):
        return concat(other, self)


def raw(value):
    return Message({'raw': str(value)})


def _arg(value):
    if isinstance(value, Message):
        return value.node
    if isinstance(value, BaseException):
        return exception_message(value).node
    if value is None or isinstance(value, (str, bool, int)):
        return {'value': value}
    if isinstance(value, numbers.Integral):
        return {'value': int(value)}
    if isinstance(value, numbers.Real):
        number = float(value)
        return {'value': number} if math.isfinite(number) else {'nonfinite': str(number)}
    # numpy scalars, paths and exceptions become display data, not product keys.
    return {'value': str(value)}


def message(key, *args):
    if isinstance(key, Message) and not args:
        return key
    if not isinstance(key, str):
        raise TypeError('A product message key must be a string')
    return Message({'key': str(key), 'args': [_arg(a) for a in args]})


def concat(*parts):
    nodes = []
    def extend(node):
        if set(node) == {'parts'}:
            for part in node['parts']:
                extend(part)
        else:
            nodes.append(node)
    for part in parts:
        extend(part.node if isinstance(part, Message) else raw(part).node)
    return Message({'parts': nodes})


def _has_content(node):
    if 'saved' in node:
        return bool(node['snapshot']) or _has_content(node['saved'])
    if 'parts' in node:
        return any(_has_content(part) for part in node['parts'])
    return bool(node.get('raw', node.get('key', node.get('value'))))


def join(separator, parts):
    parts = list(parts)
    if not any(isinstance(p, Message) for p in parts):
        return separator.join(parts)
    out = []
    for part in parts:
        if out:
            out.append(raw(separator))
        out.append(part)
    return concat(*out)


def _valid(node, depth=0):
    if depth > 24 or not isinstance(node, dict):
        return False
    if set(node) == {'raw'}:
        return isinstance(node['raw'], str)
    if set(node) == {'nonfinite'}:
        return node['nonfinite'] in ('nan', 'inf', '-inf')
    if set(node) == {'saved', 'snapshot'}:
        return isinstance(node['snapshot'],str) and _valid(node['saved'],depth+1)
    if set(node) == {'value'}:
        return (node['value'] is None or isinstance(node['value'], (str, bool, int))
                or isinstance(node['value'], float) and math.isfinite(node['value']))
    if set(node) == {'key', 'args'}:
        return (isinstance(node['key'], str) and isinstance(node['args'], list)
                and all(_valid(a, depth + 1) for a in node['args']))
    return (set(node) == {'parts'} and isinstance(node['parts'], list)
            and all(_valid(a, depth + 1) for a in node['parts']))


def _render(node, report):
    if 'saved' in node:
        if _japanese_enabled(report):
            return node['snapshot']
        return _render(node['saved'],report)
    if 'nonfinite' in node:
        return float(node['nonfinite'])
    if 'raw' in node:
        return node['raw']
    if 'value' in node:
        return node['value']
    if 'parts' in node:
        return ''.join(str(_render(a, report)) for a in node['parts'])
    return (i18n.rpt if report else i18n.tx)(node['key'], *[_render(a, report) for a in node['args']])


def render(value, *, report=False):
    return str(_render(value.node, report)) if isinstance(value, Message) else str(value)


def legacy(value):
    """Only known legacy product text. Never reverse-match arbitrary dictionary templates."""
    value = str(value)
    known = (
        'Use Back to Adjusted Shape or Back to Placed Shape before moving this saved shape',
        'Preparing Newton', 'Preparing the garment...', 'stopping...',
        'Waiting for the previous Newton process to end', 'stopped before the solver started',
        'Back to adjusted shape: the next Simulate run dresses from the adjusted shapes',
    )
    for key in known:
        if value in (key, i18n.JA.get(key)):
            return message(key)
    # Explicit typed migration for the known frame-cleanup status in old .blend files.
    for pattern in (r'frames deleted \((\d+) files\), the shape shown kept',
                    r'フレームを削除しました（(\d+) ファイル）。表示中の形は残っています'):
        match = re.fullmatch(pattern, value)
        if match:
            return message('frames deleted ({0} files), the shape shown kept', int(match[1]))
    return raw(value)


def product_text(value):
    """An untyped value is data, even when a user name equals a dictionary key."""
    return raw(value)


def _fallback(value):
    if not isinstance(value, Message):
        return str(value)
    node = value.node
    if 'saved' in node:
        return node['snapshot']
    if 'parts' in node:
        return ''.join(_fallback(Message(part)) for part in node['parts'])
    if 'key' in node:
        args = [_fallback(Message(arg)) for arg in node.get('args', [])]
        try:
            return node['key'].format(*args)
        except (ValueError, TypeError, IndexError, KeyError):
            return node['key'] + (' [' + ', '.join(args) + ']' if args else '')
    return str(node.get('raw', node.get('nonfinite', node.get('value', ''))))


def set_status(props, full, *, brief=None):
    full = full if isinstance(full, Message) else legacy(full)
    brief = brief if isinstance(brief, Message) or brief is None else legacy(brief)
    try:
        snapshot = render(full)
        short = render(brief) if brief is not None else ''
    except (TypeError, ValueError, IndexError, KeyError, RecursionError):
        snapshot = _fallback(full)
        short = _fallback(brief) if brief is not None else ''
        full, brief = raw(snapshot), raw(short) if brief is not None else None
    record = {'version': 1, 'full': full.node, 'brief': brief.node if brief is not None else None,
              'snapshot': snapshot, 'short_snapshot': short}
    try:
        encoded = json.dumps(record, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        record.update(full=raw(snapshot).node, brief=raw(short).node if brief is not None else None)
        encoded = json.dumps(record, ensure_ascii=False, allow_nan=False)
    # The record is published last, so a partial write cannot adopt old metadata.
    props.dress_status_record = ''
    props.dress_status = snapshot
    props.dress_status_brief = short
    props.dress_status_brief_of = snapshot if brief is not None else ''
    props.dress_status_record = encoded


def _record(props):
    try:
        record = json.loads(props.dress_status_record)
        if (not isinstance(record, dict)
                or set(record) != {'version', 'full', 'brief', 'snapshot', 'short_snapshot'}
                or record.get('version') != 1
                or not isinstance(record.get('snapshot'), str) or not isinstance(record.get('short_snapshot'), str)
                or record.get('snapshot') != props.dress_status
                or record.get('short_snapshot') != props.dress_status_brief
                or not _valid(record.get('full'))
                or record.get('brief') is not None and not _valid(record['brief'])
                or props.dress_status_brief_of != (record['snapshot'] if record['brief'] is not None else '')):
            return None
        return record
    except (AttributeError, ValueError, TypeError, RecursionError):
        return None


def status(props, *, brief=False):
    record = _record(props)
    if record is not None:
        node = record['brief'] if brief else record['full']
        try:
            snapshot=record['short_snapshot'] if brief else record['snapshot']
            return render(_saved_message(node,snapshot)) if node is not None else None
        except (TypeError, ValueError, KeyError, IndexError, RecursionError):
            return props.dress_status_brief if brief else props.dress_status
    value = props.dress_status
    if brief:
        value = props.dress_status_brief if value and props.dress_status_brief_of == value else ''
    return render(legacy(value)) if value else (None if brief else '')


def current_message(props):
    record = _record(props)
    return _saved_message(record['full'],record['snapshot']) if record is not None else legacy(props.dress_status)


def append_status(props, part):
    set_status(props, concat(current_message(props), part))


def _japanese_enabled(report):
    if i18n.bpy is None or i18n._bt is None:
        return False
    view = i18n.bpy.context.preferences.view
    return (view.use_translate_reports if report else view.use_translate_interface) and i18n._bt.locale.startswith('ja')


def _saved_message(node,snapshot):
    # Keep the fallback until the final exit chooses interface/report flags.
    # Existing protected fragments need no additional wrapper on each append.
    def missing(part):
        if 'saved' in part:
            return False
        return ('key' in part and part['key'] not in i18n.JA and part['key'] not in i18n.JA_CTX
                or any(missing(a) for a in part.get('args', part.get('parts', []))))
    return Message({'saved':node,'snapshot':snapshot}) if missing(node) else Message(node)


def capture_status(props):
    return {name: getattr(props, name) for name in
            ('dress_status', 'dress_status_brief', 'dress_status_brief_of', 'dress_status_record')}


def restore_status(props, record):
    for name, value in record.items():
        setattr(props, name, value)


class MessageError(ValueError):
    def __init__(self, key, *args):
        self.message = message(key, *args)
        super().__init__(render(self.message))


def exception_message(exc):
    if isinstance(exc, MessageError):
        return exc.message
    if isinstance(getattr(exc, 'product_message', None), Message):
        return exc.product_message
    return raw(exc)


def blender_error_text(exc):
    """An operator report returning through bpy.ops is already display text."""
    text = str(exc)
    lines = [line for line in text.strip().splitlines() if line.strip()]
    text = lines[-1] if lines else text
    return text.removeprefix('Error: ')


def error(error_type, key, *args):
    """Keep the existing exception class and its normal str/args contract."""
    product = message(key, *args)
    exc = error_type(render(product))
    exc.product_message = product
    return exc
