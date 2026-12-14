"""Every name the add-on writes into a .blend file is in one table: docs/saved_names.md.

The names are custom-property keys, mesh attributes, vertex groups, modifier / object / collection / material / text
names (whole names and the fixed heads of made-up ones) and the properties registered on Scene, Object or Mesh.
Renaming one makes files saved before lose that data unless the add-on reads the old name too, so what is saved has to
be listed before a rename. Until 2026-12-01 there was no list: the names were literals or module constants across some
40 files, and the same value was defined in several modules.

This test reads the source (AST, Blender not needed) and fails when the table's machine columns (名前・種類・定義・
使う場所) differ from the source. Rewriting the table then marks what changed, the way the UI text catalog does:

- 印 (mark): 引き継ぎ (there before the table was kept), 新規 (not in the last table), 種類変更 / 定義変更 / 場所変更
  (that column differs from the last table). A mark clears 確認日; a date written by hand confirms the row and clears
  what it carried. The release check fails while any row is marked (release_marks()).
- 意味 / 旧名 / 確認日 are written by hand (by whoever checks the row) and kept while the row stays.
- 初めて出た版 / 最後に変わった版 are written by the tool (table_versions.py): 未公開 until a release is fixed, then the
  release tool writes the number. A name first out in 未公開 is in nobody's file yet and can be renamed freely.

Not in the table (listed at the top of it): the item names inside the property groups, enum identifiers, the keys of
the pattern JSON and of the job folder, bl_idname of operators and tools, and format version numbers. A new module
constant that is not saved goes in NOT_SAVED with its reason; a value defined in a second module goes in
KNOWN_DUPLICATES or is imported instead.

    python tests/test_saved_names.py --write     # rewrite the table (keeps the hand-written columns)
"""
import ast
import datetime
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import table_versions as TV                          # noqa: E402  the version columns, shared with the UI text table

ROOT = Path(__file__).resolve().parents[1]                     # the add-on package
TABLE = ROOT.parent / 'docs' / 'saved_names.md'
# The shared numerical helpers in solver/ do not write into the .blend.
SKIP_DIRS = {'tests', '__pycache__', 'wheels', 'LLM', 'icons', 'tools', 'solver'}
VALUE = re.compile(r'(ac9|AC9)[_ A-Za-z0-9]*')
LITERAL = re.compile(r'ac9_[a-z0-9_]+')
NAMED = re.compile(r'(ac9|AC9)[_ ]')                           # a name (or the head of one) the add-on gives a datablock
HEAD_NAME = re.compile(r'AC9_[A-Za-z0-9_]*(\{…\})?$')          # outside .new() / .get(): AC9_ names only, no spaces
SAVED_TYPES = {'Scene', 'Object', 'Mesh', 'Material', 'Collection', 'Text', 'Image'}   # WindowManager is not saved
# the collection a name is made in or looked up from -> what kind of name it is
KIND_BY_COLLECTION = {
    'objects': 'オブジェクト名', 'meshes': 'メッシュ名', 'materials': 'マテリアル名', 'collections': 'コレクション名',
    'children': 'コレクション名', 'texts': 'テキスト名', 'images': '画像名', 'node_groups': 'ノードグループ名',
    'modifiers': 'モディファイア名', 'vertex_groups': '頂点グループ', 'attributes': 'メッシュ属性',
    'constraints': 'コンストレイント名', 'color_attributes': 'カラー属性', 'workspaces': 'ワークスペース名', 'curves': 'カーブ名',
}
COLUMNS = ('印', '名前', '種類', '定義（定数）', '使う場所', '意味', '旧名', TV.FIRST, TV.LAST, '初めて見た日', '最後に変わった日',
           '確認日')
OLD_NAME = {'入った版・旧名': '旧名'}     # the column's name before 2026-12-01 (it held only old names)
MACHINE = ('種類', '定義（定数）', '使う場所')
MARK_OF = {'種類': '種類変更', '定義（定数）': '定義変更', '使う場所': '場所変更'}

# module constants that look like saved names but are not written into a .blend
NOT_SAVED = {
    'ac9_cloth_sim': 'the translation context (i18n.CTX) and the Scene property group, listed under rna',
    'ac9_cloth_sim_pattern_tools': "a toolbar keep-list key, in memory",
    'ac9_support_v1': 'the schema name of the support-info text (not in the .blend)',
}
# the same value defined as a constant in more than one module (each says why it is not imported); new ones fail
KNOWN_DUPLICATES = {
    'AC9_ClothSim_jobs': {'blend_record.py', 'core/old_runs.py'},
    'AC9_Garment_': {'dress.py', 'garment_mark.py', 'toolbar.py'},
    'AC9_Thickness': {'dress.py', 'placed_view.py'},
    'ac9_collider': {'dress.py', 'toolbar.py'},
    'ac9_placed': {'placed_view.py', 'toolbar.py'},
    'ac9_placed_lead': {'placed_view.py', 'selection.py'},
}
KIND_BY_USE = {'prop': 'IDプロパティ', 'attr': 'メッシュ属性'}
KIND_BY_NAME = (                                   # for a constant only seen through its name (推定)
    (r'(^|_)(ATTR)$', 'メッシュ属性'), (r'(^|_)(VG|GROUP)$', '頂点グループ'), (r'(^|_)MOD$', 'モディファイア名'),
    (r'COLL|COLLECTION', 'コレクション名'), (r'^MAT', 'マテリアル名'), (r'TEXT', 'テキスト名'), (r'^IMG$', '画像名'),
    (r'PREFIX$', '名前の頭'), (r'JOBS_DIR', 'フォルダ名（.blend の隣）'),
    (r'NAME$|^(FLAT|PLACE|SHAPE|HOLE_OBJ|FLAT_OBJ|AVATAR_BODY)$', 'オブジェクト名'),
)
HEAD = """# .blend に保存される名前の表（自動で作る）

`tests/test_saved_names.py` が作る表（本人決定 2026-12-01、人が確かめる管理表）。アドオンが .blend に書き込む名前を 1 行ずつ持つ。
名前を変えると、それより前に保存したファイルのデータが読めなくなる（古い名前も読む処理を足さない限り）。名前を変える・意味を
変えるときは、先にこの表の行を見て、古いファイルの読み替えを足すかを決める。

- **印**: 引き継ぎ（表を作る前からある行）／新規（前回の表に無い）／種類変更・定義変更・場所変更（前回の表とその列が違う）。
  印が付くと確認日は空になる。最後に変わった日は、機械の列（種類・定義・使う場所）が前回と違った日。確認日を書いた行は、行が変わらない限り印が消えたまま。公開前の関門は印が 0 で通る。
- **名前・種類・定義（定数）・使う場所**は試験がソースから書く（手で直さない。ソースと違えば試験が落ちる）。使う場所の「×n」は
  そのファイルで使っている箇所の数。**意味・旧名・確認日**は確かめた人（担当の AI）が書き、作り直しても残る。
- **初めて出た版・最後に変わった版**は道具が書く。開発中に足した・変わった行は「未公開」、公開する版を確定するときに番号へ置き換わる
  （出どころは `blender_manifest.toml` の version＝最後に確定した公開版）。表を作る前からある行は「0.5.0 以前」。
  初めて出た版が「未公開」の名前は、まだ誰のファイルにも入っていないので、読み替えなしで変えてよい。
- 名前の後ろの `{…}` は、その後ろに服やピースの名前などを足して作る名前（頭だけを表に持つ）。
- 種類の「（推定）」は、定数の名前からの推定で、使い方からは確かめていない。
- 表の外（ここに載らない保存される名前）: プロパティグループの中の項目名、列挙の識別子、型紙 JSON・結果フォルダの鍵、
  オペレーター・道具の bl_idname、保存形式の版番号。`solver/` の共通計算関数は .blend に名前を書き込まない。

"""


def _files():
    for d, ds, fs in os.walk(ROOT):
        ds[:] = sorted(x for x in ds if x not in SKIP_DIRS)
        for f in sorted(fs):
            if f.endswith('.py'):
                p = Path(d) / f
                yield p.relative_to(ROOT).as_posix(), p.read_text(encoding='utf-8')


def _name_of(node, const=None):
    """the name a node gives: a literal, or the fixed head of an f-string / a '+' ('AC9_Piece_{…}'); with const (a
    function giving a module constant's value for a Name / module.NAME node), a constant too"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if const is not None and isinstance(node, (ast.Name, ast.Attribute)):
        return const(node)
    if isinstance(node, ast.JoinedStr) and node.values and isinstance(node.values[0], ast.Constant):
        return node.values[0].value + '{…}'
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        head = _name_of(node.left, const)
        if head is not None:
            return head if head.endswith('{…}') else head + '{…}'
    return None


def _string_constants(tree):
    """{NAME: value} of the module's upper-case string constants (NAME = 'x', A = B = 'x', A, B = 'x', 'y')"""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                pairs = (zip(t.elts, node.value.elts) if isinstance(t, ast.Tuple) and isinstance(node.value, ast.Tuple)
                         else [(t, node.value)])
                for tt, v in pairs:
                    if isinstance(tt, ast.Name) and tt.id.isupper() and isinstance(v, ast.Constant) \
                            and isinstance(v.value, str):
                        out[tt.id] = v.value
    return out


def _resolver(tree, consts, module_consts):
    """a function: Name / module.NAME node -> the constant's value (this module's, imported, or another module's)"""
    alias = {}                                          # PV -> placed_view (a module), NAME -> (module, NAME)
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            for a in n.names:
                if a.name in module_consts:
                    alias[a.asname or a.name] = a.name
                elif (n.module or '').split('.')[-1] in module_consts:
                    alias[a.asname or a.name] = ((n.module or '').split('.')[-1], a.name)
        elif isinstance(n, ast.Import):
            for a in n.names:
                alias[a.asname or a.name.split('.')[-1]] = a.name.split('.')[-1]

    def const(node):
        if isinstance(node, ast.Name):
            if node.id in consts:
                return consts[node.id]
            ref = alias.get(node.id)
            return module_consts.get(ref[0], {}).get(ref[1]) if isinstance(ref, tuple) else None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = alias.get(node.value.id)
            return module_consts.get(mod, {}).get(node.attr) if isinstance(mod, str) else None
        return None
    return const


def _collection(func):
    """'modifiers' for ob.modifiers.new, 'objects' for bpy.data.objects.get ..."""
    v = func.value if isinstance(func, ast.Attribute) else None
    return v.attr if isinstance(v, ast.Attribute) else getattr(v, 'id', None)


def scan():
    """{name: {'kind': str, 'defs': set('file:CONST'), 'files': {file: count}}} and {value: set(files defining it)}"""
    rows = {}
    defs_by_value = {}
    sources = dict(_files())
    trees = {rel: ast.parse(src) for rel, src in sources.items()}
    # per file: the 'module.NAME' it reads and the names it imports, to find who uses a module constant
    dotted = {rel: re.findall(r'\b(\w+\.[A-Z][A-Z0-9_]*)\b', src) for rel, src in sources.items()}
    imported = {rel: {(n.module or '').split('.')[-1] + '.' + a.name: a.asname or a.name for n in ast.walk(t)
                      if isinstance(n, ast.ImportFrom) for a in n.names} for rel, t in trees.items()}

    module_consts = {rel[:-3].split('/')[-1]: _string_constants(t) for rel, t in trees.items()}

    def row(name):
        return rows.setdefault(name, {'kind': set(), 'defs': set(), 'files': {}})

    def use(name, kind, rel, n=1):
        if name in NOT_SAVED and not kind.endswith('（RNA）'):     # a registered Scene property is saved all the same
            return
        r = row(name)
        r['kind'].add(kind)
        if n:                                           # 0: a constant's use, counted with the constant
            r['files'][rel] = r['files'].get(rel, 0) + n

    def named(node, const):
        """(name, 1 when written here / 0 when it is a module constant's value) or (None, 0)"""
        name = _name_of(node, const)
        return name, (0 if name is not None and _name_of(node) is None else 1)

    def lit(n):
        return n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) and LITERAL.fullmatch(n.value) else None

    def lit_const(n, const):
        v = const(n) if isinstance(n, (ast.Name, ast.Attribute)) else None
        return v if v and LITERAL.fullmatch(v) else None

    for rel, tree in trees.items():
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            pairs = []                                  # (target, value): NAME = 'x' and A, B = 'x', 'y'
            for t in node.targets:
                if isinstance(t, ast.Tuple) and isinstance(node.value, ast.Tuple) and len(t.elts) == len(node.value.elts):
                    pairs += zip(t.elts, node.value.elts)
                else:
                    pairs.append((t, node.value))
            for t, val in pairs:
                if isinstance(val, ast.Constant) and isinstance(val.value, str) and VALUE.fullmatch(val.value):
                    if isinstance(t, ast.Name) and t.id.isupper():
                        v = val.value
                        defs_by_value.setdefault(v, set()).add(rel)
                        if v in NOT_SAVED:
                            continue
                        kind = next((k for rx, k in KIND_BY_NAME if re.search(rx, t.id)),
                                    'IDプロパティ' if v.startswith('ac9_') else 'データ名')
                        r = row(v)
                        r['defs'].add(f'{rel}:{t.id}')
                        r['kind'].add(kind + '（推定）')
                        here = len(re.findall(rf'\b{t.id}\b', sources[rel])) - 1        # uses in its own module
                        if here:
                            r['files'][rel] = r['files'].get(rel, 0) + here
                        key = rel[:-3].split('/')[-1] + '.' + t.id
                        for o in sources:
                            if o == rel:
                                continue
                            n = dotted[o].count(key)
                            if key in imported[o]:
                                n += len(re.findall(rf'\b{imported[o][key]}\b', sources[o])) - 1
                            if n:
                                r['files'][o] = r['files'].get(o, 0) + n
        const = _resolver(tree, module_consts[rel[:-3].split('/')[-1]], module_consts)
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and lit(node.slice):
                use(lit(node.slice), KIND_BY_USE['prop'], rel)
            elif isinstance(node, ast.Subscript) and lit_const(node.slice, const):
                use(lit_const(node.slice, const), KIND_BY_USE['prop'], rel, 0)    # ob[PROP]
            elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.JoinedStr) \
                    and (_name_of(node.slice) or '').startswith('ac9_'):
                use(_name_of(node.slice), KIND_BY_USE['prop'], rel)                # ob[f'ac9_{k}']
            elif isinstance(node, ast.Compare) and (lit(node.left) or lit_const(node.left, const))                     and any(isinstance(o, (ast.In, ast.NotIn)) for o in node.ops):
                use(lit(node.left) or lit_const(node.left, const), KIND_BY_USE['prop'], rel, 1 if lit(node.left) else 0)
            elif isinstance(node, ast.Compare) and isinstance(node.left, ast.Attribute) and node.left.attr == 'name':
                for c in node.comparators:                                         # m.name == 'AC9_Drape'
                    name, n = named(c, const)
                    if name and NAMED.match(name):
                        use(name, 'データ名', rel, n)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                a = node.args[0] if node.args else None
                attr, coll = node.func.attr, _collection(node.func)
                if attr in ('get', 'pop', 'setdefault') and a is not None and lit(a):
                    use(lit(a), KIND_BY_USE['prop'], rel)
                elif attr in ('get', 'pop', 'setdefault') and a is not None and lit_const(a, const)                         and coll not in KIND_BY_COLLECTION:
                    use(lit_const(a, const), KIND_BY_USE['prop'], rel, 0)
                elif attr in ('new', 'get', 'remove') and coll == 'attributes' and isinstance(a, ast.Constant) \
                        and isinstance(a.value, str):
                    use(a.value, KIND_BY_USE['attr'], rel)
                elif attr in ('new', 'get') and coll in KIND_BY_COLLECTION:      # a datablock / modifier / group name
                    names = [kw.value for kw in node.keywords if kw.arg == 'name'] + ([a] if a is not None else [])
                    for v in names:
                        name, n = named(v, const)
                        if name and NAMED.match(name) and not name.startswith('ac9_cloth_sim.'):
                            use(name, KIND_BY_COLLECTION[coll] + ('（名前の頭）' if name.endswith('{…}') else ''), rel, n)
                elif attr == 'startswith' and isinstance(node.func.value, ast.Attribute) \
                        and node.func.value.attr == 'name' and a is not None:
                    name, n = named(a, const)
                    if name and HEAD_NAME.match(name):         # (the lower-case heads here are temp folder names)
                        use(name if name.endswith('{…}') else name + '{…}', 'データ名（名前の頭）', rel, n)
            elif isinstance(node, ast.Return) and node.value is not None:
                name, n = named(node.value, const)                                 # def points_name(): f"AC9_Buttons_{g}"
                if name and HEAD_NAME.match(name):
                    use(name, 'データ名', rel, n)
            elif isinstance(node, ast.Assign):
                name, n = named(node.value, const)                                 # me.name = "AC9_BeforeSeam_" + ...
                if name and HEAD_NAME.match(name) and any(isinstance(t, ast.Attribute) and t.attr in ('name', 'default_value')
                                                          for t in node.targets):
                    use(name, 'データ名', rel, n)
                for t in node.targets:
                    if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Attribute) and t.value.attr in SAVED_TYPES \
                            and isinstance(t.value.value, ast.Attribute) and t.value.value.attr == 'types' \
                            and getattr(t.value.value.value, 'id', '') == 'bpy':
                        use(t.attr, f'{t.value.attr} のプロパティ（RNA）', rel)
    # a constant is also seen with its value as a literal: one row, under the value
    for name in [n for n in rows if n.endswith('{…}') and n[:-3] in rows]:
        r, base = rows.pop(name), rows[name[:-3]]
        base['kind'] |= {k.replace('（名前の頭）', '') for k in r['kind']}
        for f, c in r['files'].items():
            base['files'][f] = base['files'].get(f, 0) + c
    for r in rows.values():
        kinds = {k for k in r['kind'] if not (k.endswith('（推定）') and k[:-4] in r['kind'])}
        if any(not k.endswith('（推定）') and k != 'データ名' for k in kinds):   # seen in use: the guess is not needed
            kinds = {k for k in kinds if not k.endswith('（推定）') and k != 'データ名'}
        elif any(k.endswith('（推定）') for k in kinds):                       # '.name ==' says less than the guess
            kinds.discard('データ名')
        r['kind'] = '・'.join(sorted(kinds)) or 'その他（推定できず）'
    return rows, defs_by_value


def _cell(s):
    return ' '.join(str(s).split()).replace('|', '\\|')


def _cells(line):
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]]


def read_table():
    """{name: {column: text}} from the table file"""
    out, header = {}, None
    if TABLE.exists():
        for line in TABLE.read_text(encoding='utf-8').splitlines():
            c = _cells(line) if line.startswith('|') else []
            if len(c) == len(COLUMNS) and c[1].startswith('`'):
                row = dict(zip(COLUMNS, c))
                out[row['名前'].strip('`')] = row
            elif header and len(c) == len(header) and c[1].startswith('`'):
                row = {OLD_NAME.get(k, k): v for k, v in zip(header, c)}      # a table written before a column change
                out[row['名前'].strip('`')] = row
            elif c and c[0] == '印':
                header = c
    return out


def generated(rows):
    return {n: {'種類': r['kind'], '定義（定数）': ', '.join(sorted(r['defs'])),
                '使う場所': ', '.join(f'{f}×{c}' if c > 1 else f for f, c in sorted(r['files'].items()))}
            for n, r in rows.items()}


def release_marks():
    """the rows still marked: the release check fails on any (user 2026-12-01)"""
    return {n: r['印'] for n, r in read_table().items() if r['印']}


def write():
    rows, _ = scan()
    old = read_table()
    first = not old
    today = datetime.date.today().isoformat()
    out = []
    for n, gen in generated(rows).items():
        prev = old.get(n)
        row = dict(gen, 名前=f'`{n}`')
        if prev is None:
            marks = ['引き継ぎ' if first else '新規']
            row.update({'意味': '', '旧名': '', '初めて見た日': today, '最後に変わった日': today, '確認日': ''})
            row[TV.FIRST], row[TV.LAST] = TV.carry(None, True, first)
        else:
            changed = [MARK_OF[c] for c in MACHINE if prev.get(c, '') != gen[c]]
            row.update({k: prev.get(k, '') for k in ('意味', '旧名')})
            row[TV.FIRST], row[TV.LAST] = TV.carry(prev, bool(changed))
            row['初めて見た日'] = prev.get('初めて見た日') or today
            row['最後に変わった日'] = today if changed else (prev.get('最後に変わった日') or row['初めて見た日'])
            carried = [] if prev.get('確認日') else [m for m in prev.get('印', '').split('・') if m]
            marks = list(dict.fromkeys(carried + changed))
            row['確認日'] = '' if marks else prev.get('確認日', '')
        row['印'] = '・'.join(marks)
        out.append(row)
    out.sort(key=lambda r: r['名前'].lower())
    marked = sum(1 for r in out if r['印'])
    lines = ''.join('| ' + ' | '.join(_cell(r[c]) for c in COLUMNS) + ' |\n' for r in out)
    dup = ''.join(f'- `{v}`: {", ".join(sorted(fs))}\n' for v, fs in sorted(KNOWN_DUPLICATES.items()))
    TABLE.write_text(
        HEAD + f'全 {len(out)} 行・印あり {marked}・確認済み {sum(1 for r in out if r["確認日"])}\n\n'
        + '| ' + ' | '.join(COLUMNS) + ' |\n|' + '---|' * len(COLUMNS) + '\n' + lines
        + f'\n## 同じ値を別々のファイルで定義している所（{len(KNOWN_DUPLICATES)} 件、新しく増やすと試験が落ちる）\n\n' + dup,
        encoding='utf-8', newline='\n')
    print(f'{len(out)} rows, {marked} marked -> {TABLE}')


class SavedNamesTable(unittest.TestCase):
    def test_table_matches_source(self):
        if not TABLE.parent.is_dir():
            self.skipTest('docs/ is not in the distributed add-on (the table is checked in the repository)')
        rows, _ = scan()
        written = read_table()
        gen = generated(rows)
        missing = sorted(set(gen) - set(written))
        gone = sorted(set(written) - set(gen))
        changed = sorted(n for n in set(gen) & set(written) if any(gen[n][c] != written[n][c] for c in MACHINE))
        self.assertEqual((missing, gone, changed), ([], [], []),
                         'docs/saved_names.md is out of date: run python tests/test_saved_names.py --write '
                         '(missing / gone / changed rows listed; the rewrite marks them for a check)')

    def test_no_new_duplicate_definitions(self):
        _, defs = scan()
        dup = {v: fs for v, fs in defs.items() if len(fs) > 1 and v not in NOT_SAVED}
        self.assertEqual(dup, KNOWN_DUPLICATES, 'a saved name is defined in another module too: import it instead')


if __name__ == '__main__':
    if '--write' in sys.argv:
        write()
    elif '--marks' in sys.argv:
        marks = release_marks()
        print(f'{len(marks)} marked rows in {TABLE.name}')
        for n, m in sorted(marks.items()):
            print(f'  {m}: {n}')
        sys.exit(1 if marks else 0)
    else:
        unittest.main()
