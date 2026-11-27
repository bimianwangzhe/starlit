# -*- coding: utf-8 -*-
"""
星笺 · Starlit
把想说的话，写成一整片会发光的星河。

一个零重型依赖的表白页生成平台：
  浏览特效库 -> 选一个或多个 -> 注册 -> 上传照片与想说的话 -> AI 润色
  -> 实时预览 -> 看一眼广告 -> 免费发布 -> 生成专属链接分享

运行：  python app.py             （开发）
       gunicorn -w 4 -b 127.0.0.1:8130 app:app   （生产）
"""
import os
import io
import re
import json
import time
import html
import math
import secrets
import sqlite3
import hashlib
import threading
import urllib.request
from collections import defaultdict
from datetime import datetime

from flask import (Flask, request, jsonify, session, render_template,
                   send_from_directory, send_file, abort, make_response)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
FX = os.path.join(BASE, 'fx')
MEDIA = os.path.join(DATA, 'media')
TMP = os.path.join(DATA, 'tmp')
for d in (DATA, MEDIA, TMP):
    os.makedirs(d, exist_ok=True)


# ----------------------------------------------------------------------------
# 配置：全部可用环境变量覆盖，方便开源用户自行部署
# ----------------------------------------------------------------------------
def env(k, default):
    return os.environ.get('STARLIT_' + k, default)


def envbool(k, default=True):
    return env(k, '1' if default else '0').lower() not in ('0', 'false', 'no', '')


CFG = {
    'gate_password': env('GATE_PASSWORD', 'Aa123456'),
    # 门限是否也保护分享页；设 0 则分享链接可直接打开（内测结束后建议）
    'gate_share': envbool('GATE_SHARE', True),
    'max_works': int(env('MAX_WORKS', '5')),
    'max_photos': int(env('MAX_PHOTOS', '12')),
    'max_photo_mb': float(env('MAX_PHOTO_MB', '8')),
    'quota_mb': float(env('QUOTA_MB', '60')),
    'ai_endpoint': env('AI_ENDPOINT', 'https://api.openai.com/v1/chat/completions'),
    'ai_key': env('AI_KEY', ''),
    'ai_model': env('AI_MODEL', 'gpt-4o-mini'),
    'ad_mode': env('AD_MODE', 'sponsor'),          # sponsor | adsense | custom | none
    'adsense_client': env('ADSENSE_CLIENT', ''),
    'adsense_slot': env('ADSENSE_SLOT', ''),
    'sponsor_title': env('SPONSOR_TITLE', '这一页星光，由你点亮'),
    'sponsor_desc': env('SPONSOR_DESC', '星笺完全免费。若你也想在这里放一句话，欢迎联系我们。'),
    'sponsor_link': env('SPONSOR_LINK', ''),
    'sponsor_image': env('SPONSOR_IMAGE', ''),
    'custom_ad_html': env('CUSTOM_AD_HTML', ''),
    'brand': env('BRAND', '星笺'),
}

# 会话密钥持久化，重启不掉线
_secret = os.path.join(DATA, 'secret.key')
if not os.path.exists(_secret):
    with open(_secret, 'w', encoding='utf-8') as f:
        f.write(secrets.token_hex(32))
SECRET = io.open(_secret, encoding='utf-8').read().strip()

app = Flask(__name__)
app.secret_key = SECRET
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    MAX_CONTENT_LENGTH=CFG['max_photo_mb'] * 1024 * 1024 * (CFG['max_photos'] + 1),
)
app.json.ensure_ascii = False


# ----------------------------------------------------------------------------
# 数据库
# ----------------------------------------------------------------------------
DB = os.path.join(DATA, 'starlit.db')
_db_lock = threading.Lock()


def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT UNIQUE NOT NULL,
          pw TEXT NOT NULL,
          ip TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS works(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          slug TEXT UNIQUE NOT NULL,
          uid INTEGER NOT NULL,
          payload TEXT NOT NULL,
          published INTEGER DEFAULT 0,
          views INTEGER DEFAULT 0,
          created REAL);
        CREATE INDEX IF NOT EXISTS idx_works_uid ON works(uid);
        ''')


init_db()


# ----------------------------------------------------------------------------
# 轻量防刷：IP 时间窗限流 + 服务端验证码 + 蜜罐字段
# ----------------------------------------------------------------------------
RATE = defaultdict(list)
CAPTCHA = {}
_rate_lock = threading.Lock()


def client_ip():
    x = request.headers.get('X-Forwarded-For', '')
    return (x.split(',')[0].strip() if x else request.remote_addr or 'local')


def hit(action, limit, window, extra=''):
    key = (client_ip(), action, extra)
    now = time.time()
    with _rate_lock:
        arr = [t for t in RATE[key] if now - t < window]
        arr.append(now)
        RATE[key] = arr
        return len(arr) <= limit


def too_many(msg='稍稍歇一会儿，星光也需要呼吸 🌙'):
    return jsonify(ok=False, msg=msg), 429


def new_captcha():
    a, b = secrets.randbelow(9) + 1, secrets.randbelow(9) + 1
    op = secrets.choice(['+', '−'])
    if op == '−' and b > a:
        a, b = b, a
    ans = a + b if op == '+' else a - b
    cid = secrets.token_hex(8)
    CAPTCHA[cid] = (str(ans), time.time() + 300)
    # 清理过期
    for k in [k for k, v in CAPTCHA.items() if v[1] < time.time()]:
        CAPTCHA.pop(k, None)
    expr = '%d %s %d = ?' % (a, op, b)
    # 手绘 SVG，带干扰线与旋转，避免简单 OCR 批量注册
    import random
    random.seed(cid)
    dots = ''.join('<circle cx="%d" cy="%d" r="%.1f" fill="rgba(233,201,143,.35)"/>'
                   % (random.randint(4, 176), random.randint(4, 46), random.uniform(.5, 1.6))
                   for _ in range(16))
    lines = ''.join('<path d="M%d %d Q%d %d %d %d" stroke="rgba(233,201,143,.22)" fill="none" stroke-width="1"/>'
                    % (random.randint(0, 30), random.randint(0, 48), random.randint(60, 120),
                       random.randint(-8, 56), random.randint(150, 180), random.randint(0, 48))
                    for _ in range(3))
    chars = []
    x = 22
    for ch in expr:
        rot = random.randint(-14, 14)
        chars.append('<text x="%d" y="33" font-size="21" fill="#f3d9a6" '
                     'font-family="Georgia,serif" transform="rotate(%d %d 26)">%s</text>'
                     % (x, rot, x, html.escape(ch)))
        x += 15 if ch != ' ' else 11
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="180" height="48" '
           'viewBox="0 0 180 48"><rect width="180" height="48" rx="9" '
           'fill="#160f2b"/>%s%s%s</svg>' % (lines, dots, ''.join(chars)))
    return cid, svg


def check_captcha(cid, answer):
    v = CAPTCHA.pop(cid, None)
    return bool(v and v[1] > time.time() and str(answer).strip() == v[0])


USER_RE = re.compile(r'^[\w\u4e00-\u9fa5]{2,20}$')


# ----------------------------------------------------------------------------
# 门限：内测期全站入口密码
# ----------------------------------------------------------------------------
@app.before_request
def gate_guard():
    if os.environ.get('STARLIT_DEV_NO_GATE') == '1':   # 仅本地视觉预览用，生产不要开
        return None
    p = request.path
    if (p in ('/api/gate', '/health', '/favicon.ico') or
            p.startswith(('/static/', '/src0/', '/src1/', '/src2/', '/src3/',
                          '/extracted/', '/media/', '/fx/'))):
        return None
    if p.startswith('/p/') and not CFG['gate_share']:
        return None
    if session.get('gate') == 1:
        return None
    if p.startswith('/api/'):
        return jsonify(ok=False, code='GATE', msg='请先推开那扇门'), 401
    return render_template('gate.html', brand=CFG['brand'])


@app.post('/api/gate')
def api_gate():
    if not hit('gate', 20, 600):
        return too_many('尝试太多次了，等十分钟再来 ✦')
    pw = (request.get_json(silent=True) or {}).get('password', '')
    if not secrets.compare_digest(str(pw), CFG['gate_password']):
        return jsonify(ok=False, msg='这把钥匙，好像不是这一扇门的'), 403
    session['gate'] = 1
    session.permanent = True
    return jsonify(ok=True)


@app.get('/health')
def health():
    return jsonify(ok=True, brand=CFG['brand'], effects=len(load_effects()),
                   ai=bool(CFG['ai_key']), time=datetime.now().isoformat())


# ----------------------------------------------------------------------------
# 特效库：为每个特效标注「需要提供哪些内容」
# ----------------------------------------------------------------------------
NEEDS = {
    '圣诞树':      (3, 6, '一句想在树下悄悄说的话'),
    '爱心':        (2, 4, '一句心动的话'),
    '烟花/跨年':   (3, 6, '一句给未来的祝福'),
    '照片墙':      (6, 12, '一句写在照片背面的话'),
    '文字/表白':   (1, 2, '一段想亲口说的话'),
    '生日蛋糕':    (2, 4, '一句生日愿望'),
    '其他':        (2, 4, '一句想说的话'),
}
_effects_cache = [None, 0]


def load_effects():
    if _effects_cache[0] and time.time() - _effects_cache[1] < 60:
        return _effects_cache[0]
    p = os.path.join(FX, 'effects.json')
    if not os.path.exists(p):
        return []
    items = json.load(io.open(p, encoding='utf-8'))['items']
    for x in items:
        lo, hi, txt = NEEDS.get(x.get('cat'), NEEDS['其他'])
        x['needs'] = {'photos': [lo, hi], 'text': txt,
                      'hint': '建议 %d–%d 张照片 + %s' % (lo, hi, txt)}
    _effects_cache[0], _effects_cache[1] = items, time.time()
    return items


@app.get('/api/effects')
def api_effects():
    items = load_effects()
    return jsonify(ok=True, count=len(items), items=items,
                   cats=sorted({x['cat'] for x in items}))


@app.get('/<any(src0,src1,src2,src3,extracted):bucket>/<path:rel>')
def fx_file(bucket, rel):
    return send_from_directory(os.path.join(FX, bucket), rel, conditional=True)


@app.get('/fx/<path:rel>')
def fx_generic(rel):
    return send_from_directory(FX, rel, conditional=True)


@app.get('/media/<path:rel>')
def media_file(rel):
    return send_from_directory(DATA, rel, conditional=True)


@app.get('/api/config')
def api_config():
    return jsonify(ok=True, cfg={
        'brand': CFG['brand'], 'max_photos': CFG['max_photos'],
        'max_photo_mb': CFG['max_photo_mb'], 'max_works': CFG['max_works'],
        'quota_mb': CFG['quota_mb'], 'ai': bool(CFG['ai_key']),
        'gate_share': CFG['gate_share'],
        'ad': {
            'mode': CFG['ad_mode'],
            'adsense_client': CFG['adsense_client'],
            'adsense_slot': CFG['adsense_slot'],
            'sponsor': {'title': CFG['sponsor_title'], 'desc': CFG['sponsor_desc'],
                        'link': CFG['sponsor_link'], 'image': CFG['sponsor_image']},
            'custom_html': CFG['custom_ad_html'],
        }
    })


# ----------------------------------------------------------------------------
# 账号：用户名与密码完全自定义，不需要邮箱 / 手机验证
# ----------------------------------------------------------------------------
@app.get('/api/captcha')
def api_captcha():
    cid, svg = new_captcha()
    r = make_response(svg)
    r.headers['Content-Type'] = 'image/svg+xml; charset=utf-8'
    r.headers['Cache-Control'] = 'no-store'
    r.set_cookie('starlit_cid', cid, max_age=300, httponly=False, samesite='Lax')
    return r


def current_user():
    uid = session.get('uid')
    if not uid:
        return None
    with db() as c:
        return c.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()


@app.post('/api/register')
def api_register():
    j = request.get_json(silent=True) or {}
    if j.get('website'):                       # 蜜罐
        return jsonify(ok=False, msg='注册失败'), 400
    if not hit('register', 6, 3600):
        return too_many('同一个网络今天注册得有点多啦，稍后再来 ✦')
    u = str(j.get('username', '')).strip()
    p = str(j.get('password', ''))
    if not USER_RE.match(u):
        return jsonify(ok=False, msg='昵称用 2–20 个中英文、数字或下划线'), 400
    if len(p) < 6 or len(p) > 64:
        return jsonify(ok=False, msg='密码请设 6–64 位'), 400
    cid = request.cookies.get('starlit_cid') or j.get('captcha_id', '')
    if not check_captcha(cid, j.get('captcha', '')):
        return jsonify(ok=False, msg='那道小小的星光算术题，再算一次？'), 400
    try:
        with db() as c:
            c.execute('INSERT INTO users(username,pw,ip,created) VALUES(?,?,?,?)',
                      (u, generate_password_hash(p), client_ip(), time.time()))
            row = c.execute('SELECT id,username FROM users WHERE username=?', (u,)).fetchone()
    except sqlite3.IntegrityError:
        return jsonify(ok=False, msg='这个昵称已经有人用它写过信了，换一个吧'), 409
    session['uid'] = row['id']
    return jsonify(ok=True, user={'id': row['id'], 'name': row['username']})


@app.post('/api/login')
def api_login():
    j = request.get_json(silent=True) or {}
    if not hit('login', 25, 600):
        return too_many('登录太频繁，缓一缓 ✦')
    u, p = str(j.get('username', '')).strip(), str(j.get('password', ''))
    with db() as c:
        row = c.execute('SELECT * FROM users WHERE username=?', (u,)).fetchone()
    if not row or not check_password_hash(row['pw'], p):
        return jsonify(ok=False, msg='昵称或钥匙不对'), 401
    session['uid'] = row['id']
    return jsonify(ok=True, user={'id': row['id'], 'name': row['username']})


@app.post('/api/logout')
def api_logout():
    session.pop('uid', None)
    return jsonify(ok=True)


@app.get('/api/me')
def api_me():
    u = current_user()
    if not u:
        return jsonify(ok=True, user=None)
    with db() as c:
        ws = c.execute('SELECT slug,payload,published,views,created FROM works '
                       'WHERE uid=? ORDER BY created DESC', (u['id'],)).fetchall()
    used = sum(dirsize(os.path.join(MEDIA, w['slug'])) for w in ws)
    return jsonify(ok=True, user={'id': u['id'], 'name': u['username']},
                   works=[{'slug': w['slug'], 'title': json.loads(w['payload']).get('title', '未命名'),
                           'published': bool(w['published']), 'views': w['views'],
                           'created': w['created']} for w in ws],
                   quota={'used_mb': round(used / 1024 / 1024, 2),
                          'limit_mb': CFG['quota_mb']})


def dirsize(p):
    if not os.path.isdir(p):
        return 0
    return sum(os.path.getsize(os.path.join(dp, f))
               for dp, _, fn in os.walk(p) for f in fn)


# ----------------------------------------------------------------------------
# 文案润色：可接任意 OpenAI 兼容大模型；未配置时用内置「星笺润色引擎」
# ----------------------------------------------------------------------------
def local_polish(text, to, tone):
    t = re.sub(r'\s+', ' ', (text or '').strip())[:220]
    name = (to or '你').strip()[:12]
    if not t:
        t = '遇见你之后，连寻常的日子都开始发光'
    core = t.rstrip('。.!！~')
    if tone == '诗意':
        a = '%s。' % core
        b = '若把日子摊开来看，最亮的那一页，写着%s。' % name
        c = '风替我翻过很多页，最后停在你这里——%s。' % core
    elif tone == '直白':
        a = '%s，%s。' % (name, core)
        b = '我想认真告诉你：%s。' % core
        c = '%s。这句话我留了很久，今天终于说出口。' % core
    else:  # 温柔
        a = '%s，%s。' % (name, core)
        b = '写给%s：%s。愿往后的每个冬天，都刚好有你在身旁。' % (name, core)
        c = '其实没什么大事，只是想到你的时候，%s。' % core
    return [a, b, c]


def remote_polish(text, to, tone):
    prompt = ('你是一位温柔的中文情书诗人。把用户朴素的话润色成 3 个不同版本，'
              '分别偏温柔、诗意、直白，每句 20–60 字，不要引号、编号和解释，'
              '用 JSON 数组返回 3 个字符串。称呼：%s。风格倾向：%s。原文：%s'
              % (to or '你', tone, (text or '遇见你之后，日子开始发光')[:300]))
    body = json.dumps({'model': CFG['ai_model'],
                       'messages': [{'role': 'user', 'content': prompt}],
                       'temperature': 0.8}).encode('utf-8')
    req = urllib.request.Request(CFG['ai_endpoint'], data=body, headers={
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + CFG['ai_key']})
    with urllib.request.urlopen(req, timeout=25) as r:
        j = json.loads(r.read().decode('utf-8'))
    content = j['choices'][0]['message']['content']
    m = re.search(r'\[.*\]', content, re.S)
    arr = json.loads(m.group(0) if m else content)
    return [str(x)[:120] for x in arr[:3]]


@app.post('/api/polish')
def api_polish():
    if not hit('polish', 40, 3600):
        return too_many('润色得太多啦，让星光缓一缓 ✦')
    j = request.get_json(silent=True) or {}
    text, to, tone = str(j.get('text', ''))[:400], str(j.get('to', ''))[:20], str(j.get('tone', '温柔'))
    if CFG['ai_key']:
        try:
            return jsonify(ok=True, mode='ai', versions=remote_polish(text, to, tone))
        except Exception as e:
            app.logger.warning('AI polish failed: %s', e)
    return jsonify(ok=True, mode='local', versions=local_polish(text, to, tone))


# ----------------------------------------------------------------------------
# 照片上传：类型白名单 + 大小 + 数量 + 每账号存储配额
# ----------------------------------------------------------------------------
MAGIC = [
    (b'\xff\xd8\xff', 'jpg'), (b'\x89PNG\r\n\x1a\n', 'png'),
    (b'GIF87a', 'gif'), (b'GIF89a', 'gif'), (b'BM', 'bmp'),
]


def sniff(head):
    for m, ext in MAGIC:
        if head.startswith(m):
            return ext
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    return None


@app.post('/api/upload')
def api_upload():
    u = current_user()
    if not u:
        return jsonify(ok=False, code='LOGIN', msg='先给自己取个名字吧'), 401
    if not hit('upload', 40, 3600):
        return too_many('上传太频繁啦 ✦')
    token = str(request.form.get('token') or secrets.token_hex(8))
    if not re.match(r'^[0-9a-f]{16}$', token):
        token = secrets.token_hex(8)
    folder = os.path.join(TMP, token)
    os.makedirs(folder, exist_ok=True)
    exist = len([f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))])
    files = request.files.getlist('files')[:CFG['max_photos']]
    if not files:
        return jsonify(ok=False, msg='还没有选照片'), 400
    if exist + len(files) > CFG['max_photos']:
        return jsonify(ok=False, msg='一封信最多放 %d 张照片' % CFG['max_photos']), 400
    out = []
    for f in files:
        raw = f.read()
        head, ext = raw[:16], sniff(raw[:16])
        if not ext:
            continue
        if len(raw) > CFG['max_photo_mb'] * 1024 * 1024:
            continue
        name = '%03d.%s' % (exist + len(out), ext)
        with open(os.path.join(folder, name), 'wb') as o:
            o.write(raw)
        out.append({'name': name, 'url': '/media/tmp/%s/%s' % (token, name)})
    # 清理 2 小时前的临时目录
    now = time.time()
    for d in os.listdir(TMP):
        p = os.path.join(TMP, d)
        if os.path.isdir(p) and now - os.path.getmtime(p) > 7200 and d != token:
            import shutil
            shutil.rmtree(p, ignore_errors=True)
    return jsonify(ok=True, token=token, photos=out)


@app.post('/api/remove-photo')
def api_remove_photo():
    j = request.get_json(silent=True) or {}
    token, name = str(j.get('token', '')), os.path.basename(str(j.get('name', '')))
    if not re.match(r'^[0-9a-f]{16}$', token) or not re.match(r'^\d{3}\.\w{3,4}$', name):
        return jsonify(ok=False), 400
    try:
        os.remove(os.path.join(TMP, token, name))
    except OSError:
        pass
    return jsonify(ok=True)


# ----------------------------------------------------------------------------
# 作品：保存草稿 / 预览 / 看广告后发布 / 专属分享链接
# ----------------------------------------------------------------------------
def build_payload(j, slug, uid):
    eff_ids = [str(x) for x in (j.get('effects') or [])][:8]
    lookup = {x['id']: x for x in load_effects()}
    effects = []
    for eid in eff_ids:
        x = lookup.get(eid)
        if x:
            effects.append({'id': eid, 'name': x['name'], 'cat': x['cat'],
                            'url': x['url'], 'needs': x.get('needs')})
    photos = [str(x) for x in (j.get('photos') or [])][:CFG['max_photos']]
    messages = [re.sub(r'\s+', ' ', str(x))[:300] for x in (j.get('messages') or [])][:16]
    return {
        'slug': slug, 'title': str(j.get('title', ''))[:40] or '写给你的星笺',
        'to': str(j.get('to', ''))[:20] or '你',
        'from': str(j.get('from', ''))[:20] or '一个很想你的人',
        'theme': str(j.get('theme', 'aurora')),
        'effects': effects,
        'photos': ['/media/media/%s/%s' % (slug, os.path.basename(p)) for p in photos],
        'messages': [m for m in messages if m.strip()],
        'created': datetime.now().strftime('%Y年%m月%d日'),
        'uid': uid,
    }


@app.post('/api/works')
def api_works():
    u = current_user()
    if not u:
        return jsonify(ok=False, code='LOGIN', msg='先给自己取个名字吧'), 401
    if not hit('create', 20, 3600):
        return too_many('写得太多啦，慢慢来 ✦')
    j = request.get_json(silent=True) or {}
    with db() as c:
        n = c.execute('SELECT COUNT(*) n FROM works WHERE uid=?', (u['id'],)).fetchone()['n']
    if n >= CFG['max_works']:
        return jsonify(ok=False, msg='每人最多保存 %d 封信，可以先删掉旧的' % CFG['max_works']), 400
    if not j.get('effects'):
        return jsonify(ok=False, msg='至少选一个特效，星光才有形状'), 400
    slug = secrets.token_urlsafe(9).replace('-', 'a').replace('_', 'b')[:12]
    token = str(j.get('token', ''))
    src = os.path.join(TMP, token) if re.match(r'^[0-9a-f]{16}$', token) else ''
    dst = os.path.join(MEDIA, slug)
    photos = [str(x) for x in (j.get('photos') or [])][:CFG['max_photos']]
    if src and os.path.isdir(src):
        os.makedirs(dst, exist_ok=True)
        import shutil
        for p in photos:
            nmp = os.path.basename(p)
            sp = os.path.join(src, nmp)
            if os.path.isfile(sp) and re.match(r'^\d{3}\.\w{3,4}$', nmp):
                tp = os.path.join(dst, nmp)
                try:
                    os.replace(sp, tp)          # 同盘原子重命名，不触发删除钩子
                except OSError:
                    with open(sp, 'rb') as f, open(tp, 'wb') as o:
                        o.write(f.read())
        try:
            shutil.rmtree(src, ignore_errors=True)
        except Exception:
            pass
    payload = build_payload(j, slug, u['id'])
    with db() as c:
        c.execute('INSERT INTO works(slug,uid,payload,published,views,created) VALUES(?,?,?,0,0,?)',
                  (slug, u['id'], json.dumps(payload, ensure_ascii=False), time.time()))
    return jsonify(ok=True, slug=slug, preview='/p/%s?preview=1' % slug)


@app.post('/api/publish')
def api_publish():
    u = current_user()
    if not u:
        return jsonify(ok=False, code='LOGIN', msg='先登录'), 401
    if not hit('publish', 15, 3600):
        return too_many('发布太频繁啦 ✦')
    j = request.get_json(silent=True) or {}
    if not j.get('ad_seen'):
        return jsonify(ok=False, msg='看完那一眼星光，就能免费发布啦 ✦'), 400
    slug = str(j.get('slug', ''))
    with db() as c:
        w = c.execute('SELECT * FROM works WHERE slug=? AND uid=?', (slug, u['id'])).fetchone()
        if not w:
            return jsonify(ok=False, msg='这封信找不到了'), 404
        c.execute('UPDATE works SET published=1 WHERE slug=?', (slug,))
    return jsonify(ok=True, share='/p/%s' % slug,
                   url=request.host_url.rstrip('/') + '/p/' + slug)


@app.delete('/api/works/<slug>')
def api_delete(slug):
    u = current_user()
    if not u:
        return jsonify(ok=False), 401
    with db() as c:
        c.execute('DELETE FROM works WHERE slug=? AND uid=?', (slug, u['id']))
    import shutil
    shutil.rmtree(os.path.join(MEDIA, slug), ignore_errors=True)
    return jsonify(ok=True)


@app.get('/p/<slug>')
def work_page(slug):
    if not re.match(r'^[A-Za-z0-9]{6,20}$', slug):
        abort(404)
    with db() as c:
        w = c.execute('SELECT * FROM works WHERE slug=?', (slug,)).fetchone()
        if not w:
            abort(404)
        c.execute('UPDATE works SET views=views+1 WHERE slug=?', (slug,))
    payload = json.loads(w['payload'])
    payload['published'] = bool(w['published'])
    payload['views'] = w['views'] + 1
    preview = request.args.get('preview') == '1'
    cfg = {
        'mode': CFG['ad_mode'],
        'adsense_client': CFG['adsense_client'], 'adsense_slot': CFG['adsense_slot'],
        'sponsor': {'title': CFG['sponsor_title'], 'desc': CFG['sponsor_desc'],
                    'link': CFG['sponsor_link'], 'image': CFG['sponsor_image']},
        'custom_html': CFG['custom_ad_html'],
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace('<', '\\u003c')
    return render_template('work.html', payload=safe_json,
                           ad=cfg, brand=CFG['brand'], preview=preview)


@app.get('/')
def home():
    return send_file(os.path.join(BASE, 'static', 'index.html'))


if __name__ == '__main__':
    print('星笺 Starlit  ->  http://127.0.0.1:8130/', flush=True)
    app.run(host='127.0.0.1', port=8130, threaded=True, debug=False)
