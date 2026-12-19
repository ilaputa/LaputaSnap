/* LaputaSnap i18n runtime (no dependencies)
 *
 * Source language is Simplified Chinese (the strings written in frontend/index.html).
 * Locale files (e.g. i18n/en-US.js) register themselves on window.__LAPUTA_I18N__.
 *
 * How it works
 * ------------
 * UI text lives in the original templates as Chinese literals. Instead of wrapping
 * thousands of call sites, this layer translates the rendered DOM:
 *   - text nodes            (exact match + "{0}" placeholder patterns)
 *   - visible attributes    placeholder / title / data-tip / aria-label / alt
 *   - document.title
 * Dynamic DOM changes are picked up by a MutationObserver, so toasts, settings
 * pages, tool hints, etc. are translated as soon as they are inserted.
 *
 * The original Chinese source of every translated node/attribute is remembered,
 * so switching back to zh-CN restores the exact original text (round-trip safe).
 * Elements marked with data-i18n-ignore (and their subtrees) are never touched.
 */
(function (global) {
  'use strict';

  var SOURCE = 'zh-CN';
  // 显示名一律只写语言本名，不区分国家/地区；pt-PT 为葡萄牙葡语，zh-TW 为繁体中文。
  var SUPPORTED = [
    'zh-CN', 'en-US', 'ja-JP', 'ko-KR', 'de-DE', 'fr-FR', 'es-ES', 'it-IT',
    'pt-PT', 'nl-NL', 'pl-PL', 'ru-RU', 'tr-TR', 'vi-VN', 'id-ID', 'zh-TW'
  ];
  var TEXT_ATTRS = ['placeholder', 'title', 'data-tip', 'aria-label', 'alt'];
  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEXTAREA: 1 };
  var CJK_RE = /[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]/;

  var current = SOURCE;
  var compiled = {};          // lang -> { exact: {}, patterns: [{re, tpl}] }
  var observer = null;
  var changeHandlers = [];
  var docTitleSrc = null;
  var initialized = false;
  var DOM_OBSERVE = { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: TEXT_ATTRS };

  function compileLocale(lang) {
    if (compiled[lang]) return compiled[lang];
    var all = global.__LAPUTA_I18N__ || {};
    var dict = all[lang] || {};
    var exact = {};
    var patterns = [];
    Object.keys(dict).forEach(function (key) {
      var val = dict[key];
      if (typeof val !== 'string') return;
      exact[key] = val;
      if (/\{\d+\}/.test(key)) {
        var re = patternToRegExp(key);
        patterns.push({ re: re, tpl: val, weight: key.replace(/\{\d+\}/g, '').length });
      }
    });
    // 更具体的模式优先匹配（字面量更长者在前）
    patterns.sort(function (a, b) { return b.weight - a.weight; });
    compiled[lang] = { exact: exact, patterns: patterns };
    return compiled[lang];
  }

  function escapeRegExp(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function patternToRegExp(key) {
    var parts = key.split(/\{\d+\}/);
    var body = parts.map(escapeRegExp).join('(.+?)');
    return new RegExp('^' + body + '$');
  }

  function normText(s) {
    return String(s).replace(/\s+/g, ' ').trim();
  }

  /** 核心翻译：精确匹配 → 占位符模式（捕获组递归翻译，如 稳定版→Stable）。 */
  function translateCore(text, lang, depth) {
    if (!text || lang === SOURCE) return text;
    var c = compileLocale(lang);
    if (Object.prototype.hasOwnProperty.call(c.exact, text)) return c.exact[text];
    var d = depth || 0;
    for (var i = 0; i < c.patterns.length; i++) {
      var p = c.patterns[i];
      var m = p.re.exec(text);
      if (m) {
        return p.tpl.replace(/\{(\d+)\}/g, function (_m, idx) {
          var cap = (m[Number(idx) + 1] || '').trim();
          if (d < 2 && cap) {
            var translated = translateCore(cap, lang, d + 1);
            if (translated !== cap) return translated;
            // 捕获值里的中文顿号列表（如 OCR 语言包 "zh-Hans、en-US"）转成英文逗号分隔
            if (cap.indexOf('、') >= 0) {
              return cap.split('、').map(function (part) {
                var t = part.trim();
                var tr = translateCore(t, lang, d + 1);
                return tr;
              }).join(', ');
            }
          }
          return cap;
        });
      }
    }
    return text;
  }

  /** 返回整段新文本（保留首尾空白）；无需翻译返回 null。 */
  function translateRaw(raw, lang) {
    if (!raw || lang === SOURCE) return null;
    var core = normText(raw);
    if (!core || !CJK_RE.test(core)) return null;
    var out = translateCore(core, lang);
    return out === core ? null : out;
  }

  function isIgnored(node) {
    var el = node && (node.nodeType === 1 ? node : node.parentElement);
    if (!el || !el.closest) return false;
    return !!el.closest('[data-i18n-ignore]');
  }

  // ---------- 文本节点 ----------
  function ensureText(node, lang) {
    if (!node || node.nodeType !== 3) return;
    var val = node.nodeValue;
    if (val === null || val === undefined) return;
    if (!/\S/.test(val)) return;
    var src = node.__lsI18nSrc;
    var applied = node.__lsI18nApplied;
    // 外部代码改写了文本（当前值既不是原文也不是上次译文）→ 以新值为原文
    if (src === undefined || (val !== applied && val !== src)) {
      src = val;
      node.__lsI18nSrc = src;
      applied = undefined;
      node.__lsI18nApplied = undefined;
    }
    if (lang === SOURCE) {
      if (node.nodeValue !== src) node.nodeValue = src;
      node.__lsI18nApplied = undefined;
      return;
    }
    var out = translateRaw(src, lang);
    if (out !== null) {
      node.__lsI18nApplied = out;
      if (node.nodeValue !== out) node.nodeValue = out;
    } else {
      node.__lsI18nApplied = undefined;
      if (node.nodeValue !== src) node.nodeValue = src;
    }
  }

  // ---------- 属性 ----------
  function ensureAttr(el, attr, lang) {
    if (!el || el.nodeType !== 1) return;
    var raw = el.getAttribute(attr);
    if (raw === null) return;
    if (!el.__lsI18nAttrs) el.__lsI18nAttrs = { src: {}, applied: {} };
    var store = el.__lsI18nAttrs;
    var src = store.src[attr];
    var applied = store.applied[attr];
    if (src === undefined || (raw !== src && (applied === undefined || raw !== applied))) {
      src = raw;
      store.src[attr] = src;
      delete store.applied[attr];
    }
    if (lang === SOURCE) {
      if (raw !== src) el.setAttribute(attr, src);
      delete store.applied[attr];
      return;
    }
    var core = normText(src);
    var out = CJK_RE.test(core) ? translateCore(core, lang) : core;
    if (out && out !== core) {
      store.applied[attr] = out;
      if (raw !== out) el.setAttribute(attr, out);
    } else {
      delete store.applied[attr];
      if (raw !== src) el.setAttribute(attr, src);
    }
  }

  function ensureAttrs(el, lang) {
    for (var i = 0; i < TEXT_ATTRS.length; i++) {
      if (el.hasAttribute && el.hasAttribute(TEXT_ATTRS[i])) ensureAttr(el, TEXT_ATTRS[i], lang);
    }
  }

  // ---------- 遍历 ----------
  function walkRoot(root, lang) {
    if (!root) return;
    if (root.nodeType === 3) {
      if (!isIgnored(root)) ensureText(root, lang);
      return;
    }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1) {
      if (SKIP_TAGS[root.tagName] || root.hasAttribute('data-i18n-ignore')) return;
      ensureAttrs(root, lang);
    }
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (n.nodeType === 1) {
          if (SKIP_TAGS[n.tagName] || n.hasAttribute('data-i18n-ignore')) return NodeFilter.FILTER_REJECT;
          ensureAttrs(n, lang);
          return NodeFilter.FILTER_SKIP;
        }
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var n;
    while ((n = walker.nextNode())) ensureText(n, lang);
  }

  function applyTitle(lang) {
    var t = document.title;
    if (docTitleSrc === null) docTitleSrc = t;
    if (lang === SOURCE) {
      if (document.title !== docTitleSrc) document.title = docTitleSrc;
      return;
    }
    var out = translateRaw(docTitleSrc, lang);
    if (out !== null && document.title !== out) document.title = out;
  }

  function applyAll() {
    document.documentElement.setAttribute('lang', current);
    walkRoot(document.documentElement, current);
    applyTitle(current);
    if (observer) observer.takeRecords();
  }

  // ---------- 动态内容监听 ----------
  function onMutations(records) {
    {
      var lang = current;
      for (var i = 0; i < records.length; i++) {
        var r = records[i];
        if (r.type === 'childList') {
          for (var j = 0; j < r.addedNodes.length; j++) {
            var node = r.addedNodes[j];
            if (!node.isConnected) continue;
            if (node.nodeType === 1 && isIgnored(node)) continue;
            if (node.nodeType === 3 && isIgnored(node)) continue;
            walkRoot(node, lang);
          }
        } else if (r.type === 'characterData') {
          if (r.target.nodeType === 3 && !isIgnored(r.target)) ensureText(r.target, lang);
        } else if (r.type === 'attributes') {
          if (r.target.nodeType === 1 && !isIgnored(r.target) && r.attributeName) {
            ensureAttr(r.target, r.attributeName, lang);
          }
        }
      }
    }
    if (observer) observer.takeRecords();   // 丢弃本次翻译写入自身产生的记录，避免回环
  }


  // ---------- 语言标签解析 ----------
  /** 将 BCP-47 标签映射到受支持的语言；中文按繁简区分，葡语统一为欧洲葡语。 */
  function localeFromTag(tag) {
    if (!tag) return null;
    var s = String(tag).replace(/_/g, '-').toLowerCase();
    var parts = s.split('-');
    var primary = parts[0];
    if (primary === 'zh') {
      // 繁体地区（台湾 / 香港 / 澳门）与 Hant 脚本都映射到繁体中文
      if (parts.indexOf('hant') >= 0 || parts.indexOf('tw') >= 0 ||
          parts.indexOf('hk') >= 0 || parts.indexOf('mo') >= 0) return 'zh-TW';
      return 'zh-CN';
    }
    if (primary === 'pt') return 'pt-PT';
    // 先尝试完整标签（大小写不敏感），再按主语言匹配
    for (var i = 0; i < SUPPORTED.length; i++) {
      if (SUPPORTED[i].toLowerCase() === s) return SUPPORTED[i];
    }
    for (var j = 0; j < SUPPORTED.length; j++) {
      if (SUPPORTED[j].split('-')[0].toLowerCase() === primary) return SUPPORTED[j];
    }
    return null;
  }

  // ---------- 对外 API ----------
  var I18N = {
    SOURCE: SOURCE,
    SUPPORTED: SUPPORTED.slice(),

    get lang() { return current; },

    /** 把设置值（auto 或具体语言代码）解析成实际语言代码。 */
    resolve: function (pref) {
      if (SUPPORTED.indexOf(pref) >= 0) return pref;
      if (pref && pref !== 'auto' && pref !== 'system') {
        var fromPref = localeFromTag(pref);
        if (fromPref) return fromPref;
      }
      var tags = [];
      try {
        var nav = global.navigator;
        if (nav && nav.languages && nav.languages.length) tags = tags.concat(nav.languages);
        if (nav && nav.language) tags.push(nav.language);
        if (nav && nav.userLanguage) tags.push(nav.userLanguage);
      } catch (e) {}
      for (var i = 0; i < tags.length; i++) {
        var hit = localeFromTag(tags[i]);
        if (hit) return hit;
      }
      return 'en-US';
    },

    /** 翻译一段文本（用于 JS 直接生成、不经过 DOM 文本节点的场景，例如 canvas 文字）。 */
    t: function (text) {
      if (current === SOURCE) return text;
      var s = String(text);
      var out = translateCore(normText(s), current);
      return out;
    },

    has: function (text, lang) {
      var c = compileLocale(lang || current);
      return Object.prototype.hasOwnProperty.call(c.exact, normText(text));
    },

    setLang: function (lang) {
      if (SUPPORTED.indexOf(lang) < 0) lang = SOURCE;
      var changed = lang !== current;
      current = lang;
      if (initialized) applyAll();
      if (changed) {
        for (var i = 0; i < changeHandlers.length; i++) {
          try { changeHandlers[i](lang); } catch (e) {}
        }
      }
      return current;
    },

    onChange: function (fn) { if (typeof fn === 'function') changeHandlers.push(fn); },

    init: function (opts) {
      if (initialized) return I18N;
      initialized = true;
      if (opts && opts.lang && SUPPORTED.indexOf(opts.lang) >= 0) current = opts.lang;
      if (global.MutationObserver && document.documentElement) {
        observer = new MutationObserver(onMutations);
        observer.observe(document.documentElement, DOM_OBSERVE);
      }
      applyAll();
      return I18N;
    },

    /** 仅测试/诊断用：重新全文翻译一次。 */
    refresh: function () { if (initialized) applyAll(); },

    _translateCore: translateCore
  };

  global.I18N = I18N;
})(window);
