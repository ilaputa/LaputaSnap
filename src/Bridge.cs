using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 前端 JS 桥。index.html 的桥接层认 Tauri 的 window.__TAURI_INTERNALS__.invoke，
    /// 这里在页面脚本执行前把它伪造出来，前端源码一行不用改。
    /// </summary>
    public static class Bridge
    {
        public const string ShimJs = @"
(function () {
  if (window.__TAURI_INTERNALS__) return;
  var seq = 0, pending = {}, listeners = {};
  function invoke(cmd, args) {
    return new Promise(function (resolve, reject) {
      var id = ++seq;
      pending[id] = { r: resolve, j: reject };
      try {
        chrome.webview.postMessage(JSON.stringify({ id: id, cmd: cmd, args: args || {} }));
      } catch (e) {
        delete pending[id];
        reject(e);
      }
    });
  }
  window.__TAURI_INTERNALS__ = { invoke: invoke, transformCallback: function (cb) { return cb; } };
  // 前端用 window.LaputaSnapNative.xxx() 调原生；C# 版以前没这层，导致设置页关不掉、
  // 顶栏拖不动、OCR 提示走浏览器兜底文案。统一转到 invoke。
  window.LaputaSnapNative = {
    closeEditor: function (a) { return invoke('close_editor', a || {}); },
    closeSettings: function () { return invoke('close_settings', {}); },
    dragWindow: function () { return invoke('drag_window', {}); },
    ocrStatus: function () { return invoke('ocr_status', {}); },
    uiState: function () { return invoke('ui_state', {}); }
  };
  window.__TAURI__ = {
    event: {
      listen: function (ev, cb) {
        (listeners[ev] = listeners[ev] || []).push(cb);
        return Promise.resolve(function () { });
      }
    }
  };
  window.__lsResolve = function (id, ok, payload) {
    var p = pending[id];
    if (!p) return;
    delete pending[id];
    if (ok) { p.r(payload); } else { p.j(new Error(String(payload))); }
  };
  window.__lsEmit = function (ev, payload) {
    var a = listeners[ev] || [];
    for (var i = 0; i < a.length; i++) { try { a[i]({ payload: payload }); } catch (e) { } }
  };
  window.__LS_CSHARP__ = true;
})();
";
    }
}
