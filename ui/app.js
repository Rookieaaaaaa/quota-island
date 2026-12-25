/* 额度岛 QuotaIsland · 前端逻辑（纯静态，无框架） */
(() => {
  'use strict';

  /* ───────────── 图标 ───────────── */
  const ICONS = {
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>',
    chev: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>',
    warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.6 2.9 19.4h18.2z"/><path d="M12 10v4.2"/><circle cx="12" cy="17" r=".7" fill="currentColor"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    dots: '<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    chevDown: '<svg class="sel-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 12.5l5 5 10-11"/></svg>',
  };

  /* ───────────── 状态 ───────────── */
  const state = {
    mode: 'live',
    view: 'main',
    instances: [],
    providers: [],
    pluginErrors: [],
    results: {},
    config: {},
    autostart: false,
    providersDir: '',
    version: '2.0',
    update: { checking: false, updating: false, available: false, latest: '', notes: '', url: '', error: '', message: '', mode: '' },
    lastTs: 0,
    refreshSeconds: 300,
    refreshing: false,
    menuFor: null,
    confirmDel: null,
    // 添加/编辑表单
    editing: null,
    addType: null,
    secretKeys: [],
    firstFit: true,
    arcPrev: {},    // 每个额度环上次的剩余比例（首次出现从 100% 往下滚）
    cntPrev: {},    // 圆心百分比上次的值（数字滚动起点）
    replayAt: null, // 从胶囊展开时：延迟多少 ms 重播「使用动画」
  };

  window.__setOpacity = (v) => {
    const n = Math.max(0, Math.min(1, Number(v)));
    document.documentElement.style.opacity = Number.isFinite(n) ? String(n) : '1';
  };
  window.__updateState = (payload) => {
    state.update = { ...state.update, ...(payload || {}) };
    if (payload && 'update_available' in payload) state.update.available = !!payload.update_available;
    updateUpdateUI();
    if (payload && payload.update_available) toast('发现新版本 v' + payload.latest + '，可在设置中更新');
  };

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ───────────── 桥 ───────────── */
  const mockRequested = /(\?|&)mock=1/.test(location.search);

  function bridgeReady() {
    return new Promise((resolve) => {
      const ok = () => !!(window.pywebview && window.pywebview.api && typeof window.pywebview.api.bootstrap === 'function');
      if (ok()) return resolve('live');
      let done = false;
      const finish = (m) => { if (!done) { done = true; resolve(m); } };
      window.addEventListener('pywebviewready', () => { if (ok()) finish('live'); });
      let tries = 0;
      const timer = setInterval(() => {
        if (ok()) { clearInterval(timer); finish('live'); return; }
        tries += 1;
        // 在 webview 里（window.pywebview 已存在）耐心等桥注入；纯浏览器 2 秒后走 mock/提示
        const limit = window.pywebview ? 600 : 20;
        if (tries > limit) { clearInterval(timer); finish(mockRequested && window.__MOCK__ ? 'mock' : 'none'); }
      }, 100);
    });
  }

  function call(name, ...args) {
    if (state.mode === 'mock') {
      try { return Promise.resolve(window.__MOCK__.call(name, ...args)); }
      catch (e) { return Promise.reject(e); }
    }
    if (!window.pywebview || !window.pywebview.api) return Promise.reject(new Error('bridge 未就绪'));
    try { return window.pywebview.api[name](...args); }
    catch (e) { return Promise.reject(e); }
  }

  // 配置写盘不阻塞动画：连续切换只落最后一次，避免每次点击都跨进程 + 磁盘 IO。
  let pendingConfig = {};
  let configSaveTimer = null;
  let configRevision = 0;
  let morphJob = null;
  function queueConfigSave(patch, delay = 140) {
    const revision = ++configRevision;
    pendingConfig = { ...pendingConfig, ...(patch || {}) };
    if (configSaveTimer) clearTimeout(configSaveTimer);
    configSaveTimer = setTimeout(async () => {
      const next = pendingConfig;
      pendingConfig = {};
      configSaveTimer = null;
      try {
        const cfg = await call('set_config', next);
        if (cfg && revision === configRevision && !morphJob) state.config = cfg;
      } catch (e) { /* 动画优先，配置失败不阻断交互 */ }
    }, delay);
  }

  const errText = (e) => (e && (e.message || e.toString())) || '未知错误';

  /* ───────────── 格式化 ───────────── */
  function fmtPct(v) {
    if (v == null) return '—';
    if (v >= 99.95) return '100%';
    if (v <= 0.05) return '0%';
    return (v < 10 || Math.abs(v - Math.round(v)) > 0.05) ? v.toFixed(1) + '%' : Math.round(v) + '%';
  }

  function fmtNum(n) {
    if (n == null) return '—';
    const a = Math.abs(n);
    const f = (v) => (Math.abs(v - Math.round(v)) < 0.05 ? Math.round(v) : Math.round(v * 10) / 10);
    if (a >= 1e8) return f(n / 1e8) + '亿';
    if (a >= 1e4) return f(n / 1e4) + '万';
    if (a !== 0 && a < 1) return String(Math.round(n * 100) / 100);
    return Math.round(n).toLocaleString('en-US');
  }

  function fmtDate(ms) {
    const d = new Date(ms), n = new Date();
    const p = (x) => String(x).padStart(2, '0');
    const hm = `${p(d.getHours())}:${p(d.getMinutes())}`;
    if (d.toDateString() === n.toDateString()) return `今天 ${hm}`;
    return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${hm}`;
  }

  function deltaText(t) {
    const s = Math.floor((t - Date.now()) / 1000);
    if (s <= 0) return '即将重置';
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    if (d >= 1) return `${d}天${h}时`;
    if (h >= 1) return `${h}时${m}分`;
    if (m >= 1) return `${m}分`;
    return `${sec}秒`;
  }

  /* ───────────── 颜色 / 状态 ───────────── */
  function providerMeta(type) {
    return state.providers.find((p) => p.id === type) || null;
  }

  function paletteOf(m) {
    if (m && Array.isArray(m.palette) && m.palette.length) return m.palette;
    return [m ? m.color : '#6b7280', m ? m.color2 : '#94a3b8'];
  }

  function rowColor(x, m, i) {
    if (x.status === 'exhausted') return '#ff6b6b';
    if (x.status === 'low') return '#f5a524';
    const p = paletteOf(m);
    return p[(i || 0) % p.length];
  }

  /* ───────────── 卡片片段 ───────────── */
  function headHTML(inst, m, sub) {
    const name = esc(inst.name || (m ? m.name : inst.type));
    const badge = esc(m ? m.badge : '?');
    return `
    <div class="chead">
      <span class="badge${badge.length > 1 ? ' two' : ''}">${badge}</span>
      <div class="chi">
        <div class="cname">${name}</div>
        <div class="csub">${esc(sub || '')}</div>
      </div>
      <button class="more${state.menuFor === inst.id ? ' active' : ''}" data-act="menu" data-id="${esc(inst.id)}" title="更多" aria-label="${state.menuFor === inst.id ? '关闭菜单' : '更多操作'}" aria-expanded="${state.menuFor === inst.id}" aria-controls="menu-${esc(inst.id)}">${state.menuFor === inst.id ? ICONS.close : ICONS.dots}</button>
    </div>`;
  }

  function menuHTML(inst) {
    if (state.menuFor !== inst.id) return '';
    return `<div class="menu" id="menu-${esc(inst.id)}" role="menu">
      <button data-act="edit" data-id="${esc(inst.id)}" role="menuitem">编辑</button>
      <button class="danger" data-act="del" data-id="${esc(inst.id)}" role="menuitem">删除</button>
    </div>`;
  }

  function setMoreState(button, open) {
    if (!button) return;
    button.classList.toggle('active', open);
    button.setAttribute('aria-expanded', String(open));
    button.setAttribute('aria-label', open ? '关闭菜单' : '更多操作');
    button.innerHTML = open ? ICONS.close : ICONS.dots;
    const card = button.closest('.card');
    if (card) card.classList.toggle('menu-open', open);
  }

  function closeMenus() {
    const had = !!state.menuFor;
    state.menuFor = null;
    document.querySelectorAll('.card .more').forEach((button) => setMoreState(button, false));
    document.querySelectorAll('.card .menu').forEach((menu) => menu.remove());
    return had;
  }

  function toggleMenu(id) {
    closeConfirms();
    if (state.menuFor === id) {
      closeMenus();
      return;
    }
    closeMenus();
    const inst = state.instances.find((item) => item.id === id);
    const button = [...document.querySelectorAll('.card .more')].find((item) => item.dataset.id === id);
    const card = button && button.closest('.card');
    if (!inst || !card) return;
    state.menuFor = id;
    const holder = document.createElement('div');
    holder.innerHTML = menuHTML(inst);
    if (holder.firstElementChild) card.appendChild(holder.firstElementChild);
    setMoreState(button, true);
  }

  function closeConfirms() {
    const had = !!state.confirmDel;
    state.confirmDel = null;
    document.querySelectorAll('.card .confirm').forEach((confirm) => confirm.remove());
    return had;
  }

  function askDelete(id) {
    closeMenus();
    closeConfirms();
    const inst = state.instances.find((item) => item.id === id);
    const button = [...document.querySelectorAll('.card .more')].find((item) => item.dataset.id === id);
    const card = button && button.closest('.card');
    if (!inst || !card) return;
    state.confirmDel = id;
    const holder = document.createElement('div');
    holder.innerHTML = confirmHTML(inst);
    if (holder.firstElementChild) card.appendChild(holder.firstElementChild);
  }

  function cancelDelete(id) {
    if (state.confirmDel !== id) return;
    closeConfirms();
  }

  function confirmHTML(inst) {
    if (state.confirmDel !== inst.id) return '';
    return `<div class="confirm"><span>删除「${esc(inst.name)}」？</span>
      <button data-act="del-no">取消</button>
      <button class="yes" data-act="del-yes" data-id="${esc(inst.id)}">删除</button>
    </div>`;
  }

  function ringSVG(uid, metrics, m, idKey) {
    const n = Math.max(1, metrics.length);
    const sw = n === 1 ? 10 : n === 2 ? 8 : 5.5;
    const step = sw + 3.2;
    const r0 = 50 - 4 - sw / 2;
    let defs = '', body = '';
    metrics.forEach((x, i) => {
      const r = r0 - i * step;
      const c = 2 * Math.PI * r;
      const frac = x.remaining_percent == null ? 0 : Math.max(0, Math.min(100, x.remaining_percent)) / 100;
      const col = rowColor(x, m, i);
      const pkey = `${idKey || uid}|${x.key || i}`;
      let start = state.arcPrev[pkey];
      if (start == null) start = 1;   // 首次出现：从 100% 满环开始往下滚到当前值
      state.arcPrev[pkey] = frac;
      const startOff = (c * (1 - start)).toFixed(2);
      const targetOff = (c * (1 - frac)).toFixed(2);
      const zero = frac <= 0.001 ? ' data-zero="1"' : '';
      body += `<circle cx="50" cy="50" r="${r.toFixed(2)}" fill="none" stroke="rgba(255,255,255,.075)" stroke-width="${sw}"/>`;
      if (frac > 0.001 || start > 0.001) {
        if (n === 1) {
          const gid = `rg-${uid}-${i}`;
          const c2 = (m && m.color2) || col;
          defs += `<linearGradient id="${gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${col}"/><stop offset="1" stop-color="${c2}"/></linearGradient>`;
          body += `<circle class="arc" cx="50" cy="50" r="${r.toFixed(2)}" fill="none" stroke="url(#${gid})" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${c.toFixed(2)}" style="stroke-dashoffset:${startOff}" data-off="${targetOff}"${zero} transform="rotate(-90 50 50)"/>`;
        } else {
          // 多环：平头弧 + 末端圆点（外环先滚、内环错峰跟上；圆点等弧到位才出现）
          body += `<circle class="arc" cx="50" cy="50" r="${r.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${c.toFixed(2)}" style="stroke-dashoffset:${startOff};transition-delay:${i * 110}ms" data-off="${targetOff}"${zero} transform="rotate(-90 50 50)"/>`;
          if (frac > 0.001) {
            const ang = (-90 + 360 * frac) * Math.PI / 180;
            body += `<circle class="knob" style="animation-delay:${(1.22 + i * 0.11).toFixed(2)}s" cx="${(50 + r * Math.cos(ang)).toFixed(2)}" cy="${(50 + r * Math.sin(ang)).toFixed(2)}" r="${(sw / 2).toFixed(2)}" fill="${col}"/>`;
          }
        }
      }
    });
    return `<svg viewBox="0 0 100 100" aria-hidden="true"><defs>${defs}</defs>${body}</svg>`;
  }

  function centerFor(metrics, m, idKey) {
    const pcts = metrics.filter((x) => x.remaining_percent != null);
    if (pcts.length) {
      const worst = pcts.reduce((a, b) => (b.remaining_percent < a.remaining_percent ? b : a));
      const col = rowColor(worst, m, metrics.indexOf(worst));
      const v = fmtPct(worst.remaining_percent).replace('%', '');
      const lab = pcts.length > 1 ? '最低' : '剩余';
      const pkey = `${idKey || ''}|${worst.key || ''}`;
      let from = state.cntPrev[pkey];
      if (from == null) from = 100;   // 首次出现：数字从 100% 滚下来
      state.cntPrev[pkey] = worst.remaining_percent;
      const shown = (entered && state.replayAt == null) ? v : String(Math.round(from));   // 动画播之前先静态显示起点值
      return `<b data-v="${worst.remaining_percent}" data-v0="${from}" style="color:${col}">${shown}<i>%</i></b><small>${lab}</small>`;
    }
    const b = metrics[0];
    if (b && b.remaining != null) {
      const num = Math.round(b.remaining * 100) / 100;
      return `<b>${num}</b><small>${esc(b.unit || '余额')}</small>`;
    }
    return '<b>—</b>';
  }

  function pctLabel(x) {
    if (x.remaining_percent == null) {
      return x.remaining != null ? fmtNum(x.remaining) : '—';
    }
    if (x.remaining_percent <= 0.05) return '剩 0%';
    return '剩 ' + fmtPct(x.remaining_percent);
  }

  function subHTML(x) {
    const bits = [];
    if (x.remaining != null && x.total != null) {
      bits.push(`${fmtNum(x.remaining)} / ${fmtNum(x.total)} ${x.unit || ''}`.trim());
    } else if (x.remaining != null) {
      bits.push(`${Math.round(x.remaining * 100) / 100} ${x.unit || ''}`.trim());
    }
    if (x.detail) bits.push(x.detail);
    if (x.reset_at) bits.push(`${fmtDate(x.reset_at)} 重置`);
    let h = bits.map(esc).join(' · ');
    if (x.reset_at) h += ` · <b class="cd" data-t="${x.reset_at}">${deltaText(x.reset_at)}</b>`;
    return h;
  }

  function rowsHTML(metrics, m) {
    return metrics.map((x, i) => `
      <div class="row" style="--rc:${rowColor(x, m, i)}">
        <span class="rdot"></span>
        <span class="rlab">${esc(x.label)}</span>
        <span class="rpct">${pctLabel(x)}</span>
        <div class="rsub">${subHTML(x)}</div>
      </div>`).join('');
  }

  /* ───────────── 卡片 ───────────── */
  function cardHTML(inst, idx) {
    const m = providerMeta(inst.type);
    const res = state.results[inst.id];
    const style = `--c:${m ? m.color : '#6b7280'};--c2:${m ? m.color2 : '#94a3b8'};animation-delay:${Math.min(idx, 6) * 45}ms`;
    let body;
    if (!res) body = loadingBody(inst, m, idx);
    else if (!res.ok) body = errorBody(inst, m, res);
    else body = okBody(inst, m, idx, res);
    return `<article class="card" style="${style}">${body}${menuHTML(inst)}${confirmHTML(inst)}</article>`;
  }

  function loadingBody(inst, m, idx) {
    const c = m ? m.color : '#6b7280';
    return `${headHTML(inst, m, m ? m.desc : '缺少插件')}
    <div class="cbody">
      <div class="ringbox">
        <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,255,255,.075)" stroke-width="8"/></svg>
        <div class="ringcenter"><b class="pulse" style="font-size:13px">读取中</b></div>
      </div>
      <div class="rows">
        <div class="row" style="--rc:${c}">
          <span class="rdot pulse"></span>
          <span class="rlab">正在查询厂商接口…</span><span class="rpct"></span>
          <div class="rsub">首次读取一般 1 秒内完成</div>
        </div>
      </div>
    </div>`;
  }

  function errorBody(inst, m, res) {
    const sub = (m ? m.name : inst.type);
    return `${headHTML(inst, m, sub)}
    <div class="cbody">
      <div class="ringbox">
        <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,107,107,.22)" stroke-width="8"/></svg>
        <div class="ringcenter"><b style="color:#ff6b6b;font-size:18px">!</b><small>失败</small></div>
      </div>
      <div class="rows">
        <div class="row" style="--rc:#ff6b6b">
          <span class="rdot"></span>
          <span class="rlab">读取失败</span><span class="rpct"></span>
          <div class="rsub">${esc(res.error || '未知错误')}</div>
        </div>
      </div>
    </div>
    <div class="cfoot bad">
      <span class="ic">${ICONS.warn}</span><span>${esc(res.error || '未知错误')}</span>
      <span class="retry" data-act="retry">重试</span>
    </div>`;
  }

  function okBody(inst, m, idx, res) {
    const metrics = Array.isArray(res.metrics) ? res.metrics : [];
    const uid = 'c' + idx;
    let cbody;
    if (!metrics.length) {
      cbody = `<div class="cbody"><div class="rows">
        <div class="row" style="--rc:${m ? m.color : '#889'}">
          <span class="rdot"></span><span class="rlab">没有额度数据</span><span class="rpct"></span>
          <div class="rsub">插件返回了空结果</div>
        </div></div></div>`;
    } else {
      cbody = `<div class="cbody">
        <div class="ringbox${metrics.length >= 3 ? ' dense' : ''}">
          ${ringSVG(uid, metrics, m, res.id)}
          <div class="ringcenter">${centerFor(metrics, m, res.id)}</div>
        </div>
        <div class="rows">${rowsHTML(metrics, m)}</div>
      </div>`;
    }
    const foots = (res.footer || []).map((f) => {
      const lv = f.level === 'warn' ? 'warn' : (f.level === 'bad' ? 'bad' : 'info');
      return `<div class="cfoot ${lv}">${lv === 'info' ? '' : `<span class="ic">${ICONS.warn}</span>`}<span>${esc(f.text)}</span></div>`;
    }).join('');
    return `${headHTML(inst, m, res.plan || (m ? m.name : ''))}${cbody}${foots}`;
  }

  function applyTheme() {
    const t = (state.config && state.config.theme === 'dark') ? 'dark' : 'light';
    document.documentElement.dataset.theme = t;
  }

  /* ───────────── 极简显示（灵动岛胶囊） ───────────── */
  function miniRingSVG(pct, col) {
    const r = 8, c = 2 * Math.PI * r;
    const f = pct == null ? 0 : Math.max(0, Math.min(100, pct)) / 100;
    let arc = '';
    if (pct != null && f > 0.004) {
      arc = `<circle class="arcm" cx="10" cy="10" r="${r}" fill="none" stroke="${col}" stroke-width="3" stroke-linecap="round" stroke-dasharray="${c.toFixed(2)}" stroke-dashoffset="${(c * (1 - f)).toFixed(2)}" transform="rotate(-90 10 10)"/>`;
    }
    return `<svg viewBox="0 0 20 20"><circle class="itrk" cx="10" cy="10" r="${r}" fill="none" stroke="rgba(255,255,255,.16)" stroke-width="3"/>${arc}</svg>`;
  }

  function islandSeg(inst) {
    const m = providerMeta(inst.type);
    const res = state.results[inst.id];
    let pct = null, status = '', text = '…', tip = inst.name || inst.type;
    if (res && res.ok) {
      const pcts = (res.metrics || []).filter((x) => x.remaining_percent != null);
      if (pcts.length) {
        const worst = pcts.reduce((a, b) => (b.remaining_percent < a.remaining_percent ? b : a));
        pct = worst.remaining_percent;
        status = worst.status || '';
        text = fmtPct(pct);
        if (worst.reset_at) tip += ` · ${fmtDate(worst.reset_at)} 重置`;
      } else if (res.metrics && res.metrics[0] && res.metrics[0].remaining != null) {
        const mm = res.metrics[0];
        text = `${Math.round(mm.remaining * 100) / 100}${mm.unit || ''}`;
        tip += ` · ${mm.label || ''} ${text}`;
      }
    } else if (res && !res.ok) {
      text = '失败';
      status = 'exhausted';
    }
    const col = rowColor({ status }, m, 0);
    const cls = status === 'exhausted' ? ' dead' : (status === 'low' ? ' low' : '');
    return `<span class="iseg${cls}" style="--rc:${col}" title="${esc(tip)}">
      <span class="iring">${miniRingSVG(pct, col)}</span>
      <span class="iname">${esc(inst.name || (m ? m.name : inst.type))}</span>
      <span class="ival">${esc(text)}</span>
    </span>`;
  }

  function compactHTML() {
    if (!state.instances.length) {
      return `<div class="island pywebview-drag-region" data-act="expand" title="点击展开 · 尚未配置额度源">
        <span class="iseg"><span class="iname">＋ 配置额度源</span></span></div>`;
    }
    const segs = state.instances.map(islandSeg).join('<span class="isep"></span>');
    return `<div class="island pywebview-drag-region" data-act="expand" title="点击展开 · 按住可拖动">${segs}</div>`;
  }

  function emptyHTML() {
    return `<div class="empty">
      <div class="orb">${ICONS.plus}</div>
      <div>还没有要监控的额度源</div>
      <button class="btn primary" data-act="open-add">添加额度源</button>
    </div>`;
  }

  /* ───────────── 添加 / 编辑视图 ───────────── */
  function addHTML() {
    const editing = !!state.editing;
    const title = editing ? '编辑额度源' : '添加额度源';
    let body;
    if (!state.addType) {
      const list = state.providers.map((p) => `
        <button class="pitem" data-act="pick" data-type="${esc(p.id)}" style="--c:${p.color};--c2:${p.color2}">
          <span class="badge sm${p.badge.length > 1 ? ' two' : ''}" style="--c:${p.color};--c2:${p.color2}">${esc(p.badge)}</span>
          <span class="chi"><div class="cname">${esc(p.name)}</div><div class="csub">${esc(p.desc || p.id)}</div></span>
          <span class="chev">${ICONS.chev}</span>
        </button>`).join('');
      body = `${state.providers.length ? `<div class="plist">${list}</div>` : '<div class="empty"><div class="orb">?</div>providers/ 里还没有插件</div>'}
        <div class="hint">插件都在 providers/ 目录：一个 .py 就是一个厂商，放进去、或者删掉，都会即时生效（热插拔）。</div>`;
    } else {
      const meta = providerMeta(state.addType);
      const cur = editing ? state.instances.find((i) => i.id === state.editing) : null;
      if (!meta) {
        body = `<div class="cfoot bad" style="margin:0;padding:0;border:0"><span class="ic">${ICONS.warn}</span>
          <span>找不到插件 providers/${esc(state.addType)}.py，无法编辑，只能删除这个额度源。</span></div>
          <div class="btnrow"><button class="btn ghost" data-act="back">返回</button></div>`;
      } else {
        const fields = meta.fields.map((f) => fieldHTML(f, cur)).join('');
        body = `
          <div class="field">
            <label>显示名称</label>
            <input class="input" data-k="__name" value="${esc(cur ? cur.name : meta.name)}" placeholder="卡片上显示的名字" spellcheck="false">
          </div>
          ${fields}
          <div class="btnrow">
            <button class="btn ghost" data-act="back">取消</button>
            <button class="btn primary" data-act="submit">${editing ? '保存' : '添加并读取'}</button>
          </div>`;
      }
    }
    const step = state.editing ? '' : (state.addType ? '<small class="vstep">填写信息</small>' : '<small class="vstep">选择厂商</small>');
    return `<div class="vhead"><button class="icon sm" data-act="back">${ICONS.back}</button><div class="vtitle">${title}${step}</div></div>
      <div class="vbody">${body}</div>`;
  }

  function fieldHTML(f, cur) {
    const has = state.editing && state.secretKeys.includes(f.key);
    const saved = (!f.secret && cur && cur.options) ? (cur.options[f.key] || '') : '';
    let ph;
    if (f.secret) {
      ph = has ? '已保存 · 留空则不修改' : (f.env ? `留空则读取环境变量 ${f.env}` : (f.placeholder || '粘贴密钥'));
    } else {
      ph = f.placeholder || f.default || '';
    }
    const hint = f.secret
      ? (has ? '密钥已存在 secrets.json；输入新值会覆盖' : (f.env ? `会读取 ${f.env}，也可以直接粘贴覆盖` : '保存到本地 secrets.json'))
      : '';
    return `<div class="field">
      <label for="fld-${esc(f.key)}">${esc(f.label)}</label>
      <input class="input" id="fld-${esc(f.key)}" data-k="${esc(f.key)}" type="${f.secret ? 'password' : 'text'}"
             value="${esc(saved)}" placeholder="${esc(ph)}" autocomplete="off" spellcheck="false">
      ${hint ? `<div class="hint">${esc(hint)}</div>` : ''}
    </div>`;
  }

  /* ───────────── 设置视图 ───────────── */
  function selectHTML(setKey, cur, options) {
    const val = String(cur);
    const hit = options.find((o) => String(o[0]) === val) || options[0];
    return `<div class="sel" data-selset="${esc(setKey)}">
      <button type="button" class="sel-btn" data-selbtn="1">
        <span class="sel-txt">${esc(hit[1])}</span>${ICONS.chevDown}
      </button>
      <div class="sel-pop">
        ${options.map(([v, l]) => `<button type="button" class="sel-opt${String(v) === String(hit[0]) ? ' on' : ''}" data-opt="${esc(v)}" data-selset="${esc(setKey)}">
          <span>${esc(l)}</span><i class="sel-tick">${ICONS.check}</i>
        </button>`).join('')}
      </div>
    </div>`;
  }

  function settingsHTML() {
    const cfg = state.config || {};
    const rs = +cfg.refresh_seconds || 300;
    const opts = [[60, '1 分钟'], [180, '3 分钟'], [300, '5 分钟'], [600, '10 分钟'], [1800, '30 分钟']];
    const plugs = state.providers.map((p) => `
      <div class="plug">
        <span class="badge sm${p.badge.length > 1 ? ' two' : ''}" style="--c:${p.color};--c2:${p.color2}">${esc(p.badge)}</span>
        <span class="pname">${esc(p.name)}</span><span class="pid">${esc(p.id)}</span>
        <span class="pstate">已加载</span>
      </div>`).join('');
    const errs = state.pluginErrors.map((er) => `
      <div class="cfoot bad" style="margin:0 0 4px;padding:0;border:0">
        <span class="ic">${ICONS.warn}</span><span>${esc(er.file)}：${esc(er.error)}</span>
      </div>`).join('');
    return `
    <div class="vhead"><button class="icon sm" data-act="back">${ICONS.back}</button><div class="vtitle">设置</div></div>
    <div class="vbody">
      <div>
        <div class="formrow">
          <div class="fll">自动刷新<small>到点自动向厂商接口读取</small></div>
          ${selectHTML('refresh_seconds', rs, opts)}
        </div>
        <div class="formrow">
          <div class="fll">主题<small>浅色为冰蓝液态玻璃</small></div>
          ${selectHTML('theme', cfg.theme || 'light', [['light', '浅色 · 冰蓝'], ['dark', '深色']])}
        </div>
        <div class="formrow">
          <div class="fll">面板透明度<small id="opVal">${Math.round((cfg.opacity == null ? 0.97 : cfg.opacity) * 100)}%</small></div>
          <input type="range" min="50" max="100" step="1" value="${Math.round((cfg.opacity == null ? 0.97 : cfg.opacity) * 100)}" data-set="opacity">
        </div>
        <div class="formrow">
          <div class="fll">窗口置顶<small>始终显示在其他窗口上方</small></div>
          <button class="sw${cfg.topmost ? ' on' : ''}" data-toggle="topmost" aria-label="窗口置顶"></button>
        </div>
        <div class="formrow">
          <div class="fll">悬停展开<small>鼠标移入胶囊即展开，移出面板自动收起；开启后隐藏「收起」按钮</small></div>
          <button class="sw${cfg.hover_expand ? ' on' : ''}" data-toggle="hover_expand" aria-label="悬停展开"></button>
        </div>
        <div class="formrow">
          <div class="fll">开机自启<small>登录 Windows 后自动启动</small></div>
          <button class="sw${state.autostart ? ' on' : ''}" data-toggle="autostart" aria-label="开机自启"></button>
        </div>
      </div>

      <div class="sect">插件 · 热插拔</div>
      <div class="pathrow">
        <input class="input pathin" data-pdir="1" value="${esc(state.providersDir || '')}" placeholder="留空恢复默认（程序旁的 providers/）" spellcheck="false" title="插件目录，改完按回车生效">
        <button class="btn sm" data-act="pick-pdir" title="选择文件夹">选择…</button>
      </div>
      <div class="hint">一个 .py 就是一个厂商插件；目录可改，留空恢复默认。按回车或失焦生效。</div>
      <div>${plugs || '<div class="hint">还没有发现任何插件</div>'}${errs}</div>
      <div class="btnrow" style="justify-content:flex-start;gap:6px">
        <button class="btn sm" data-act="rescan">重新扫描</button>
        <button class="btn sm" data-act="open-dir">打开插件目录</button>
        <button class="btn sm ghost" data-act="open-template">插件模板</button>
      </div>

      <div class="sect">在线更新</div>
      <div class="update-card">
        <div class="fll">当前版本<small id="upCurrent">v${esc(state.version)}</small></div>
        <button class="btn sm" data-act="check-update">检查更新</button>
      </div>
      <div class="hint" id="upStatus">通过 GitHub Release 检查并下载更新</div>
      <div class="btnrow" id="upActions" hidden>
        <button class="btn ghost sm" data-act="open-release">查看发布页</button>
        <button class="btn primary sm" data-act="apply-update">下载并更新</button>
      </div>
      <div class="btnrow">
        <button class="btn ghost sm" data-act="quit">退出悬浮窗</button>
      </div>
      <div class="hint" style="text-align:center">v${esc(state.version)} · 数据来自各厂商官方接口，只读查询</div>
    </div>`;
  }

  /* ───────────── 渲染 ───────────── */
  let lastViewKey = null;
  let viewJob = null;
  const currentViewKey = () => `${state.view}|${state.editing || ''}|${state.addType || ''}`;

  function paintMain() {
    const main = $('#main');
    if (!main) return null;
    const compact = !!state.config.compact;
    document.documentElement.dataset.compact = compact ? '1' : '0';
    if (state.view === 'add') main.innerHTML = addHTML();
    else if (state.view === 'settings') main.innerHTML = settingsHTML();
    else if (compact) {
      main.innerHTML = compactHTML();
    } else {
      main.innerHTML = state.instances.length
        ? state.instances.map((inst, i) => cardHTML(inst, i)).join('')
        : emptyHTML();
      animateArcs();
    }
    setStamp();
    updateUpdateUI();
    return main;
  }

  function clearViewStyles(app, main) {
    app.style.removeProperty('height');
    main.style.removeProperty('opacity');
    main.style.removeProperty('transform');
  }

  function finishView(job) {
    if (viewJob !== job) return;
    cancelAnimationFrame(job.raf);
    if (job.snapshot) job.snapshot.remove();
    clearViewStyles(job.app, job.main);
    viewJob = null;
    lastFitKey = '';
    if (job.dirty) render();
    else fit(0);
  }

  function transitionView(fitMs) {
    const app = $('#app'), main = $('#main');
    if (!app || !main) return;
    const oldAppRect = app.getBoundingClientRect();
    const oldMainRect = main.getBoundingClientRect();
    const snapshot = document.createElement('div');
    snapshot.className = 'morph-content view-old';
    snapshot.setAttribute('aria-hidden', 'true');
    snapshot.style.left = `${oldMainRect.left - oldAppRect.left}px`;
    snapshot.style.top = `${oldMainRect.top - oldAppRect.top}px`;
    snapshot.style.width = `${oldMainRect.width}px`;
    snapshot.style.height = `${oldMainRect.height}px`;
    const oldMain = main.cloneNode(true);
    oldMain.removeAttribute('id');
    oldMain.classList.add('morph-main');
    snapshot.appendChild(oldMain);
    app.appendChild(snapshot);

    paintMain();
    lastViewKey = currentViewKey();
    const newAppRect = app.getBoundingClientRect();
    const duration = Math.max(160, fitMs || 360) / 1000;
    app.style.height = `${Math.max(oldAppRect.height, newAppRect.height)}px`;
    main.style.opacity = '0';
    main.style.transform = 'translateY(6px)';

    const job = {
      app, main, snapshot, duration,
      target: { left: newAppRect.left, top: newAppRect.top, width: newAppRect.width, height: newAppRect.height },
      started: performance.now(), raf: 0, dirty: false,
    };
    viewJob = job;
    const iw = Math.round(window.innerWidth) || 432;
    call('fit_window', newAppRect.left, newAppRect.top, newAppRect.width, newAppRect.height, 16, duration * 1000, iw).catch(() => {});

    const frame = (now) => {
      if (viewJob !== job) return;
      const t = Math.max(0, (now - job.started) / 1000);
      const out = 1 - easeOutCubic(clamp01(t / 0.18));
      const inP = easeOutCubic(clamp01(t / Math.min(0.26, job.duration)));
      snapshot.style.opacity = out.toFixed(3);
      snapshot.style.transform = `translateY(${(-4 * (1 - out)).toFixed(2)}px)`;
      job.main.style.opacity = inP.toFixed(3);
      job.main.style.transform = `translateY(${(6 * (1 - inP)).toFixed(2)}px)`;
      if (t < job.duration) job.raf = requestAnimationFrame(frame);
      else finishView(job);
    };
    job.raf = requestAnimationFrame(frame);
  }

  function render(fitMs, noEnter, skipFit) {
    if (morphJob) { morphJob.dirty = true; return; }
    if (viewJob) { viewJob.dirty = true; return; }
    syncHoverUI();
    const main = $('#main');
    if (!main) return;
    const nextKey = currentViewKey();
    const viewChanged = lastViewKey !== null && lastViewKey !== nextKey;
    if (viewChanged && !noEnter && !skipFit) {
      transitionView(fitMs);
      return;
    }
    paintMain();
    lastViewKey = nextKey;
    if (!skipFit) fit(fitMs);
  }

  /* ───────────── 灵动岛形变 ───────────── */
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const clamp01 = (v) => Math.max(0, Math.min(1, v));
  const easeOutCubic = (p) => 1 - Math.pow(1 - p, 3);

  // 轻微过冲弹簧：保留回弹手感，但把过冲限制在约 2% 内。
  function springProgress(t, ms) {
    const duration = Math.max(120, ms || 520) / 1000;
    const x = clamp01(t / duration);
    const wn = 8.0, zeta = 0.78;
    const wd = wn * Math.sqrt(1 - zeta * zeta);
    const raw = (v) => 1 - Math.exp(-zeta * wn * v) * (Math.cos(wd * v) + (zeta * wn / wd) * Math.sin(wd * v));
    return raw(x) / raw(1);
  }

  const rectLerp = (a, b, p) => ({
    left: a.left + (b.left - a.left) * p,
    top: a.top + (b.top - a.top) * p,
    width: a.width + (b.width - a.width) * p,
    height: a.height + (b.height - a.height) * p,
  });
  const unionRect = (a, b) => {
    const left = Math.min(a.left, b.left), top = Math.min(a.top, b.top);
    const right = Math.max(a.left + a.width, b.left + b.width);
    const bottom = Math.max(a.top + a.height, b.top + b.height);
    return { left, top, width: right - left, height: bottom - top };
  };
  const resetMorphStyles = (app, main) => {
    ['position', 'left', 'top', 'width', 'height', 'margin', 'transition', 'will-change', 'clip-path', 'border-radius', 'background', 'border-color', 'box-shadow'].forEach((key) => app.style.removeProperty(key));
    ['position', 'left', 'top', 'width', 'height', 'opacity', 'transform', 'filter'].forEach((key) => main.style.removeProperty(key));
  };
  const currentMorphVisual = (app) => {
    if (!morphJob) {
      const rect = app.getBoundingClientRect();
      // 胶囊的 border-radius 是 999px；不夹到半高会把 999 当成起始半径插值，
      // 展开时前半程圆角一直被 clamp 在半高 → 面板像胶囊/椭圆一样鼓出来（圆弧）。
      const raw = parseFloat(getComputedStyle(app).borderTopLeftRadius);
      const fallback = document.documentElement.dataset.compact === '1' ? rect.height / 2 : 16;
      const radius = Math.min(Number.isFinite(raw) ? raw : fallback, rect.width / 2, rect.height / 2);
      return { rect, radius: Math.max(0, radius) };
    }
    const t = Math.max(0, (performance.now() - morphJob.started) / 1000);
    const p = springProgress(t, morphJob.duration);
    const rect = rectLerp(morphJob.from, morphJob.to, p);
    const radius = Math.max(0, Math.min(
      morphJob.fromRadius + (morphJob.toRadius - morphJob.fromRadius) * p,
      rect.width / 2,
      rect.height / 2,
    ));
    return { rect, radius };
  };
  const stopMorph = () => {
    const old = morphJob;
    if (!old) return false;
    cancelAnimationFrame(old.raf);
    if (old.snapshot) old.snapshot.remove();
    morphJob = null;
    resetMorphStyles(old.app, old.main);
    return true;
  };
  const finishMorph = (job) => {
    if (morphJob !== job) return;
    if (job.snapshot) job.snapshot.remove();
    resetMorphStyles(job.app, job.main);
    morphJob = null;
    lastFitKey = '';
    if (job.dirty) render();
    else fit(0);
    window.__mlog = window.__mlog || [];
    window.__mlog.push(['morphEnd', job.compact, Math.round(performance.now())]);
    if (window.__mlog.length > 30) window.__mlog.shift();
  };

  function morphSwap(compact, ms) {
    const app = $('#app'), main = $('#main');
    if (!app || !main) return;
    const durationMs = ms || 520;
    const oldCompact = document.documentElement.dataset.compact === '1';
    const oldStyle = getComputedStyle(app);
    const interrupted = !!morphJob;
    const fromVisual = currentMorphVisual(app);
    stopMorph();
    if (viewJob) {
      cancelAnimationFrame(viewJob.raf);
      if (viewJob.snapshot) viewJob.snapshot.remove();
      clearViewStyles(viewJob.app, viewJob.main);
      viewJob = null;
      lastFitKey = '';
    }
    const oldNatural = app.getBoundingClientRect();

    // 收起时不保留旧面板快照，避免整块面板被 clip-path 裁成“压扁的一条”。
    // 只有展开时保留旧胶囊内容做轻淡出；快速中断也不叠加图层。
    let snapshot = null;
    if (!interrupted && !compact) {
      snapshot = document.createElement('div');
      snapshot.className = 'morph-content';
      snapshot.setAttribute('aria-hidden', 'true');
      const oldTop = app.querySelector('.top');
      if (oldTop && !oldCompact) {
        const top = oldTop.cloneNode(true);
        top.removeAttribute('id');
        top.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
        snapshot.appendChild(top);
      }
      const oldMain = main.cloneNode(true);
      oldMain.removeAttribute('id');
      oldMain.classList.add('morph-main');
      if (oldCompact) { oldMain.style.padding = '0'; oldMain.style.display = 'block'; }
      snapshot.appendChild(oldMain);
    }

    state.view = 'main';
    if (compact) { state.menuFor = null; state.confirmDel = null; }
    if (!compact) {
      state.arcPrev = {};
      state.cntPrev = {};
      state.replayAt = 250;
    }
    render(durationMs, true, true);

    const toRect = app.getBoundingClientRect();
    const toRadius = compact ? Math.ceil(toRect.height / 2) : 16;
    const holder = unionRect(fromVisual.rect, toRect);
    const iw = Math.round(window.innerWidth) || 432;

    // 原生 region 只在展开前和动画结束时立即到位；不再逐帧 SetWindowRgn。
    if (!compact) call('fit_window', toRect.left, toRect.top, toRect.width, toRect.height, toRadius, 0, iw).catch(() => {});

    app.style.position = 'fixed';
    app.style.left = `${holder.left}px`;
    app.style.top = `${holder.top}px`;
    app.style.width = `${holder.width}px`;
    app.style.height = `${holder.height}px`;
    app.style.margin = '0';
    app.style.transition = 'none';
    app.style.willChange = 'clip-path';
    app.style.borderRadius = `${fromVisual.radius}px`;
    if (compact) {
      app.style.background = oldStyle.backgroundImage;
      app.style.borderColor = oldStyle.borderTopColor;
      app.style.boxShadow = oldStyle.boxShadow;
    }

    if (snapshot) {
      snapshot.style.left = `${oldNatural.left - holder.left}px`;
      snapshot.style.top = `${oldNatural.top - holder.top}px`;
      snapshot.style.width = `${oldNatural.width}px`;
      snapshot.style.height = `${oldNatural.height}px`;
      snapshot.style.borderRadius = `${fromVisual.radius}px`;
      app.appendChild(snapshot);
    }

    if (compact) {
      main.style.position = 'absolute';
      main.style.left = `${toRect.left - holder.left}px`;
      main.style.top = `${toRect.top - holder.top}px`;
      main.style.width = `${toRect.width}px`;
      main.style.height = `${toRect.height}px`;
    }
    main.style.opacity = '0';

    const job = {
      app, main, snapshot, compact, duration: durationMs / 1000,
      from: fromVisual.rect, to: toRect, holder,
      fromRadius: fromVisual.radius, toRadius,
      started: performance.now(), raf: 0, dirty: false,
    };
    morphJob = job;
    window.__mlog = window.__mlog || [];
    window.__mlog.push(['morphStart', compact, interrupted, Math.round(performance.now())]);
    if (window.__mlog.length > 30) window.__mlog.shift();

    const frame = (now) => {
      if (morphJob !== job) return;
      const t = Math.max(0, (now - job.started) / 1000);
      const p = springProgress(t, durationMs);
      const rect = rectLerp(job.from, job.to, p);
      const radius = Math.max(0, Math.min(
        job.fromRadius + (job.toRadius - job.fromRadius) * p,
        rect.width / 2,
        rect.height / 2,
      ));
      const localLeft = Math.max(0, rect.left - job.holder.left);
      const localTop = Math.max(0, rect.top - job.holder.top);
      const right = Math.max(0, job.holder.width - localLeft - rect.width);
      const bottom = Math.max(0, job.holder.height - localTop - rect.height);
      app.style.clipPath = `inset(${localTop}px ${right}px ${bottom}px ${localLeft}px round ${radius}px)`;
      app.style.borderRadius = `${radius}px`;

      if (snapshot) {
        const out = 1 - easeOutCubic(clamp01(t / 0.18));
        snapshot.style.opacity = out.toFixed(3);
        snapshot.style.transform = `scale(${(1 + 0.015 * (1 - out)).toFixed(4)})`;
      }
      const inP = easeOutCubic(clamp01((t - 0.02) / 0.20));
      const contentP = clamp01(p);
      main.style.opacity = inP.toFixed(3);
      main.style.transform = `translateY(${((compact ? 1 : -1) * 4 * (1 - contentP)).toFixed(2)}px) scale(${(0.99 + 0.01 * contentP).toFixed(4)})`;
      if (t < job.duration) job.raf = requestAnimationFrame(frame);
      else finishMorph(job);
    };
    job.raf = requestAnimationFrame(frame);
  }

  function morphTo(compact) {
    compact = !!compact;
    window.__mlog = window.__mlog || [];
    window.__mlog.push(['morphTo', compact, Math.round(performance.now())]);
    if (window.__mlog.length > 30) window.__mlog.shift();
    if (state.config.compact === compact && state.view === 'main' && !morphJob) return;
    state.config.compact = compact;
    queueConfigSave({ compact });
    morphSwap(compact, 520);
  }

  /* ───────────── 悬停展开 ───────────── */
  // 开启后：鼠标移入胶囊即展开，移出面板即收起；同时隐藏顶栏的「收起」按钮。
  const hoverExpandOn = () => !!(state.config && state.config.hover_expand);

  function syncHoverUI() {
    const btn = $('#btn-compact');
    if (btn) btn.hidden = hoverExpandOn();
  }

  function onHoverEnter(e) {
    if (!hoverExpandOn() || !state.config.compact) return;
    const t = e.target;
    if (!t || !t.closest || !t.closest('.island')) return;
    morphTo(false);
  }

  function onHoverLeave() {
    if (!hoverExpandOn() || state.config.compact) return;
    morphTo(true);
  }

  /* 额度使用动画：首次出现时圆环从 100% 满环往下滚到当前剩余，圆心数字从 100% 滚下来；
     之后刷新则从上次的值滚到新值。窗口淡入完成后才开播（Python 端调 window.__enter）。 */
  let entered = false;
  let entranceTimer = null;
  let replayTimer = null;

  function runEntranceAnim() {
    requestAnimationFrame(() => requestAnimationFrame(() => {
      $$('.arc').forEach((a) => { if (a.dataset.off != null) a.style.strokeDashoffset = a.dataset.off; });
    }));
    // 目标为 0% 的环：滚到空后把弧隐藏（避免圆头端点留一个小点）
    setTimeout(() => { $$('.arc[data-zero="1"]').forEach((a) => { a.style.opacity = '0'; }); }, 1250);
    $$('.ringcenter b[data-v]').forEach((el) => {
      const target = +el.dataset.v;
      const from = el.dataset.v0 != null ? +el.dataset.v0 : 100;
      const finalTxt = fmtPct(target).replace('%', '');
      const t0 = performance.now();
      const dur = 1150;
      el.innerHTML = `${Math.round(from)}<i>%</i>`;
      const tick = (now) => {
        const p = Math.min(1, (now - t0) / dur);
        if (p >= 1) { el.innerHTML = `${finalTxt}<i>%</i>`; return; }
        const q = p - 1;
        const e = 1 + 2.3 * q * q * q + 1.3 * q * q;   // 轻微回弹
        const val = Math.max(0, Math.min(100, from + (target - from) * e));
        el.innerHTML = `${Math.round(val)}<i>%</i>`;
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
  }

  function animateArcs() {
    if (!entered) return;   // 还没露面：弧保持 100% 初始态，等 window.__enter
    if (state.replayAt != null) {   // 从胶囊展开：等窗口展开动画走一段再开播
      const delay = state.replayAt;
      state.replayAt = null;
      clearTimeout(replayTimer);
      replayTimer = setTimeout(runEntranceAnim, delay);
      return;
    }
    runEntranceAnim();
  }

  function setStamp(txt) {
    const el = $('#stamp');
    if (!el) return;
    if (txt) { el.textContent = txt; return; }
    if (state.refreshing) { el.textContent = '刷新中…'; return; }
    if (!state.lastTs) { el.textContent = ''; return; }
    const d = new Date(state.lastTs);
    const p = (n) => String(n).padStart(2, '0');
    el.textContent = `${p(d.getHours())}:${p(d.getMinutes())} 更新`;
  }

  let lastFitKey = '';
  function fit(ms) {
    requestAnimationFrame(() => {
      if (morphJob || viewJob) return;
      const app = document.getElementById('app');
      if (!app) return;
      const b = app.getBoundingClientRect();
      const x = Math.round(b.left), y = Math.round(b.top);
      const w = Math.ceil(b.width), h = Math.ceil(b.height);
      const iw = Math.round(window.innerWidth) || 432;
      const compact = document.documentElement.dataset.compact === '1';
      const r = compact ? Math.ceil(h / 2) : 16;
      const key = `${x},${y},${w}x${h}r${r}`;
      if (key === lastFitKey) return;
      lastFitKey = key;
      const useMs = 0;
      state.firstFit = false;
      call('fit_window', x, y, w, h, r, useMs, iw).catch(() => {});
    });
  }

  function placeWindow() {
    let x = state.config.x, y = state.config.y;
    if (x == null || y == null) {
      const sw = (window.screen && window.screen.availWidth) || 1920;
      const sh = (window.screen && window.screen.availHeight) || 1080;
      x = Math.max(0, Math.round(sw - (window.innerWidth || 432) - 24));
      y = Math.max(0, Math.round(sh * 0.3));
    }
    call('move_window', x, y).catch(() => {});
  }

  let toastTimer = null;
  function toast(msg) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 1900);
  }

  function updateUpdateUI() {
    const dot = $('#updot');
    if (dot) dot.hidden = !state.update.available;
    if (state.view !== 'settings') return;
    const status = $('#upStatus');
    const actions = $('#upActions');
    const applyBtn = $('[data-act="apply-update"]');
    const checkBtn = $('[data-act="check-update"]');
    if (status) {
      if (state.update.updating) status.textContent = state.update.message || '正在更新…';
      else if (state.update.error) status.textContent = state.update.error;
      else if (state.update.available) status.textContent = `发现 v${state.update.latest} · ${state.update.mode === 'installed' ? '安装版' : '便携版'}更新包`;
      else if (state.update.latest) status.textContent = `当前已是最新版本 v${state.version}`;
      else status.textContent = '通过 GitHub Release 检查并下载更新';
    }
    if (actions) actions.hidden = !state.update.available || state.update.updating;
    if (applyBtn) applyBtn.disabled = state.update.updating;
    if (checkBtn) {
      checkBtn.disabled = state.update.checking || state.update.updating;
      checkBtn.textContent = state.update.checking ? '检查中…' : '检查更新';
    }
  }

  async function checkUpdate(manual = true) {
    if (state.update.checking || state.update.updating) return;
    state.update.checking = true;
    state.update.error = '';
    updateUpdateUI();
    try {
      const result = await call('check_update', false);
      if (result) {
        state.update = { ...state.update, ...result, checking: false };
        state.update.available = !!result.update_available;
      }
    } catch (e) {
      state.update = { ...state.update, checking: false, error: errText(e) };
    }
    updateUpdateUI();
    if (manual && state.update.available) toast('发现新版本 v' + state.update.latest);
  }

  async function applyUpdate() {
    if (state.update.updating || !state.update.available) return;
    state.update.updating = true;
    state.update.error = '';
    state.update.message = '正在下载更新…';
    updateUpdateUI();
    try {
      const result = await call('apply_update');
      if (result && result.ok) state.update = { ...state.update, ...result };
      else throw new Error((result && result.error) || '更新失败');
    } catch (e) {
      state.update = { ...state.update, updating: false, error: errText(e) };
      toast('更新失败：' + errText(e));
    }
    updateUpdateUI();
  }

  async function openRelease() {
    if (!state.update.url) return;
    try { await call('open_release', state.update.url); } catch (e) { /* ignore */ }
  }

  /* ───────────── 刷新 ───────────── */
  let refreshTimer = null;

  async function doRefresh(manual) {
    if (state.refreshing) return;
    state.refreshing = true;
    const btn = $('#btn-refresh');
    if (btn) btn.classList.add('spin');
    setStamp('刷新中…');
    try {
      const res = await call('refresh');
      state.results = (res && res.results) || {};
      if (res && res.providers) state.providers = res.providers;
      if (res && res.plugin_errors) state.pluginErrors = res.plugin_errors;
      if (res && res.ts) state.lastTs = res.ts;
      if (state.view === 'add' && state.addType && !providerMeta(state.addType)) {
        state.addType = null;
      }
    } catch (e) {
      toast('刷新失败：' + errText(e));
    } finally {
      state.refreshing = false;
      if (btn) btn.classList.remove('spin');
      render();
    }
    schedule();
  }

  function schedule() {
    clearTimeout(refreshTimer);
    const sec = Math.max(30, +(state.refreshSeconds || 300));
    refreshTimer = setTimeout(() => doRefresh(false), sec * 1000);
  }

  /* ───────────── 实例操作 ───────────── */
  async function submitInstance() {
    const meta = providerMeta(state.addType);
    if (!meta) return;
    const nameEl = $('[data-k="__name"]');
    const name = nameEl ? nameEl.value.trim() : '';
    const values = {};
    $$('[data-k]').forEach((el) => { if (el.dataset.k !== '__name') values[el.dataset.k] = el.value; });
    const wasEditing = !!state.editing;
    let r;
    try {
      r = wasEditing
        ? await call('update_instance', state.editing, { name, values })
        : await call('add_instance', { type: state.addType, name, values });
    } catch (e) {
      toast('保存失败：' + errText(e));
      return;
    }
    if (!r || !r.ok) { toast((r && r.error) || '保存失败'); return; }
    state.instances = r.instances || state.instances;
    state.view = 'main';
    state.addType = null;
    state.editing = null;
    toast(wasEditing ? '已保存' : '已添加');
    render();
    doRefresh(true);
  }

  async function deleteInstance(id) {
    let r;
    try { r = await call('delete_instance', id); }
    catch (e) { toast('删除失败：' + errText(e)); return; }
    state.confirmDel = null;
    if (r && r.ok) {
      state.instances = r.instances || [];
      delete state.results[id];
      toast('已删除');
      render();
    } else {
      toast((r && r.error) || '删除失败');
    }
  }

  function openAdd() {
    state.view = 'add';
    state.editing = null;
    state.addType = null;
    state.secretKeys = [];
    state.menuFor = null;
    state.confirmDel = null;
    render();
  }

  function openEdit(id) {
    const inst = state.instances.find((i) => i.id === id);
    if (!inst) return;
    state.view = 'add';
    state.editing = id;
    state.addType = inst.type;
    state.secretKeys = inst.secret_keys || [];
    state.menuFor = null;
    state.confirmDel = null;
    render();
  }

  async function setCompact(v) {
    await morphTo(!!v);
  }

  async function applyProvidersDir(path) {
    let r;
    try { r = await call('set_providers_dir', path); }
    catch (e) { toast('设置失败：' + errText(e)); return; }
    if (!r || !r.ok) {
      toast((r && r.error) || '目录不可用');
      render();
      return;
    }
    state.providersDir = r.providers_dir || '';
    state.providers = r.providers || [];
    state.pluginErrors = r.plugin_errors || [];
    toast('插件目录已更新');
    render();
    doRefresh(true);
  }

  async function rescan(silent) {
    let r;
    try { r = await call('rescan_plugins'); }
    catch (e) { if (!silent) toast('扫描失败：' + errText(e)); return; }
    state.providers = (r && r.providers) || [];
    state.pluginErrors = (r && r.plugin_errors) || [];
    if (!silent) {
      toast(`已发现 ${state.providers.length} 个插件` + (state.pluginErrors.length ? `，${state.pluginErrors.length} 个有错误` : ''));
      render();
    }
  }

  async function toggle(key) {
    if (key === 'topmost') {
      const v = !state.config.topmost;
      try { await call('set_topmost', v); } catch (e) { toast(errText(e)); return; }
      state.config.topmost = v;
    } else if (key === 'autostart') {
      const v = !state.autostart;
      try {
        const r = await call('autostart_set', v);
        if (r && r.error) { toast('设置失败：' + r.error); return; }
        state.autostart = (typeof r === 'boolean') ? r : v;
      } catch (e) { toast(errText(e)); return; }
    } else if (key === 'hover_expand') {
      const v = !state.config.hover_expand;
      try {
        const cfg = await call('set_config', { hover_expand: v });
        state.config = (cfg && typeof cfg === 'object') ? { ...state.config, ...cfg } : { ...state.config, hover_expand: v };
      } catch (e) { toast(errText(e)); return; }
      state.config.hover_expand = !!state.config.hover_expand;
    }
    render();
  }

  /* ───────────── 事件 ───────────── */
  let dragStart = null;
  let dragMoved = false;

  function closeSels() { $$('.sel.open').forEach((s) => s.classList.remove('open')); }

  async function applySelect(key, val) {
    if (key === 'refresh_seconds') {
      const v = +val;
      try { state.config = await call('set_config', { refresh_seconds: v }); } catch (err) { /* ignore */ }
      state.refreshSeconds = v;
      setStamp();
      schedule();
      toast(`自动刷新：每 ${v >= 3600 ? (v / 3600) + ' 小时' : (v / 60) + ' 分钟'}`);
      render();
    } else if (key === 'theme') {
      try { state.config = await call('set_config', { theme: val }); } catch (err) { /* ignore */ }
      applyTheme();
      render();
    }
  }

  function onClick(e) {
    const selBtn = e.target.closest('[data-selbtn]');
    if (selBtn) {
      const sel = selBtn.closest('.sel');
      const wasOpen = sel.classList.contains('open');
      closeSels();
      if (!wasOpen) sel.classList.add('open');
      return;
    }
    const optEl = e.target.closest('.sel-opt');
    if (optEl) {
      const key = optEl.dataset.selset, val = optEl.dataset.opt;
      closeSels();
      applySelect(key, val);
      return;
    }

    const tg = e.target.closest('[data-toggle]');
    if (tg) { toggle(tg.dataset.toggle); return; }

    const el = e.target.closest('[data-act]');
    if (!el) {
      closeSels();
      closeMenus();
      closeConfirms();
      return;
    }
    closeSels();
    const act = el.dataset.act;
    const id = el.dataset.id || '';
    if ((act === 'expand' || act === 'toggle-compact') && dragMoved) { dragMoved = false; return; }

    switch (act) {
      case 'refresh': doRefresh(true); break;
      case 'check-update': checkUpdate(true); break;
      case 'apply-update': applyUpdate(); break;
      case 'open-release': openRelease(); break;
      case 'toggle-compact': setCompact(!state.config.compact); break;
      case 'expand': setCompact(false); break;
      case 'open-add': closeMenus(); closeConfirms(); openAdd(); break;
      case 'open-settings':
        closeMenus(); closeConfirms();
        state.view = 'settings'; state.menuFor = null; state.confirmDel = null;
        render();
        rescan(true);
        break;
      case 'back':
        closeMenus(); closeConfirms();
        if (state.view === 'add' && state.addType && !state.editing) { state.addType = null; render(); }
        else { state.view = 'main'; state.addType = null; state.editing = null; render(); }
        break;
      case 'menu': toggleMenu(id); break;
      case 'edit': closeMenus(); closeConfirms(); openEdit(id); break;
      case 'del': askDelete(id); break;
      case 'del-no': cancelDelete(id); break;
      case 'del-yes': deleteInstance(id); break;
      case 'retry': doRefresh(true); break;
      case 'pick':
        state.addType = el.dataset.type; render();
        break;
      case 'submit': submitInstance(); break;
      case 'rescan': rescan(false); break;
      case 'pick-pdir':
        call('pick_providers_dir').then((r) => {
          if (!r || r.cancelled) return;
          if (!r.ok) { toast((r && r.error) || '选择失败'); return; }
          state.providersDir = r.providers_dir || '';
          state.providers = r.providers || [];
          state.pluginErrors = r.plugin_errors || [];
          toast('插件目录已更新');
          render();
          doRefresh(true);
        }).catch(() => {});
        break;
      case 'open-dir':
        call('open_providers_dir').then((r) => { if (r) toast('打开失败：' + r); }).catch(() => {});
        break;
      case 'open-template':
        call('open_plugin_template').then((r) => { if (r) toast('打开失败：' + r); }).catch(() => {});
        break;
      case 'quit':
        call('quit').catch(() => {});
        break;
    }
  }

  async function onChange(e) {
    const t = e.target;
    if (t.dataset && t.dataset.pdir) { applyProvidersDir(t.value.trim()); return; }
    const key = t.dataset && t.dataset.set;
    if (key === 'opacity') {
      const v = (+t.value) / 100;
      try { await call('set_opacity', v); } catch (err) { /* ignore */ }
      state.config.opacity = v;
    }
  }

  function onInput(e) {
    const t = e.target;
    if (t.dataset && t.dataset.set === 'opacity') {
      const el = $('#opVal');
      if (el) el.textContent = t.value + '%';
      try { call('set_opacity', (+t.value) / 100); } catch (err) { /* ignore */ }
    }
  }

  /* ───────────── 启动 ───────────── */
  async function init() {
    window.__mlog = window.__mlog || [];
    window.__mlog.push(['init', Math.round(performance.now())]);
    window.addEventListener('error', (e) => { window.__mlog.push(['err', String(e.message)]); });
    window.addEventListener('unhandledrejection', (e) => { window.__mlog.push(['rej', String(e.reason)]); });
    state.mode = await bridgeReady();
    if (state.mode === 'mock') window.__setOpacity(1);
    document.addEventListener('click', onClick);
    document.addEventListener('change', onChange);
    document.addEventListener('input', onInput);
    document.addEventListener('contextmenu', (e) => e.preventDefault());
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      const hadMenu = closeMenus(), hadConfirm = closeConfirms();
      if (hadMenu || hadConfirm) e.preventDefault();
    });
    document.addEventListener('pointerdown', (e) => { dragStart = [e.clientX, e.clientY]; dragMoved = false; }, true);
    document.addEventListener('pointermove', (e) => {
      if (dragStart && Math.hypot(e.clientX - dragStart[0], e.clientY - dragStart[1]) > 6) dragMoved = true;
    }, true);
    document.addEventListener('mouseover', onHoverEnter);
    document.documentElement.addEventListener('mouseleave', onHoverLeave);
    // 指针离开窗口/页面时 mouseout 的 relatedTarget 为 null（含鼠标移出被裁剪的窗口区域）。
    document.addEventListener('mouseout', (e) => { if (!e.relatedTarget) onHoverLeave(); });
    const topEl = $('.top');
    if (topEl) {
      topEl.addEventListener('dblclick', (e) => {
        if (!e.target.closest('button,select,input,textarea')) morphTo(true);
      });
    }

    if (state.mode === 'none') {
      $('#main').innerHTML = '<div class="empty">窗口桥没有就绪（请用 pythonw app.pyw 启动）</div>';
      return;
    }
    if (state.mode === 'mock') entered = true;   // 浏览器预览：直接播

    try {
      const b = await call('bootstrap');
      state.instances = (b && b.instances) || [];
      state.providers = (b && b.providers) || [];
      state.pluginErrors = (b && b.plugin_errors) || [];
      state.config = (b && b.config) || {};
      state.autostart = !!(b && b.autostart);
      state.providersDir = (b && b.providers_dir) || '';
      state.version = (b && b.version) || '3.0';
      state.refreshSeconds = +(state.config.refresh_seconds || 300);
    } catch (e) {
      toast('初始化失败：' + errText(e));
    }
    applyTheme();
    render();
    placeWindow();
    await doRefresh(true);
    // 等 fit/region 把最终尺寸落到窗口上，再让 Python 端显示（避免露面后再跳大小）
    await new Promise((r2) => requestAnimationFrame(() => requestAnimationFrame(r2)));
    await sleep(160);
    call('window_ready').catch(() => {});

    // 托盘菜单等外部改动后，由 Python 端调用这两个入口
    window.__reload = async () => {
      try {
        const b = await call('bootstrap');
        if (!b) return;
        const oldCompact = !!state.config.compact;
        state.instances = b.instances || [];
        state.providers = b.providers || [];
        state.pluginErrors = b.plugin_errors || [];
        state.config = b.config || {};
        state.autostart = !!b.autostart;
        state.providersDir = b.providers_dir || '';
        state.version = b.version || '3.0';
        state.refreshSeconds = +(state.config.refresh_seconds || 300);
        applyTheme();
        const newCompact = !!state.config.compact;
        if (oldCompact !== newCompact) await morphSwap(newCompact, newCompact ? 430 : 470);
        else render();
      } catch (e) { /* ignore */ }
    };
    window.__refreshNow = () => { doRefresh(true); };
    window.__enter = () => {
      if (document.documentElement.style.opacity === '0') {
        window.__setOpacity(state.config.opacity || 1);
      }
      if (entered) return;
      entered = true;
      clearTimeout(entranceTimer);
      runEntranceAnim();
    };
    entranceTimer = setTimeout(() => { if (window.__enter) window.__enter(); }, 6000);  // 兜底

    setInterval(() => {
      $$('[data-t]').forEach((el) => {
        const t = +el.dataset.t;
        const s = deltaText(t);
        if (el.textContent !== s) el.textContent = s;
      });
    }, 1000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
