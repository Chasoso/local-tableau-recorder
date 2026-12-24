"""Observe Tableau settings and write user-requested exports to Downloads."""
import hashlib, hmac, http.client, json, math, os, re, secrets, tempfile, urllib.parse
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PORT = 48372

def normalize_stopwatch_state(value):
    if not isinstance(value, dict):
        raise ValueError('タイマー状態が不正です')
    elapsed = value.get('elapsedMs')
    started = value.get('startedAtMs')
    visible = value.get('visible')
    if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
            or not math.isfinite(elapsed) or elapsed < 0 or elapsed > 3153600000000):
        raise ValueError('計測時間が不正です')
    if started is not None and (isinstance(started, bool)
            or not isinstance(started, (int, float)) or not math.isfinite(started)
            or started < 0 or started > 1000000000000000):
        raise ValueError('開始時刻が不正です')
    if not isinstance(visible, bool):
        raise ValueError('表示状態が不正です')
    return {'elapsedMs': elapsed, 'startedAtMs': started, 'visible': visible}

def read_stopwatch_state(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError):
        return None
    try:
        return normalize_stopwatch_state(value)
    except ValueError:
        return None

def write_stopwatch_state(path, value):
    path = Path(path)
    state = normalize_stopwatch_state(value)
    descriptor, temporary = tempfile.mkstemp(
        prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(state, stream, separators=(',', ':'))
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass

def tableau_root(platform=None, local_app_data=None, home=None):
    """Return Tableau's platform-specific application data root."""
    platform = os.name if platform is None else platform
    home = Path.home() if home is None else Path(home)
    if platform == 'nt':
        if local_app_data is None:
            local_app_data = os.environ.get('LOCALAPPDATA')
        if local_app_data:
            return Path(local_app_data) / 'Tableau'
        return home / 'AppData' / 'Local' / 'Tableau'
    return home / 'Library' / 'Application Support' / 'Tableau'

ROOT = tableau_root()
SORTS = {'shelf-sort','shelf-sort-v2','single-value-per-nest-shelf-sort',
         'computed-sort','manual-sort','alphabetic-sort','natural-sort'}
LABELS = {'sum':'合計','avg':'平均','average':'平均','median':'中央値','min':'最小','max':'最大',
          'minimum':'最小','maximum':'最大','constant':'定数','total':'合計','count':'カウント',
          'per-cell':'セルごと','per-pane':'ペインごと','entire-table':'表全体','per-table':'表全体',
          'rows':'行','columns':'列','asc':'昇順','desc':'降順','ascending':'昇順','descending':'降順',
          'manual-sort':'手動','alphabetic-sort':'アルファベット順','natural-sort':'自然順'}

def label(x):
    return LABELS.get(x.lower(), x)

def compact(value, limit=8000):
    text = re.sub(r'\s+', ' ', str('' if value is None else value)).strip()
    return text if len(text) <= limit else text[:limit] + '…（省略）'

def exact_text(value, limit=8000):
    text = str('' if value is None else value).replace('\r\n','\n').replace('\r','\n').strip()
    return text if len(text) <= limit else text[:limit] + '…（省略）'

def node_detail(node, captions=None):
    parts=[]
    text=exact_text(''.join(node.itertext()))
    if text: parts.append('文面・値: '+text)
    for item in node.iter():
        attrs=[]
        for key,value in item.attrib.items():
            if key.lower() in ('id','z-order'):
                continue
            if captions and key.lower() in ('field','column'):
                value=field(value,captions)
            attrs.append((key,value))
        attrs=sorted(attrs)
        if attrs:
            parts.append(item.tag+': '+' / '.join(k+'='+exact_text(v,4000) for k,v in attrs))
    return exact_text(' ｜ '.join(parts)) or '設定あり'

def attribute_detail(values):
    return ' ｜ '.join(k+'='+exact_text(v,1500) for k,v in sorted(values.items()))

def field_candidates(x):
    value = str(x or '').strip()
    if not value:
        return ()
    name = value.rsplit('].[',1)[-1].strip('[]')
    candidates = [value, name]
    parts = name.split(':')
    if len(parts) >= 3:
        candidates.append(':'.join(parts[1:-1]))
    return tuple(dict.fromkeys(candidates))

def field(x, captions=None):
    candidates = field_candidates(x)
    if captions:
        for candidate in candidates:
            if captions.get(candidate):
                return captions[candidate]
    name = str(x or '').rsplit('].[',1)[-1].strip('[]')
    parts = name.split(':')
    if len(parts)<3: return name
    title = ':'.join(parts[1:-1])
    return title if parts[0] in ('none','usr','attr') else label(parts[0])+'('+title+')'

def field_captions(sources):
    candidates = {}
    for _, datasource in sources:
        for column in datasource.findall('column'):
            caption = (column.get('caption') or '').strip()
            if not caption:
                continue
            for candidate in field_candidates(column.get('name','')):
                candidates.setdefault(candidate,set()).add(caption)
    return {candidate: next(iter(names)) for candidate,names in candidates.items()
            if len(names)==1}

def extract(doc, captions=None):
    if b'<!DOCTYPE' in doc.upper(): raise ValueError()
    root = ET.fromstring(doc)
    if root.tag!='worksheet' or root.find('table') is None: raise ValueError()
    output = []
    for e in root.find('table').iter():
        a=e.attrib
        if e.tag=='reference-line' and a.get('axis-column'):
            kind='リファレンスライン'
            target=field(a['axis-column'],captions)
            uid=a.get('id',a['axis-column'])
            values=[label(a.get('formula','')),field(a.get('reference-parameter') or a.get('value-column',''),captions),
                    label(a.get('scope',''))]
            if a.get('formula')=='constant':
                values[1]=a.get('value') or a.get('constant-value') or node_detail(e,captions)
        elif e.tag in SORTS:
            col=a.get('dimension-to-sort') or a.get('column') or a.get('field')
            if not col: continue
            kind='並べ替え'
            target=field(col,captions)
            uid=col+'|'+a.get('shelf','')
            by=field(a.get('measure-to-sort-by') or a.get('using',''),captions)
            values=[label(a.get('shelf','')),by+' 基準' if by else '',
                    label(a.get('direction','')),LABELS.get(e.tag,'')]
        else: continue
        # Keep only a session-local signature for opaque values like manual group order.
        raw=[(x.tag,sorted((k,v) for k,v in x.attrib.items() if k not in ('id','z-order')),
              (x.text or '').strip()) for x in e.iter()]
        detail = node_detail(e,captions) if kind == 'リファレンスライン' else ' / '.join(filter(None,values))
        output.append(dict(kind=kind,field=target,key=signature(kind+uid),
                           state=signature(repr(raw)),detail=compact(detail) or '設定あり'))
    return output

salt=secrets.token_bytes(32)
def signature(text):
    return hmac.new(salt,text.encode(),'sha256').hexdigest()[:24]

def write_export(file_format, content, directory=None):
    if file_format not in ('csv','json') or not isinstance(content,str):
        raise ValueError('CSV または JSON の文字列を指定してください')
    folder = Path(directory) if directory is not None else Path.home()/'Downloads'
    if not folder.is_dir(): raise OSError('ダウンロードフォルダがありません')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    base = 'Tableau-'+stamp
    for suffix in range(100):
        name = base+('' if suffix==0 else '-'+str(suffix))+'.'+file_format
        path = folder/name
        try: fd = os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError: continue
        try:
            with os.fdopen(fd,'wb') as output:
                output.write(content.encode('utf-8'))
                output.flush()
                os.fsync(output.fileno())
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return name
    raise OSError('保存先のファイル名を確保できません')

def process_running(pid):
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        exit_code = wintypes.DWORD()
        return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))) and exit_code.value == 259
    finally:
        kernel32.CloseHandle(handle)

def session():
    found=[]
    for folder in (ROOT/'Tableau/ExternalApi',ROOT/'ExternalApi'):
        for file in folder.glob('*.json'):
            try:
                d=json.loads(file.read_text())
                if d['schemaVersion']!=1 or str(d['pid'])!=file.stem or d['pid']<=0: continue
                if not process_running(d['pid']): continue
                u=urllib.parse.urlsplit(d['baseUrl'])
                if u.scheme=='http' and u.hostname=='127.0.0.1' and u.port:
                    found.append((u.port,d['token'],d['instanceId']))
            except (OSError,ValueError,KeyError,TypeError): continue
    found=list(dict.fromkeys(found))
    if len(found)!=1: raise RuntimeError('Tableau Desktop の接続を1つにしてください')
    return found[0]

SETTING_NODES = {
    'customized-label': ('ラベル文面', '文面・フィールド・書式'),
    'label-data': ('ラベル', 'ラベルに使うフィールド'),
    'mark-labels': ('ラベル', '個別マークの表示・位置'),
    'customized-tooltip': ('ツールヒント文面', '文面・埋め込みフィールド・書式'),
    'subtotals': ('小計', '対象フィールド'),
    'table-calc': ('表計算', '計算方法・方向・対象'),
    'table-calculations': ('表計算', 'シートの設定'),
    'trendline': ('トレンドライン', 'モデル・設定'),
    'forecast-specification': ('予測', 'モデル・設定'),
    'annotation': ('注釈', '内容・位置・書式'),
    'axis-title-node': ('軸タイトル', 'タイトル設定'),
    'axis-extent-node': ('軸範囲', '範囲設定'),
    'axis': ('軸', '範囲・目盛り・タイトル'),
    'title': ('タイトル', '文面・書式'),
    'caption': ('キャプション', '文面・書式'),
    'action': ('アクション', 'ソース・対象・実行条件'),
    'filter': ('フィルター条件', '条件・選択内容'),
    'pages': ('ページ', 'ページ設定'),
}
STYLE_NAMES = {
    'mark-labels-show': ('ラベル表示', 'マークラベル'),
    'mark-labels-mode': ('ラベル表示対象', '対象マーク'),
    'mark-labels-cull': ('ラベル重なり', '重なりの制御'),
    'display-field-labels': ('ヘッダー', 'フィールドラベル'),
    'mark-color': ('マークの色', '色'),
    'mark-transparency': ('マークの透明度', '透明度'),
    'in-tooltip': ('ツールヒント', 'フィールドの表示'),
}
ENCODING_SETTINGS = {
    'color': ('マークの色', 'パレット・範囲・段階設定'),
    'size': ('マークサイズ', 'サイズ範囲・段階設定'),
    'shape': ('マーク形状', '形状設定'),
    'text': ('マークラベル', 'テキスト設定'),
    'label': ('マークラベル', 'テキスト設定'),
    'tooltip': ('マークツールヒント', 'ツールヒント設定'),
}
SAFE_VALUES = {'true': 'オン', 'false': 'オフ', 'on': 'オン', 'off': 'オフ',
               'auto': '自動', 'all': 'すべて', 'always': '常に表示', 'none': 'なし',
               'selected': '選択中', 'minmax': '最小・最大', 'sum': '合計',
               'avg': '平均', 'average': '平均', 'min': '最小', 'max': '最大'}

def shape(node, excluded=()):
    return (node.tag, sorted((k,v) for k,v in node.attrib.items() if k not in excluded),
            (node.text or '').strip(), [shape(child, excluded) for child in node])

def parse_document(doc):
    if b'<!DOCTYPE' in doc.upper(): raise ValueError()
    return ET.fromstring(doc)

def structure_items(root, inventory, active_name, active_document=None, live_sources=None):
    rows = []
    sources = live_sources if live_sources is not None else [
        (source.get('name',''), source) for source in root.findall('datasources/datasource')
    ]
    captions = field_captions(sources)

    def add(kind, target, key, raw, detail, baseline=False):
        rows.append(dict(kind=kind, field=target, key=signature(repr((kind,key))),
                         state=signature(repr(raw)), detail=detail, baseline=baseline,
                         scope='sheet' if key[0] in ('worksheet','card') else 'workbook'))

    for group in ('worksheets','dashboards','storyboards'):
        for entry in inventory.get(group, []):
            add('シート', entry['name'], ('tab',entry['id']),
                [entry['name'],entry.get('hidden'),entry.get('index')], 'タブ名・表示・順序')

    def inspect(node, scope, target, rule=''):
        siblings = {}
        encoding_occurrences = {}
        for child in node:
            tag = child.tag
            a = child.attrib
            named = next((a[k] for k in ('id','name','column','field','attr') if k in a),'')
            occurrence = siblings.get((tag,named),0)
            siblings[tag,named] = occurrence+1
            key = (*scope,(tag,named,occurrence))
            view_attrs = {k:v for k,v in a.items()
                          if re.search(r'(^fit$|fit.?mode|view.?size|size.?mode|zoom|scale|display.?mode)',k,re.I)}
            if view_attrs:
                add('ビュー表示サイズ',target,(*key,('view-size',)),view_attrs,
                    attribute_detail(view_attrs))
            if tag.lower() in ('fit','fit-mode','view-fit','view-size','view-size-setting','zoom'):
                add('ビュー表示サイズ',target,(*key,('view-size-node',)),shape(child),node_detail(child,captions))
            if tag == 'encoding':
                channel = a.get('attr') or a.get('channel') or ''
                # Tableau includes `type` on ordinary field encodings too. Treat it
                # as field metadata so a shelf assignment does not create a second
                # channel-settings event. Actual channel options (palette, range,
                # stepped-color, etc.) remain detectable as non-core attributes.
                if channel:
                    channel_id = a.get('encoding-id') or a.get('id') or channel.lower()
                    field_identity = a.get('field') or a.get('column','')
                    occurrence_key = (channel_id, field_identity)
                    channel_occurrence = encoding_occurrences.get(occurrence_key, 0)
                    encoding_occurrences[occurrence_key] = channel_occurrence + 1
                    core = {'attr','channel','field','column','encoding-id','id','name','type'}
                    configurable = any(name not in core for name in a) or len(child) > 0
                    if configurable:
                        kind, fallback = ENCODING_SETTINGS.get(
                            channel.lower(), ('マーク設定', 'エンコーディング設定'))
                        target_field = field(a.get('field') or a.get('column',''),captions) or target
                        setting_key = (*scope, ('encoding-channel',channel_id,
                                                field_identity,channel_occurrence))
                        identity = {'attr','channel','field','column','encoding-id','id','name'}
                        settings = {
                            'channel': channel.lower(),
                            'attributes': sorted((name,value) for name,value in a.items()
                                                 if name not in identity),
                            'children': [shape(item) for item in child],
                        }
                        add(kind,target_field,setting_key,settings,node_detail(child,captions) or fallback)
            if tag == 'style-rule':
                inspect(child,key,target,a.get('element','')); continue
            if tag == 'reference-line':
                if any(a.get(k) for k in ('boxplot-whisker-type','paired-id','paired-distribution-id')):
                    kind = '箱ひげ図' if a.get('boxplot-whisker-type') else 'リファレンスバンド・分布'
                    add(kind,target,key,shape(child),'軸・範囲・集計')
                continue
            if tag == 'format':
                attr = a.get('attr','')
                attr_rule = (attr+' '+rule).lower()
                if attr in STYLE_NAMES:
                    kind,detail = STYLE_NAMES[attr]
                elif 'total' in attr_rule:
                    kind,detail = ('小計' if 'subtotal' in attr_rule else '総計'),attr
                elif 'axis' in attr_rule or 'header' in attr_rule:
                    kind,detail = '軸・ヘッダー',attr
                elif 'tooltip' in attr_rule:
                    kind,detail = 'ツールヒント書式',attr
                elif 'label' in attr_rule:
                    kind,detail = 'ラベル書式',attr
                elif 'mark' in attr_rule:
                    kind,detail = 'マーク書式',attr
                else:
                    kind,detail = 'シート・ブック書式',attr
                raw = a.get('value','')
                visible = SAFE_VALUES.get(raw.lower(), raw)
                add(kind,target,key,shape(child),detail+(' = '+visible if visible else ''))
                continue
            if tag in ('rows','cols'):
                total = {k:v for k,v in a.items() if 'total' in k.lower()}
                enabled = total.pop('total','false')
                title = '列の総計' if tag == 'rows' else '行の総計'
                detail = ' / '.join([SAFE_VALUES.get(enabled.lower(),enabled)] +
                                    [attr+' '+SAFE_VALUES.get(value.lower(),value)
                                     for attr,value in sorted(total.items())])
                add('総計',title,key,[enabled, sorted(total.items())],detail)
                header = sorted((k,v) for k,v in a.items() if 'header' in k or 'label' in k)
                if header:
                    add('ヘッダー', '行' if tag == 'rows' else '列',key,header,'表示設定')
            if tag == 'zone':
                layout = {k:v for k,v in a.items() if k in ('x','y','w','h','width','height','type','type-v2','param','name','fixed-size','show-title','is-floating','is-visible','visible','show','visibility','use-as-filter','z-order')}
                add('ダッシュボード要素',a.get('name') or target,key,sorted(layout.items()),
                    attribute_detail(layout) or '配置・サイズ・表示')
            elif scope[0]=='dashboard' and tag.lower() in ('size','dashboard-size','device-layout','sizing'):
                add('ダッシュボード表示サイズ',target,key,shape(child),node_detail(child,captions))
            elif tag in ('color','shape','size','text','tooltip') and node.tag=='encodings':
                if len(child) or any(k not in ('column','encoding-id','id','name') for k in a):
                    add('マークの割り当て',target,key,shape(child),'色・形・サイズ・テキスト・ツールヒント')
            elif tag == 'tooltip-style':
                continue
            elif tag in SETTING_NODES:
                kind,detail = SETTING_NODES[tag]
                add(kind,field(a.get('column',''),captions) or target,key,shape(child),node_detail(child,captions) or detail)
                continue
            elif 'total' in tag and tag not in ('tableau','subtotals'):
                add('総計',target,key,shape(child),node_detail(child,captions) or tag)
                continue
            elif tag in ('mark-sizing','mark-size'):
                add('マークサイズ',target,key,shape(child),node_detail(child,captions))
                continue
            inspect(child,key,target,rule)

    worksheets = root.findall('worksheets/worksheet')
    for saved_sheet in worksheets:
        sheet = saved_sheet
        if active_document is not None and active_document.tag=='worksheet' and saved_sheet.get('name')==active_name:
            sheet = active_document
        sheet_name = sheet.get('name','シート')
        baseline = active_document is not None and active_document.tag=='worksheet' and sheet_name==active_name
        for item in extract(ET.tostring(sheet),captions):
            item.update(baseline=baseline,scope='sheet')
            item['field'] = sheet_name+' / '+item['field']
            item['key'] = signature(sheet_name+'|'+item['key'])
            rows.append(item)
        tooltip = sheet.find('.//tooltip-style')
        mode = tooltip.get('tooltip-mode','auto') if tooltip is not None else 'auto'
        detail = 'オフ' if mode in ('none','off','false') else 'オン' if mode == 'auto' else 'オン / '+mode
        add('ツールヒント表示',sheet_name,('worksheet',sheet_name,'tooltip-mode'),mode,detail)
        inspect(sheet,('worksheet',sheet_name),sheet_name)
    for dashboard in root.findall('dashboards/dashboard'):
        name = dashboard.get('name','ダッシュボード')
        if active_document is not None and active_document.tag=='dashboard' and name==active_name:
            dashboard=active_document
        inspect(dashboard,('dashboard',name),name)
    for action_scope in root.findall('actions'):
        inspect(action_scope,('workbook-actions',),'ブック')
    for style in root.findall('style'):
        inspect(style,('workbook-style',),'ブック')
    for window in root.findall('windows/window'):
        if window.get('name')==active_name:
            inspect(window,('window',active_name),active_name)
            for card in window.findall('.//card'):
                if card.get('type') in ('title','caption'):
                    add('タイトル・キャプション',active_name,
                        ('card',card.get('type')),shape(card),node_detail(card,captions))
    for name, datasource in sources:
        for column in datasource.findall('column'):
            a = column.attrib
            internal = a.get('name','')
            title = a.get('caption') or field(internal,captions)
            key = (name,internal)
            calc = column.find('calculation')
            if datasource.get('name')=='Parameters' or 'param-domain-type' in a:
                add('パラメーター値',title,key,a.get('value',''),
                    '現在値: '+compact(a.get('value','（値なし）')))
            if calc is not None:
                add('計算フィールド',title,key,shape(calc),node_detail(calc,captions))
            defaults = tuple((k,v) for k,v in sorted(a.items()) if k in ('caption','datatype','role','type','default-format','aggregation','default-aggregation','semantic-role','hidden','default-sort'))
            setting_nodes = [shape(c) for c in column if c.tag in SORTS or c.tag in ('aliases','style','default-format')]
            add('フィールド定義',title,key,[defaults,setting_nodes],'名前・ロール・型・既定値')
    return rows

def current():
    port,token,instance=session()
    def get(path):
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
        try:
            conn.request('GET','/v0/workbook'+path,headers={'User-Agent':'TableauRecorder/1.3','Authorization':'Bearer '+token})
            response=conn.getresponse()
            if response.status!=200: raise ValueError()
            data=response.read(8*1024*1024+1)
            if len(data)>8*1024*1024: raise ValueError()
            return data
        finally: conn.close()
    w=json.loads(get(''))
    group, active = next(((group,s) for group in ('worksheets','dashboards','storyboards')
                         for s in w.get(group,[]) if s.get('isActiveSheet')), (None,None))
    name = active['name'] if active else ''
    root = parse_document(get('/document'))
    if root.tag != 'workbook': raise ValueError()
    active_document = parse_document(get('/'+group+'/'+urllib.parse.quote(active['id'],safe='')+'/document')) if active and group in ('worksheets','dashboards') else None
    sources = []
    try:
        catalog = json.loads(get('/datasources'))['datasources']
    except (ValueError, OSError, KeyError):
        catalog = None
    if catalog is not None:
        embedded = root.findall('datasources/datasource')
        for source in catalog:
            source_id = source['id']
            encoded_id = urllib.parse.quote(urllib.parse.unquote(source_id),safe='')
            try:
                live = parse_document(get('/datasources/'+encoded_id+'/document'))
                if live.tag != 'datasource': raise ValueError()
            except (ValueError, OSError, ET.ParseError):
                names = {source.get('name'), source.get('caption'), urllib.parse.unquote(source_id)}
                live = next((item for item in embedded if item.get('name') in names
                             or item.get('caption') in names), None)
                if live is None: continue
            sources.append((source_id,live))
    book_identity = signature(instance + str(w.get('location')) + w['title'])
    return dict(book=w['title'],sheet=name,bookIdentity=book_identity,
                identity=signature(instance + str(w.get('location')) + w['title'] +
                                   (active['id'] if active else '')),
                items=structure_items(root,w,name,active_document,sources if catalog is not None else None),version='1.4')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def respond(self,status,body):
        self.send_response(status)
        self.send_header('Access-Control-Allow-Origin','*')
        self.send_header('Access-Control-Allow-Headers','X-Recorder-Key, Content-Type')
        self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Private-Network','true')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())
    def do_OPTIONS(self):
        if self.path not in ('/state','/export','/stopwatch'):
            return self.respond(404,{})
        self.respond(200,{})
    def authorized(self):
        return (self.headers.get('Host')=='127.0.0.1:'+str(PORT)
                and hmac.compare_digest(self.headers.get('X-Recorder-Key','').encode(),self.server.key))
    def do_GET(self):
        if self.path == '/stopwatch':
            if not self.authorized():
                return self.respond(403,{})
            self.respond(200,{'state':read_stopwatch_state(self.server.stopwatch_path)})
            return
        if self.path!='/state' or not self.authorized():
            return self.respond(403,{})
        try: result=current()
        except RuntimeError as err: return self.respond(503,{'error':str(err)})
        except Exception: return self.respond(503,{'error':'シート構造を取得できません'})
        self.respond(200,result)
    def do_POST(self):
        if self.path == '/stopwatch':
            try: length = int(self.headers.get('Content-Length','0'))
            except ValueError: return self.respond(400,{'error':'リクエストを読み取れません'})
            if not self.authorized():
                if 0 < length <= 1024: self.rfile.read(length)
                return self.respond(403,{})
            if self.headers.get_content_type()!='application/json':
                return self.respond(415,{'error':'JSON 形式で送信してください'})
            if length<=0 or length>1024:
                return self.respond(413,{'error':'タイマー状態が大きすぎます'})
            try:
                payload = json.loads(self.rfile.read(length))
                state = normalize_stopwatch_state(payload)
                write_stopwatch_state(self.server.stopwatch_path,state)
            except (ValueError,TypeError,json.JSONDecodeError) as err:
                return self.respond(400,{'error':str(err) or 'タイマー状態が不正です'})
            except OSError:
                return self.respond(500,{'error':'タイマー状態を保存できません'})
            self.respond(200,{'state':state})
            return
        if self.path!='/export' or not self.authorized():
            # Drain a bounded request body before closing so the client can read
            # the authorization response before the connection is closed.
            try: length = int(self.headers.get('Content-Length','0'))
            except ValueError: length = 0
            if 0 < length <= 32*1024*1024: self.rfile.read(length)
            return self.respond(403,{})
        if self.headers.get_content_type()!='application/json':
            return self.respond(415,{'error':'JSON 形式で送信してください'})
        try: length = int(self.headers.get('Content-Length','0'))
        except ValueError: return self.respond(400,{'error':'リクエストを読み取れません'})
        if length<=0 or length>32*1024*1024:
            return self.respond(413,{'error':'ファイルが大きすぎます'})
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload,dict): raise ValueError('エクスポート内容が不正です')
            name = write_export(payload.get('format'),payload.get('content'),
                                getattr(self.server,'download_directory',None))
        except (ValueError,TypeError,json.JSONDecodeError) as err:
            return self.respond(400,{'error':str(err) or 'エクスポート内容が不正です'})
        except OSError:
            return self.respond(500,{'error':'ダウンロードフォルダに保存できません'})
        self.respond(201,{'filename':name})

def serve(path):
    key=Path(path).read_text().strip()
    if not re.fullmatch('[a-f0-9]{64}',key): raise ValueError('インストーラーを実行してください')
    with HTTPServer(('127.0.0.1',PORT),Handler) as server:
        server.key=key.encode()
        server.stopwatch_path=Path(path).with_name('stopwatch.json')
        print('詳細記録の接続待ちです。Tableau で記録を開始してください。終了は Ctrl+C。',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass

if __name__=='__main__':
    import sys
    serve(sys.argv[1])
