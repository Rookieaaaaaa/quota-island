/* 浏览器预览用的假数据：只在没有 pywebview 桥时生效 */
window.__MOCK__ = (() => {
  const now = Date.now();
  const H = 3600 * 1000, D = 24 * H;

  const providers = [
    {
      id: 'stepfun', name: '阶跃星辰 StepFun', desc: 'Step Plan 套餐额度 + 账户余额', badge: '阶',
      color: '#4c7dff', color2: '#8b5cf6', palette: ['#4c7dff'],
      fields: [{ key: 'api_key', label: 'API Key', secret: true, required: true, env: 'STEPFUN_API_KEY', placeholder: '留空则读取环境变量 STEPFUN_API_KEY', default: '' }],
    },
    {
      id: 'opencode-go', name: 'opencode-go', desc: 'OpenCode Go 订阅 · 5小时 / 每周 / 每月 三档限额', badge: 'OC',
      color: '#2dd4bf', color2: '#38bdf8', palette: ['#2dd4bf', '#38bdf8', '#818cf8'],
      fields: [{ key: 'api_key', label: 'Go API Key', secret: true, required: true, env: 'OPENCODE_GO_API_KEY', placeholder: '留空则读取环境变量 OPENCODE_GO_API_KEY', default: '' }],
    },
    {
      id: 'deepseek', name: 'DeepSeek', desc: 'API 账户余额', badge: 'DS',
      color: '#4d6bfe', color2: '#7c9cff', palette: ['#4d6bfe'],
      fields: [{ key: 'api_key', label: 'API Key', secret: true, required: true, env: 'DEEPSEEK_API_KEY', placeholder: '留空则读取环境变量 DEEPSEEK_API_KEY', default: '' }],
    },
  ];

  const instances = [
    { id: 'stepfun', type: 'stepfun', name: 'StepFun', enabled: true, has_plugin: true, secret_keys: [], options: {} },
    { id: 'opencode-go', type: 'opencode-go', name: 'opencode-go', enabled: true, has_plugin: true, secret_keys: [], options: {} },
  ];

  const results = {
    stepfun: {
      id: 'stepfun', type: 'stepfun', ok: true, plan: 'Token-Pro-年付-官方原价', updated_at: now, elapsed_ms: 320,
      metrics: [{
        key: 'plan', label: '套餐额度', kind: 'quota', remaining: 0, total: 8e9, unit: 'Credit',
        remaining_percent: 0, reset_at: now + 12 * D + 9 * H, status: 'exhausted', detail: '',
      }],
      footer: [{ level: 'warn', text: '套餐额度已用尽 · 账户余额 -0.01 元' }],
    },
    'opencode-go': {
      id: 'opencode-go', type: 'opencode-go', ok: true, plan: 'Go 套餐', updated_at: now, elapsed_ms: 410,
      metrics: [
        { key: 'rolling', label: '5 小时', kind: 'quota', remaining: null, total: null, unit: '', remaining_percent: 100, reset_at: now + 4.8 * H, status: 'ok', detail: '' },
        { key: 'weekly', label: '每周', kind: 'quota', remaining: null, total: null, unit: '', remaining_percent: 98, reset_at: now + 2 * D + 17 * H, status: 'ok', detail: '' },
        { key: 'monthly', label: '每月', kind: 'quota', remaining: null, total: null, unit: '', remaining_percent: 99, reset_at: now + 30 * D + 8 * H, status: 'ok', detail: '' },
      ],
      footer: [],
    },
  };

  const config = { refresh_seconds: 300, topmost: true, theme: 'light', compact: false, hover_expand: false, opacity: 0.97 };

  function call(name, ...args) {
    switch (name) {
      case 'bootstrap':
        return {
          instances, config, providers, plugin_errors: [],
          providers_dir: 'C:\\QuotaIsland\\providers', autostart: false, version: '1.2.0',
        };
      case 'refresh':
        return { results, providers, plugin_errors: [], ts: Date.now() };
      case 'fit_window':
        return null;
      case 'set_config':
        Object.assign(config, args[0] || {});
        return config;
      case 'check_update':
        return { ok: true, current: '1.2.0', latest: '1.2.0', update_available: false, tag: 'v1.2.0', name: 'v1.2.0', notes: '', url: '', mode: 'portable', asset: {} };
      case 'apply_update':
        return { ok: false, error: '当前已经是最新版本' };
      case 'open_release':
        return '';
      case 'set_opacity':
        config.opacity = args[0];
        return args[0];
      case 'set_topmost':
        config.topmost = !!args[0];
        return config.topmost;
      case 'autostart_set':
        return !!args[0];
      case 'rescan_plugins':
        return { providers, plugin_errors: [] };
      case 'set_providers_dir':
        return { ok: true, providers_dir: args[0] || 'C:\\QuotaIsland\\providers', providers, plugin_errors: [] };
      case 'pick_providers_dir':
        return { ok: false, cancelled: true };
      case 'add_instance': {
        const p = args[0] || {};
        const meta = providers.find((x) => x.id === p.type);
        instances.push({ id: p.type + '-' + Math.random().toString(16).slice(2, 8), type: p.type, name: p.name || (meta && meta.name) || p.type, enabled: true, has_plugin: true, secret_keys: [], options: {} });
        return { ok: true, instances };
      }
      case 'update_instance':
        return { ok: true, instances };
      case 'delete_instance':
        return { ok: true, instances: instances.filter((i) => i.id !== args[0]) };
      case 'quit':
        return null;
      default:
        return null;
    }
  }

  return { call };
})();
