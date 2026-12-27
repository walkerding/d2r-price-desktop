"""Shared, objective equipment capabilities; None means not independently known."""
from pathlib import Path
import json
import sys

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
DATA = json.loads((ROOT / 'data/d2core_base_names_v1.json').read_text(encoding='utf-8'))
ROWS = {r['code']: r for r in DATA['items']}
NO_SOCKET_TYPES = frozenset('taxe tkni jave ajav glov boot belt ring amul'.split())
NO_SOCKET_SLOTS = frozenset({'ring', 'amulet', 'gloves', 'boots', 'belt'})
NO_ETH_TYPES = frozenset({'bow', 'abow', 'xbow'})
# Classic game's affix limits. The base maximum can only reduce them.
# Preserve rare ethereal upgrades; do not extrapolate a white lock to rare quality.
QUALITY_CAP = {'blue': 4, 'yellow': 2, 'crafted': 2}

def base_type(code):
    return (ROWS.get(code) or {}).get('item_type', '')

def socket_cap(code='', quality='', slot=''):
    if slot in NO_SOCKET_SLOTS or base_type(code) in NO_SOCKET_TYPES:
        return 0
    value = (ROWS.get(code) or {}).get('max_sockets')
    maximum = QUALITY_CAP.get(quality)
    if not isinstance(value, int):
        return maximum
    return min(value, maximum) if maximum is not None else value

def union_socket_cap(codes, quality='', slot=''):
    if slot in NO_SOCKET_SLOTS:
        return 0
    caps = [socket_cap(code, quality, slot) for code in codes]
    if not caps or any(v is None for v in caps):
        return QUALITY_CAP.get(quality)
    return max(caps)

def allows_ethereal(code='', quality=''):
    return not (base_type(code) in NO_ETH_TYPES or code == '7cr' and quality in {'white', 'blue'})

def union_allows_ethereal(codes, quality=''):
    return not codes or any(allows_ethereal(c, quality) for c in codes)

def impossible_socket(code='', quality='', slot='', sockets=None):
    cap = socket_cap(code, quality, slot)
    return isinstance(sockets, int) and cap is not None and not 0 <= sockets <= cap

def validate_socket_selection(codes, quality='', slot='', sockets=None):
    cap = union_socket_cap(codes, quality, slot)
    values = () if sockets is None else (sockets,) if isinstance(sockets, int) else tuple(sockets)
    if cap is not None and any(not 0 <= v <= cap for v in values):
        raise ValueError(f'当前底材/品质最多支持{cap}孔，请调整孔数。')

def validate_form_selection(codes, quality='', form=''):
    if form == '无形' and not union_allows_ethereal(codes, quality):
        raise ValueError('当前底材不支持无形，请调整形态。')

def contradictory_states(drilled=None, inlaid=None):
    return drilled == '未打孔' and inlaid == '已镶嵌'

def impossible_listing(code='', quality='', slot='', sockets=None, form='', drilled=None, inlaid=None):
    if impossible_socket(code, quality, slot, sockets):
        return '标题孔数超过已知底材/品质上界'
    if form == '无形' and not allows_ethereal(code, quality):
        return '该底材不支持无形，标题形态矛盾'
    if contradictory_states(drilled, inlaid) or (sockets == 0 and inlaid == '已镶嵌'):
        return '未打孔/0孔与已镶嵌矛盾'
    if socket_cap(code, quality, slot) == 0 and (drilled == '已打孔' or inlaid == '已镶嵌'):
        return '该底材不能打孔或镶嵌'
    return ''


def query_codes(explicit, candidates):
    return [explicit] if explicit and explicit in ROWS else list(candidates)


def checked_settings(settings, codes, quality, slot=''):
    from dataclasses import fields, replace
    sockets = getattr(settings, 'sockets', None)
    cap = union_socket_cap(codes, quality, slot)
    if isinstance(sockets, tuple) and cap is not None:
        default = next((f.default for f in fields(settings) if f.name == 'sockets'), None)
        if sockets == default:
            allowed = tuple(v for v in sockets if 0 <= v <= cap)
            if allowed and allowed != sockets:
                settings = replace(settings, sockets=allowed)
                sockets = allowed
    validate_socket_selection(codes, quality, slot, sockets)
    validate_form_selection(codes, quality, getattr(settings, 'form', ''))
    return settings


def flag_impossible_row(row, category_key, codes, quality, slot=''):
    if row.get(category_key) != 'candidate':
        return
    code = row.get('base_code') or ''
    reason = impossible_listing(code, quality, slot, row.get('sockets'), row.get('form', ''))
    row_codes = [code] if code else codes
    cap = union_socket_cap(row_codes, quality, slot)
    task = row.get('task_sockets')
    if not isinstance(task, int):
        state = row.get('socket_state') or ''
        if state.startswith('task') and state[4:].isdigit():
            task = int(state[4:])
    if not reason and cap is not None:
        if any(isinstance(v, int) and not 0 <= v <= cap for v in (row.get('sockets'), task)):
            reason = '标题孔数/打孔任务超过底材已知上界'
    if not reason and row.get('form') == '无形' and not union_allows_ethereal(row_codes, quality):
        reason = '该底材类型不支持无形，标题形态矛盾'
    if reason:
        row[category_key] = 'unknown'
        row['reason'] = reason
