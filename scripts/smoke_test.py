# -*- coding: utf-8 -*-
"""
星笺 · 本地冒烟测试（进程内，不依赖网络）
    python scripts/smoke_test.py
覆盖：门限 -> 注册 -> 特效清单 -> 上传 -> 润色 -> 生成 -> 预览 -> 发布 -> 作品页
会写入 data/ 下的测试账号与作品（.gitignore 已排除）。
"""
import os
import io
import sys
import json
import re
import base64

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as A

# 1x1 合法 PNG，避免测试依赖任何图像库
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAF'
    'AAH/q842iQAAAABJRU5ErkJggg==')

ok = []
def check(name, cond, extra=''):
    ok.append(bool(cond))
    print(('  PASS  ' if cond else '  FAIL  ') + name + (('  ' + str(extra)[:120]) if extra else ''))
    if not cond:
        raise AssertionError(name)

c = A.app.test_client()

# 1. 门限
r = c.get('/')
check('未输暗号时首页是门', r.status_code == 200 and '暗号' in r.get_data(as_text=True))
r = c.post('/api/gate', json={'password': 'wrong'})
check('错误暗号被拒', r.status_code == 403)
r = c.post('/api/gate', json={'password': 'Aa123456'})
check('正确暗号放行', r.get_json().get('ok') is True)
r = c.get('/')
check('进门后是主站', r.status_code == 200 and '选择特效' in r.get_data(as_text=True))

# 2. 特效清单 / 配置
r = c.get('/api/effects')
j = r.get_json()
check('特效清单 205 个', j['count'] == 205, j['count'])
check('每个特效都有 needs 提示', all('needs' in x for x in j['items']))
fx = j['items'][0]
r2 = c.get(fx['url'])
check('特效静态可访问', r2.status_code == 200, fx['url'][:60])
cfg = c.get('/api/config').get_json()['cfg']
check('广告配置可用', cfg['ad']['mode'] == 'sponsor')

# 3. 注册（从服务端读验证码答案，模拟真人）
r = c.get('/api/captcha')
cid = list(A.CAPTCHA.keys())[0]
ans = A.CAPTCHA[cid][0]
import random
uname = '测试星%d' % random.randint(100000, 999999)
r = c.post('/api/register', json={'username': uname, 'password': 'star123456',
                                  'captcha': ans, 'captcha_id': cid, 'website': ''})
check('自定义昵称注册成功', r.get_json().get('ok') is True, r.get_data(as_text=True)[:100])

# 4. 上传两张测试图（内嵌的最小 PNG，不涉及任何真实照片）
r = c.post('/api/upload', data={'files': [(io.BytesIO(PNG), 'a.png'),
                                          (io.BytesIO(PNG), 'b.png')]},
           content_type='multipart/form-data')
u = r.get_json()
check('照片上传成功', u.get('ok') and len(u['photos']) == 2, str(u)[:110])
token = u['token']
r2 = c.get(u['photos'][0]['url'])
check('上传图片可预览', r2.status_code == 200)

# 5. 润色
r = c.post('/api/polish', json={'text': '遇见你之后日子都变好啦', 'to': '小星星', 'tone': '温柔'})
check('润色返回三个版本', len(r.get_json()['versions']) == 3)

# 6. 生成作品
r = c.post('/api/works', json={
    'title': '写给我们的第七个冬天', 'to': '小星星', 'from': '写星星的人', 'theme': 'aurora',
    'effects': [fx['id'], j['items'][1]['id']],
    'photos': [p['name'] for p in u['photos']],
    'messages': ['第一句想说的话', '第二句想说的话', '最后汇成一封信'],
    'token': token})
w = r.get_json()
check('生成作品成功', w.get('ok') is True, str(w)[:120])
slug = w['slug']
check('预览链接带 preview 标记', 'preview=1' in w['preview'])

# 7. 作品页渲染（含分享页 Jinja 模板 + 广告模板）
r = c.get('/p/' + slug)
ht = r.get_data(as_text=True)
check('作品页 200', r.status_code == 200)
check('作品页含标题与称呼', '第七个冬天' in ht and '小星星' in ht)
import html as _html
m = re.search(r'<script type="application/json" id="payload">(.*?)</script>', ht, re.S)
data = json.loads(_html.unescape(m.group(1))) if m else {}
check('作品页注入两个特效', len(data.get('effects', [])) == 2, len(data.get('effects', [])))
check('作品页注入两张照片与三句话', len(data.get('photos', [])) == 2 and len(data.get('messages', [])) == 3)
check('作品页含广告模板', '星光赞助' in ht or 'adTpl' in ht)
check('作品页 payload 无脚本注入', '</script>' not in m.group(1) if m else False)

# 8. 发布（必须看广告）
r = c.post('/api/publish', json={'slug': slug, 'ad_seen': False})
check('未看广告不能发布', r.status_code == 400)
r = c.post('/api/publish', json={'slug': slug, 'ad_seen': True})
check('看完广告免费发布', r.get_json().get('ok') is True)
check('分享链接生成', r.get_json()['share'] == '/p/' + slug)

# 9. 我的信 / 删除
r = c.get('/api/me')
check('我的信列表可见', any(x['slug'] == slug for x in r.get_json()['works']))
r = c.delete('/api/works/' + slug)
check('作品可删除', r.get_json().get('ok') is True)

print('\n%d/%d 通过' % (sum(ok), len(ok)))
if not all(ok):
    sys.exit(1)
