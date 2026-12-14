/* ==========================================================================
 * zhixun/static/js/api.js —— 接口访问层（唯一与后端说话的地方）
 *
 * 职责：
 *   1. 把 PROTO_SPEC.md 第 4 节的冻结 HTTP 接口封装成一组函数（路径与名字不改）。
 *   2. 统一超时、统一错误对象 ZX.api.ApiError（含 code / message / status / payload）。
 *   3. 对契约中「未定义具体字段名」的少数响应做宽容解析（pick / asList），
 *      使前端在后端字段微调时不会白屏 —— 见文件末尾注释与交付报告。
 *
 * 依赖：无（原生 fetch）。导出全局 ZX.api。
 * 约定：所有函数返回 Promise；成功 resolve 解析后的 JSON，失败 reject ApiError。
 * ========================================================================== */
(function (global) {
  'use strict';

  var ZX = (global.ZX = global.ZX || {});

  var DEFAULT_TIMEOUT = 12000; /* ms，普通请求 */
  var RUN_TIMEOUT = 30000;     /* ms，沙箱执行类请求（run / intervene） */

  /* ---------------------------------------------------------------- 错误 --- */

  function ApiError(code, message, status, payload) {
    var e = new Error(message || code || '请求失败');
    e.name = 'ApiError';
    e.code = code || 'unknown';
    e.status = status || 0;
    e.payload = payload === undefined ? null : payload;
    return e;
  }

  /** 是否为「未受助测试中 AI 入口关闭」这一可预期错误（403 ai_locked）。 */
  function isAiLocked(err) {
    return !!err && err.code === 'ai_locked';
  }

  /** 面向用户的一句话错误文案（页面 toast 直接可用）。 */
  function describeError(err) {
    if (!err) return '未知错误';
    if (err.code === 'network') return '无法连接后端服务，请确认服务已启动';
    if (err.code === 'timeout') return '请求超时，后端可能正在执行或未响应';
    if (err.code === 'ai_locked') return err.message || '未受助测试进行中，AI 入口已关闭';
    return err.message || ('请求失败（' + (err.code || 'unknown') + '）');
  }

  /* ---------------------------------------------------------------- 核心 --- */

  function request(method, path, body, timeoutMs) {
    var limit = timeoutMs || DEFAULT_TIMEOUT;
    var ctrl = (typeof global.AbortController === 'function') ? new global.AbortController() : null;
    var timer = null;
    var init = {
      method: method,
      headers: { 'Accept': 'application/json' },
      cache: 'no-store',
      credentials: 'same-origin'
    };
    if (body !== undefined && body !== null) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    if (ctrl) {
      init.signal = ctrl.signal;
      timer = global.setTimeout(function () {
        try { ctrl.abort(); } catch (e) { /* 忽略 */ }
      }, limit);
    }

    function done() { if (timer) { global.clearTimeout(timer); timer = null; } }

    return global.fetch(path, init).then(function (res) {
      return res.text().then(function (text) {
        var data = null;
        if (text) { try { data = JSON.parse(text); } catch (e) { data = null; } }
        if (!res.ok) {
          var box = (data && data.error) || {};
          throw ApiError(
            box.code || ('http_' + res.status),
            box.message || ('请求失败（HTTP ' + res.status + '）'),
            res.status, data
          );
        }
        if (data === null) {
          throw ApiError('bad_json', '后端响应不是合法 JSON', res.status, text);
        }
        return data;
      });
    }).catch(function (err) {
      if (err && err.name === 'ApiError') throw err;
      if (err && err.name === 'AbortError') {
        throw ApiError('timeout', '请求超时（>' + limit + 'ms）', 0, null);
      }
      throw ApiError('network', '网络请求失败：' + ((err && err.message) || 'unknown'), 0, null);
    }).then(function (value) {
      done();
      return value;
    }, function (err) {
      done();
      throw err;
    });
  }

  function qs(params) {
    var parts = [];
    Object.keys(params || {}).forEach(function (k) {
      var v = params[k];
      if (v === undefined || v === null || v === '') return;
      parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(String(v)));
    });
    return parts.length ? ('?' + parts.join('&')) : '';
  }

  /* ------------------------------------------------- 宽容取值小工具（内部） --- */

  /** 按候选键名顺序取第一个已定义的值；用于后端字段名微调时的容错。 */
  function pick(obj, names, fallback) {
    if (!obj) return fallback;
    for (var i = 0; i < names.length; i++) {
      var v = obj[names[i]];
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return fallback;
  }

  /** 把可能是数组 / {items:[]} / {list:[]} / 单对象的响应统一成数组。 */
  function asList(data, keys) {
    if (Array.isArray(data)) return data;
    if (!data || typeof data !== 'object') return [];
    var names = keys || ['items', 'list', 'entries', 'events', 'tasks', 'data', 'records'];
    for (var i = 0; i < names.length; i++) {
      if (Array.isArray(data[names[i]])) return data[names[i]];
    }
    return [];
  }

  /* ------------------------------------------------------------ 冻结接口 --- */

  var endpoints = {
    /* GET /api/health */
    health: function () {
      return request('GET', '/api/health', null, 5000);
    },

    /* GET /api/tasks?env=python|sql —— 契约未定义列表字段名，此处宽容解析。 */
    tasks: function (env) {
      return request('GET', '/api/tasks' + qs({ env: env })).then(function (data) {
        return asList(data, ['tasks', 'items', 'list']).map(normalizeTaskBrief);
      });
    },

    /* GET /api/tasks/<task_id> —— 契约未定义字段名，宽容解析成统一形状。 */
    task: function (taskId) {
      return request('GET', '/api/tasks/' + encodeURIComponent(taskId)).then(function (data) {
        var src = (data && data.task) ? data.task : data;
        return normalizeTaskDetail(src);
      });
    },

    /* POST /api/run —— 只执行，不干预。 */
    run: function (payload) {
      return request('POST', '/api/run', payload, RUN_TIMEOUT);
    },

    /* POST /api/intervene —— 提交并请求一次干预（核心接口）。 */
    intervene: function (payload) {
      return request('POST', '/api/intervene', payload, RUN_TIMEOUT);
    },

    /* POST /api/next-level —— 学生主动申请升级一级。
       契约只给了路径，未给请求/响应体；这里发送超集字段，响应做多形状兼容。 */
    nextLevel: function (payload) {
      return request('POST', '/api/next-level', payload, RUN_TIMEOUT);
    },

    /* GET /api/state/<student_id> */
    state: function (studentId) {
      return request('GET', '/api/state/' + encodeURIComponent(studentId));
    },

    /* GET /api/provenance?student_id&kp_id —— 证据条目，宽容解析。 */
    provenance: function (studentId, kpId) {
      return request('GET', '/api/provenance' + qs({ student_id: studentId, kp_id: kpId }))
        .then(function (data) {
          return {
            raw: data,
            kp_id: pick(data, ['kp_id', 'kp', 'id'], kpId),
            name: pick(data, ['name', 'kp_name', 'title'], ''),
            items: asList(data, ['items', 'entries', 'evidence', 'records', 'evidence_items'])
              .map(normalizeEvidence)
          };
        });
    },

    /* GET /api/rail/<student_id> —— 跨系统导轨。 */
    rail: function (studentId) {
      return request('GET', '/api/rail/' + encodeURIComponent(studentId));
    },

    /* GET /api/teacher/overview?class_id */
    teacherOverview: function (classId) {
      return request('GET', '/api/teacher/overview' + qs({ class_id: classId || 'default' }));
    },

    /* PUT /api/teacher/strictness —— 返回 {class_id, strictness, max_level, note}。 */
    putStrictness: function (classId, strictness) {
      return request('PUT', '/api/teacher/strictness', {
        class_id: classId || 'default',
        strictness: strictness
      });
    },

    /* GET /api/experiment/session/<student_id> —— 当前实验模式 guided/control/test。 */
    experimentSession: function (studentId) {
      return request('GET', '/api/experiment/session/' + encodeURIComponent(studentId), null, 6000)
        .then(function (data) {
          return {
            raw: data,
            mode: String(pick(data, ['mode', 'session_mode'], 'guided')).toLowerCase(),
            note: pick(data, ['note', 'message'], '')
          };
        });
    },

    /* POST /api/experiment/mode —— 演示用模式切换（guided / control / test）。 */
    experimentMode: function (studentId, mode) {
      return request('POST', '/api/experiment/mode', { student_id: studentId, mode: mode });
    }
  };

  /* ------------------------------------------------------------ 规范化 --- */

  function normalizeTaskBrief(t) {
    if (!t || typeof t !== 'object') return {};
    return {
      task_id: String(pick(t, ['task_id', 'id', 'taskId'], '')),
      title: String(pick(t, ['title', 'name', 'task_title'], '未命名任务')),
      env: String(pick(t, ['env', 'environment'], '')),
      kdp_count: pick(t, ['kdp_count', 'kdp_total'], null),
      raw: t
    };
  }

  function normalizeTaskDetail(t) {
    if (!t || typeof t !== 'object') return null;
    var kdpRaw = pick(t, ['kdp', 'kdps', 'kdp_list', 'decision_points'], []);
    var kdp = asList(kdpRaw, ['items', 'list', 'nodes']).map(function (k, i) {
      if (typeof k === 'string') return { id: k, title: k, cet: '', note: '' };
      return {
        id: String(pick(k, ['id', 'kdp_id', 'key'], 'kdp-' + (i + 1))),
        title: String(pick(k, ['title', 'name', 'label'], '决策点 ' + (i + 1))),
        cet: String(pick(k, ['cet', 'cet_id'], '')),
        note: String(pick(k, ['note', 'hint', 'desc', 'description'], ''))
      };
    });
    return {
      task_id: String(pick(t, ['task_id', 'id'], '')),
      title: String(pick(t, ['title', 'name'], '未命名任务')),
      env: String(pick(t, ['env', 'environment'], '')),
      description: String(pick(t, ['description', 'desc', 'summary'], '')),
      initial_code: String(pick(t, ['initial_code', 'starter_code', 'code', 'template'], '')),
      kdp: kdp,
      raw: t
    };
  }

  function normalizeEvidence(it) {
    if (it === null || it === undefined) return {};
    if (typeof it === 'string') return { at: '', env: '', task: '', note: it, ok: null, level: null };
    return {
      at: pick(it, ['at', 'time', 'ts', 'timestamp', 'created_at'], ''),
      env: String(pick(it, ['env', 'environment'], '')),
      task: String(pick(it, ['task_title', 'task_id', 'task'], '')),
      cet: String(pick(it, ['cet', 'cet_id'], '')),
      level: (function () {
        var lv = pick(it, ['level', 'intervention_level', 'last_level'], null);
        return (lv === null || lv === '') ? null : Number(lv);
      })(),
      ok: (function () {
        var v = pick(it, ['ok', 'passed', 'success'], null);
        return (v === null) ? null : !!v;
      })(),
      note: String(pick(it, ['note', 'summary', 'snippet', 'detail', 'evidence'], '')),
      raw: it
    };
  }

  /* -------------------------------------------------------- 客户端镜像策略 --- */

  /**
   * 严格度 λ → 干预上限等级 的**客户端预览**映射。
   * 契约只在 PUT /api/teacher/strictness 的响应里给出 max_level（例：0.8 → 2），
   * 而 GET /api/teacher/overview 只返回 strictness —— 因此拖动滑块时需要本地预览。
   * 一旦拿到服务端返回的 max_level，一律以服务端为准（override）。
   * 注：这是本前端唯一自行推断的策略值，已在交付报告中标注为契约缺口。
   */
  function previewMaxLevel(strictness) {
    var s = Number(strictness);
    if (!isFinite(s)) return 4;
    if (s >= 0.9) return 1;
    if (s >= 0.75) return 2;
    if (s >= 0.45) return 3;
    return 4;
  }

  ZX.api = {
    request: request,
    ApiError: ApiError,
    isAiLocked: isAiLocked,
    describeError: describeError,
    pick: pick,
    asList: asList,
    previewMaxLevel: previewMaxLevel,
    DEFAULT_TIMEOUT: DEFAULT_TIMEOUT,
    RUN_TIMEOUT: RUN_TIMEOUT
  };

  /* 把冻结接口挂到 ZX.api 上（名字与契约第 4 节一一对应）。 */
  Object.keys(endpoints).forEach(function (k) { ZX.api[k] = endpoints[k]; });

})(window);
