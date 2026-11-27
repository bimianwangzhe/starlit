/* 星笺 · Starlit —— 平台前端（零框架、零外部依赖） */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function toast(m) {
    var t = $('#toast'); t.textContent = m; t.classList.add('show');
    clearTimeout(t._t); t._t = setTimeout(function () { t.classList.remove('show'); }, 2600);
  }
  function api(url, opt) {
    return fetch(url, opt).then(function (r) { return r.json(); });
  }
  function post(url, body) {
    return api(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}) });
  }

  var S = { step: 1, effects: [], cats: [], cat: '全部', q: '', sel: [], user: null,
    cfg: null, token: '', photos: [], slug: '', theme: 'aurora', published: false };
  try { S.sel = JSON.parse(localStorage.getItem('starlit_sel') || '[]'); } catch (e) { S.sel = []; }
  function saveSel() { localStorage.setItem('starlit_sel', JSON.stringify(S.sel)); }

  /* ---------------- 星空 ---------------- */
  (function sky() {
    var c = $('#sky'), x = c.getContext('2d'), W, H, pts = [];
    function size() {
      var d = devicePixelRatio || 1; c.width = innerWidth * d; c.height = innerHeight * d;
      x.setTransform(d, 0, 0, d, 0, 0); W = innerWidth; H = innerHeight; pts = [];
      for (var i = 0; i < 120; i++) pts.push({ x: Math.random() * W, y: Math.random() * H,
        r: Math.random() * 1.5 + .25, s: Math.random() * .3 + .06, a: Math.random() * 6.28 });
    }
    size(); addEventListener('resize', size);
    (function loop() {
      x.clearRect(0, 0, W, H);
      for (var i = 0; i < pts.length; i++) {
        var p = pts[i]; p.y += p.s; p.a += .01; if (p.y > H + 5) p.y = -5;
        x.beginPath(); x.arc(p.x + Math.sin(p.a) * 8, p.y, p.r, 0, 6.29);
        x.fillStyle = 'rgba(233,201,143,' + (.18 + .42 * (.5 + .5 * Math.sin(p.a))).toFixed(2) + ')'; x.fill();
      }
      requestAnimationFrame(loop);
    })();
  })();

  /* ---------------- 步骤 ---------------- */
  var PANELS = { 1: '#library', 2: '#create', 3: '#export' };
  function goStep(n, noScroll) {
    S.step = n;
    $$('.panel').forEach(function (p) { if (p.id !== 'mine') p.classList.add('hidden'); });
    $(PANELS[n]).classList.remove('hidden');
    $$('.step').forEach(function (e) {
      var k = +e.dataset.step;
      e.classList.toggle('on', k === n); e.classList.toggle('done', k < n);
    });
    if (!noScroll) setTimeout(function () { $(PANELS[n]).scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 40);
  }
  $$('.step').forEach(function (e) { e.onclick = function () { goStep(+e.dataset.step); }; });
  $('#startBtn').onclick = function () { goStep(1); };
  $$('a[data-nav]').forEach(function (a) { a.onclick = function (e) { e.preventDefault(); goStep(+a.dataset.nav); }; });
  $('#toStep2').onclick = function () {
    if (!S.sel.length) { toast('先挑至少一片星光 ✦'); return; }
    goStep(2); buildMessages(); updateNeed();
    if (!S.user) setTimeout(function () { $('#uName').focus(); }, 500);
  };
  $('#backStep1').onclick = function () { goStep(1); };
  $('#backStep2').onclick = function () { goStep(2); };

  /* ---------------- 特效库 ---------------- */
  function renderCats() {
    var box = $('#cats'); box.innerHTML = '';
    S.cats.forEach(function (c) {
      var b = document.createElement('button');
      b.className = 'chip' + (c === S.cat ? ' on' : ''); b.textContent = c;
      b.onclick = function () { S.cat = c; renderCats(); renderGrid(); };
      box.appendChild(b);
    });
  }
  function renderGrid() {
    var g = $('#grid');
    var list = S.effects.filter(function (x) {
      return (S.cat === '全部' || x.cat === S.cat) &&
        (!S.q || (x.id + x.name + x.cat + x.src + x.path).toLowerCase().indexOf(S.q) >= 0);
    });
    if (!list.length) { g.innerHTML = '<div class="loading">没有找到这片星光</div>'; return; }
    var h = '';
    list.forEach(function (x) {
      var on = S.sel.indexOf(x.id) >= 0;
      h += '<div class="fxcard' + (on ? ' picked' : '') + '" data-id="' + x.id + '">' +
        '<div class="fhead"><span class="fid">' + x.id + '</span>' +
        '<span class="tag">' + esc(x.cat) + '</span>' +
        (x.video ? '<span class="tag v">视频 ' + (x.depMB || 0) + 'MB</span>' : '') +
        '<span class="gap"></span></div>' +
        '<div class="fview" data-url="' + esc(x.url) + '">' +
        '<div class="fph"><div>' + esc(x.name) + '</div>' +
        '<button class="fplay">▶ 看效果</button></div></div>' +
        '<div class="fbody"><div class="fname">' + esc(x.name) + '</div>' +
        '<div class="fneed">✦ 需要：' + esc(x.needs ? x.needs.hint : '几张照片 + 想说的话') + '</div>' +
        '<div class="fmeta">来源：' + esc(x.src) + ' · ' + (x.kb || 0) + ' KB</div></div>' +
        '<div class="ffoot"><button class="fpick' + (on ? ' on' : '') + '">' +
        (on ? '✓ 已选用' : '☐ 选用这个') + '</button>' +
        '<button class="ffull">全屏预览</button></div></div>';
    });
    g.innerHTML = h;
    $$('.fxcard', g).forEach(function (card) {
      var id = card.dataset.id;
      $('.fpick', card).onclick = function () { toggleSel(id, card); };
      $('.ffull', card).onclick = function () { openFx(id); };
      $('.fplay', card).onclick = function () { playFx(card, this); };
    });
  }
  function toggleSel(id, card) {
    var i = S.sel.indexOf(id);
    if (i >= 0) S.sel.splice(i, 1); else {
      if (S.sel.length >= 8) { toast('一封信最多串 8 片星光 ✦'); return; }
      S.sel.push(id);
    }
    saveSel(); renderSelCount();
    if (card) {
      var on = S.sel.indexOf(id) >= 0, b = $('.fpick', card);
      card.classList.toggle('picked', on); b.classList.toggle('on', on);
      b.textContent = on ? '✓ 已选用' : '☐ 选用这个';
    } else renderGrid();
  }
  function renderSelCount() { $('#selcount').textContent = '已选 ' + S.sel.length + ' 个'; }
  function playFx(card, btn) {
    var v = $('.fview', card);
    if (btn.dataset.on === '1') {
      btn.dataset.on = '0'; btn.textContent = '▶ 看效果';
      var f = $('iframe', v); if (f) f.remove(); $('.fph', v).style.display = 'flex'; return;
    }
    btn.dataset.on = '1'; btn.textContent = '■ 停止'; $('.fph', v).style.display = 'none';
    var fr = document.createElement('iframe'); fr.src = v.dataset.url;
    fr.setAttribute('allow', 'autoplay'); fr.loading = 'lazy'; v.appendChild(fr);
  }
  function findFx(id) { return S.effects.filter(function (x) { return x.id === id; })[0]; }
  function openFx(id) {
    var x = findFx(id); if (!x) return;
    $('#mId').textContent = id; $('#mName').textContent = x.name;
    $('#mFrame').src = x.url; $('#fxModal').classList.add('show');
    $('#mPick').textContent = S.sel.indexOf(id) >= 0 ? '✓ 已选用' : '选用这一片';
    $('#mPick').dataset.id = id;
  }
  $('#mClose').onclick = function () {
    $('#fxModal').classList.remove('show'); $('#mFrame').src = 'about:blank';
  };
  $('#mPick').onclick = function () { var id = this.dataset.id; toggleSel(id); openFx(id); };
  $('#clearSel').onclick = function () { S.sel = []; saveSel(); renderSelCount(); renderGrid(); toast('已清空'); };
  $('#q').addEventListener('input', function (e) { S.q = e.target.value.toLowerCase(); renderGrid(); });

  /* ---------------- 账号 ---------------- */
  function refreshCap() { $('#capImg').src = '/api/captcha?t=' + Date.now(); }
  $('#capImg').onclick = refreshCap;
  var authTab = 'reg';
  $$('.tab').forEach(function (t) {
    t.onclick = function () {
      authTab = t.dataset.tab; $$('.tab').forEach(function (z) { z.classList.toggle('on', z === t); });
      $('#authGo').textContent = authTab === 'reg' ? '取 好 名 字' : '回 来 啦';
    };
  });
  $('#authGo').onclick = function () {
    var body = { username: $('#uName').value.trim(), password: $('#uPw').value,
      captcha: $('#capIn').value.trim(), website: $('#hp').value };
    post(authTab === 'reg' ? '/api/register' : '/api/login', body).then(function (j) {
      if (!j.ok) { $('#authMsg').textContent = j.msg || '再试一次'; refreshCap(); return; }
      S.user = j.user; onUser();
    }).catch(function () { $('#authMsg').textContent = '星光走神了，再试一次'; });
  };
  $('#authBtn').onclick = function () {
    if (S.user) { showMine(); return; }
    goStep(2); setTimeout(function () { $('#uName').focus(); refreshCap(); }, 500);
  };
  $('#myBtn').onclick = showMine;
  $('#logoutBtn').onclick = function () { post('/api/logout', {}).then(function () { S.user = null; onUser(); }); };
  function onUser() {
    if (S.user) {
      $('#authBox').classList.add('hidden'); $('#userBar').classList.remove('hidden');
      $('#uShow').textContent = S.user.name; $('#authBtn').textContent = '我的信 ✦';
    } else {
      $('#authBox').classList.remove('hidden'); $('#userBar').classList.add('hidden');
      $('#authBtn').textContent = '登录 / 注册'; refreshCap();
    }
  }
  function requireLogin() {
    if (S.user) return true;
    toast('先给自己取个名字吧 ✦'); goStep(2);
    setTimeout(function () { $('#authBox').scrollIntoView({ behavior: 'smooth', block: 'center' }); $('#uName').focus(); }, 450);
    return false;
  }

  /* ---------------- 主题 / 照片 / 文案 ---------------- */
  $$('.th').forEach(function (b) {
    b.onclick = function () {
      S.theme = b.dataset.t; $$('.th').forEach(function (z) { z.classList.toggle('on', z === b); });
    };
  });
  function updateNeed() {
    var lo = 0, hi = 0, texts = [];
    S.sel.forEach(function (id) {
      var x = findFx(id); if (x && x.needs) { lo = Math.max(lo, x.needs.photos[0]); hi += x.needs.photos[1]; texts.push(x.needs.text); }
    });
    hi = Math.min(hi, 12);
    $('#photoNeed').textContent = '建议 ' + Math.min(lo, 12) + '–' + (hi || 4) + ' 张 · ' + (texts[0] || '想说的话');
  }
  var drop = $('#drop'), fileIn = $('#fileIn');
  drop.onclick = function () { fileIn.click(); };
  ['dragenter', 'dragover'].forEach(function (ev) {
    drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); });
  });
  ['dragleave', 'drop'].forEach(function (ev) {
    drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); });
  });
  drop.addEventListener('drop', function (e) { upload(e.dataTransfer.files); });
  fileIn.onchange = function () { upload(this.files); this.value = ''; };
  function upload(files) {
    if (!requireLogin()) return;
    if (!files || !files.length) return;
    var fd = new FormData();
    Array.prototype.slice.call(files).slice(0, 12).forEach(function (f) { fd.append('files', f); });
    if (S.token) fd.append('token', S.token);
    toast('正在把照片放进星光里…');
    fetch('/api/upload', { method: 'POST', body: fd }).then(function (r) { return r.json(); }).then(function (j) {
      if (!j.ok) { toast(j.msg || '上传失败'); return; }
      S.token = j.token; S.photos = S.photos.concat(j.photos); renderThumbs();
      toast('已放进 ' + S.photos.length + ' 张 ✦');
    }).catch(function () { toast('上传失败，再试一次'); });
  }
  function renderThumbs() {
    var b = $('#thumbs');
    b.innerHTML = S.photos.map(function (p, i) {
      return '<div class="thumb"><img src="' + esc(p.url) + '" alt="照片 ' + (i + 1) + '">' +
        '<button data-n="' + esc(p.name) + '" title="移除">✕</button><span>第 ' + (i + 1) + ' 张</span></div>';
    }).join('');
    $$('.thumb button', b).forEach(function (btn) {
      btn.onclick = function (e) {
        e.stopPropagation(); var n = btn.dataset.n;
        post('/api/remove-photo', { token: S.token, name: n });
        S.photos = S.photos.filter(function (p) { return p.name !== n; }); renderThumbs();
      };
    });
  }
  function buildMessages() {
    var n = Math.max(1, Math.min(S.sel.length, 6)), box = $('#msgList');
    if (box.dataset.built == n && box.children.length) return;
    box.dataset.built = n; box.innerHTML = '';
    for (var i = 0; i < n; i++) {
      var x = findFx(S.sel[i]);
      box.appendChild(msgRow('第 ' + (i + 1) + ' 页 · ' + (x ? x.cat : '星光'),
        x && x.needs ? x.needs.text : '想说的话'));
    }
    box.appendChild(msgRow('写给你的话（会汇成手写信）', '最想说的那一句'));
  }
  function msgRow(lab, ph) {
    var d = document.createElement('div'); d.className = 'msgrow';
    d.innerHTML = '<div class="lab">' + esc(lab) + '</div>' +
      '<textarea maxlength="300" placeholder="' + esc(ph) + '"></textarea>' +
      '<button class="btn ghost tiny ai">✦ 帮我写得更好一点</button>';
    $('.ai', d).onclick = function () { polish($('textarea', d)); };
    return d;
  }
  $('#addMsg').onclick = function () { $('#msgList').appendChild(msgRow('还想说', '再补一句')); };
  var aiTarget = null;
  function polish(ta) {
    aiTarget = ta;
    post('/api/polish', { text: ta.value, to: $('#fTo').value.trim(), tone: '温柔' }).then(function (j) {
      if (!j.ok) { toast(j.msg || '润色失败'); return; }
      var box = $('#aiList');
      box.innerHTML = '<div class="hint">' + (j.mode === 'ai' ? '✦ 由 AI 替你写了三个版本' : '✦ 星笺润色引擎写了三个版本，点击即可采用') + '</div>';
      (j.versions || []).forEach(function (v, i) {
        var o = document.createElement('div'); o.className = 'aiopt';
        o.innerHTML = '<small>' + ['温 柔', '诗 意', '直 白'][i] + '</small>' + esc(v);
        o.onclick = function () { aiTarget.value = v; $('#aiModal').classList.remove('show'); toast('已采用 ✦'); };
        box.appendChild(o);
      });
      $('#aiModal').classList.add('show');
    });
  }
  $('#aiClose').onclick = function () { $('#aiModal').classList.remove('show'); };

  /* ---------------- 预览 / 广告 / 发布 ---------------- */
  $$('.pvbtn').forEach(function (b) {
    b.onclick = function () {
      $$('.pvbtn').forEach(function (z) { z.classList.toggle('on', z === b); });
      $('#pvframe').classList.toggle('desktop', b.dataset.w === 'desktop');
    };
  });
  $('#reloadPv').onclick = function () { $('#pvIframe').src = $('#pvIframe').src; };
  $('#toStep3').onclick = function () {
    if (!requireLogin()) return;
    if (!S.sel.length) { toast('先挑一片星光'); goStep(1); return; }
    var msgs = $$('#msgList textarea').map(function (t) { return t.value.trim(); }).filter(Boolean);
    if (!msgs.length) { toast('至少写一句想说的话 ✦'); return; }
    var body = {
      title: $('#fTitle').value.trim(), to: $('#fTo').value.trim(), from: $('#fFrom').value.trim(),
      theme: S.theme, effects: S.sel, photos: S.photos.map(function (p) { return p.name; }),
      messages: msgs, token: S.token
    };
    toast('正在把星光拼起来…');
    post('/api/works', body).then(function (j) {
      if (!j.ok) { toast(j.msg || '生成失败'); return; }
      S.slug = j.slug; S.published = false; S.token = '';
      $('#pvIframe').src = j.preview;
      $('#adCard').classList.remove('hidden'); $('#doneCard').classList.add('hidden');
      goStep(3); startAd();
    });
  };
  function renderAd() {
    var a = (S.cfg && S.cfg.ad) || { mode: 'none' }, box = $('#adSlot'), h = '';
    if (a.mode === 'sponsor') {
      var sp = a.sponsor || {};
      h = '<div class="lab">✦ &nbsp; 星 光 赞 助 &nbsp; ✦</div>' +
        (sp.link ? '<a href="' + esc(sp.link) + '" target="_blank" rel="noopener nofollow">' : '') +
        (sp.image ? '<img src="' + esc(sp.image) + '" alt="赞助">' : '') +
        '<div style="color:var(--gold);font-size:13px;letter-spacing:.12em">' + esc(sp.title) + '</div>' +
        (sp.link ? '</a>' : '') +
        '<div class="desc">' + esc(sp.desc) + '</div>';
    } else if (a.mode === 'adsense') {
      h = '<div class="lab">✦ &nbsp; 广 告 &nbsp; ✦</div><ins class="adsbygoogle" style="display:block" ' +
        'data-ad-client="' + esc(a.adsense_client) + '" data-ad-slot="' + esc(a.adsense_slot) +
        '" data-ad-format="auto" data-full-width-responsive="true"></ins>';
      try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {}
    } else if (a.mode === 'custom') {
      h = '<div class="lab">✦ &nbsp; 广 告 &nbsp; ✦</div>' + (a.custom_html || '');
    } else {
      h = '<div class="lab">✦ &nbsp; 这 一 页 没 有 广 告 &nbsp; ✦</div>' +
        '<div class="desc">今晚的星光，纯粹送你。</div>';
    }
    box.innerHTML = h;
  }
  function startAd() {
    renderAd();
    var n = 5, btn = $('#publishBtn'), w = $('#adWait');
    btn.disabled = true; w.classList.remove('hidden'); $('#cd').textContent = n;
    clearInterval(window._cd);
    window._cd = setInterval(function () {
      n--; $('#cd').textContent = n;
      if (n <= 0) {
        clearInterval(window._cd); w.innerHTML = '✦ 谢谢你看它一眼，这封信现在可以发光了';
        btn.disabled = false;
      }
    }, 1000);
  }
  $('#publishBtn').onclick = function () {
    if (!S.slug) return;
    post('/api/publish', { slug: S.slug, ad_seen: true }).then(function (j) {
      if (!j.ok) { toast(j.msg || '发布失败'); return; }
      S.published = true;
      $('#shareUrl').value = location.origin + j.share;
      $('#adCard').classList.add('hidden'); $('#doneCard').classList.remove('hidden');
      $('#doneCard').scrollIntoView({ behavior: 'smooth', block: 'center' });
      toast('发布成功 ✦');
    });
  };
  $('#copyBtn').onclick = function () {
    var i = $('#shareUrl'); i.select(); i.setSelectionRange(0, 99999);
    try {
      if (navigator.clipboard) navigator.clipboard.writeText(i.value);
      else document.execCommand('copy');
      toast('链接已复制，去发给 TA 吧 ✦');
    } catch (e) { toast('长按输入框复制'); }
  };
  $('#openBtn').onclick = function () { window.open($('#shareUrl').value, '_blank'); };
  $('#againBtn').onclick = function () {
    S.slug = ''; S.photos = []; S.token = ''; renderThumbs(); goStep(1);
  };

  /* ---------------- 我的信 ---------------- */
  function showMine() {
    if (!S.user) { toast('先给自己取个名字吧 ✦'); goStep(2); return; }
    $$('.panel').forEach(function (p) { p.classList.add('hidden'); });
    $('#mine').classList.remove('hidden');
    $('#mine').scrollIntoView({ behavior: 'smooth' });
    api('/api/me').then(function (j) {
      var box = $('#myList');
      if (!j.works || !j.works.length) { box.innerHTML = '<div class="loading">还没有写过信，去写第一封吧 ✦</div>'; return; }
      box.innerHTML = j.works.map(function (w) {
        return '<div class="myitem"><b>' + esc(w.title) + '</b>' +
          '<span class="st">' + (w.published ? '已发布' : '草稿') + '</span>' +
          '<span style="color:var(--dim);font-size:11px">被打开 ' + w.views + ' 次</span>' +
          '<span class="gap"></span><a href="/p/' + esc(w.slug) + '" target="_blank">打开 ↗</a>' +
          '<button class="btn ghost tiny del" data-s="' + esc(w.slug) + '">删除</button></div>';
      }).join('');
      $$('.del', box).forEach(function (b) {
        b.onclick = function () {
          if (!confirm('确定删掉这封信吗？')) return;
          fetch('/api/works/' + b.dataset.s, { method: 'DELETE' }).then(function () { showMine(); });
        };
      });
    });
  }

  /* ---------------- 启动 ---------------- */
  Promise.all([api('/api/config'), api('/api/effects'), api('/api/me')]).then(function (r) {
    S.cfg = r[0].cfg; S.effects = r[1].items || [];
    S.cats = ['全部'].concat((r[1].cats || []));
    S.sel = S.sel.filter(function (id) { return S.effects.some(function (x) { return x.id === id; }); });
    saveSel(); S.user = r[2].user;
    renderCats(); renderSelCount(); renderGrid(); onUser(); buildMessages(); updateNeed();
    goStep(1, true);
  }).catch(function () {
    $('#grid').innerHTML = '<div class="loading">星光暂时没连上，刷新一下试试</div>';
  });
})();
