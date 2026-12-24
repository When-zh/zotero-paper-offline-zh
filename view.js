function createView(api) {
  const { Zotero, candidates, sourceKey, titleFor, activate, cancel, openAttachment, version } = api;
  const html = "http://www.w3.org/1999/xhtml";
  const surfaces = new Map();
  const styles = new Map();
  let observer;
  const css = `
    .pzq-control, .pzq-panel {
      --ink: #192939; --muted: #516578; --paper: #fff; --tile: #f1f5f8;
      --line: #dbe3eb; --brand: #086e67; --soft: #dcf6f0; --warn: #9a5416;
      color:var(--ink); font:13px/1.55 system-ui,"Microsoft YaHei",sans-serif;
      box-sizing:border-box; text-align:left; }
    @media (prefers-color-scheme:dark) {
      .pzq-control, .pzq-panel {
        --ink:#eef4fa; --muted:#afbfce; --paper:#1e252e; --tile:#29333f;
        --line:#394655; --brand:#61dfc9; --soft:#173f3d; --warn:#ffbf78; }
    }
    .pzq-control[hidden], .pzq-panel[hidden], .pzq-panel [hidden] { display:none!important; }
    .pzq-control, .pzq-panel button {
      font-family:inherit; font-size:13px; color:var(--ink); background:var(--paper);
      border:1px solid var(--line); padding:5px 12px; border-radius:7px; cursor:pointer; }
    .pzq-control { display:inline-flex; align-items:center; gap:6px; white-space:nowrap;
      padding:3px 9px; margin:1px 4px; min-height:26px; font-weight:600; }
    .pzq-control::before { content:""; width:7px; height:7px; border-radius:50%; background:var(--brand); }
    .pzq-control:hover,.pzq-control[aria-expanded=true],.pzq-panel button:hover {
      background:var(--soft); color:var(--brand); border-color:var(--brand); }
    .pzq-control:focus-visible,.pzq-panel button:focus-visible { outline:2px solid var(--brand); outline-offset:2px; }
    .pzq-panel { position:fixed; z-index:2147480000; width:380px; padding:17px;
      max-width:calc(100vw - 20px); overflow:auto; background:var(--paper);
      border:1px solid var(--line); border-radius:15px; box-shadow:0 12px 40px #0003,0 2px 6px #0001; }
    .pzq-header,.pzq-row,.pzq-actions { display:flex; align-items:center; gap:9px; }
    .pzq-header strong { font-size:15px; letter-spacing:.3px; }
    .pzq-logo { font-size:16px; font-weight:700; border-radius:9px; padding:3px 8px; color:white;
      background:linear-gradient(135deg,#129986,#08565f); }
    .pzq-version,.pzq-timing,.pzq-status { color:var(--muted); font-size:12px; }
    .pzq-panel button.pzq-close { margin-left:auto; font-size:20px; line-height:1; padding:4px 7px; border:none; color:var(--muted); }
    .pzq-detail { overflow-wrap:anywhere; margin-top:15px; padding:11px 13px;
      background:var(--tile); border-radius:9px; font-weight:600; max-height:6em; overflow:auto; }
    .pzq-detail:empty,.pzq-actions:empty,.pzq-choices:empty { display:none; }
    .pzq-row { justify-content:space-between; margin-top:15px; font-weight:600; color:var(--brand); }
    .pzq-row[data-alert=true],.pzq-review { color:var(--warn); }
    .pzq-value,.pzq-timing { font-variant-numeric:tabular-nums; }
    .pzq-progress { display:block; height:6px; margin:9px 0; width:100%; border-radius:6px;
      border:none; appearance:none; background:var(--tile); overflow:hidden; accent-color:var(--brand); }
    .pzq-progress::-moz-progress-bar { background:var(--brand); border-radius:6px; }
    .pzq-progress:indeterminate { appearance:auto; }
    .pzq-status { margin:6px 0; overflow-wrap:anywhere; }
    .pzq-review { max-height:7em; overflow:auto; font-size:12px; margin:8px 0; }
    .pzq-actions { justify-content:flex-end; flex-wrap:wrap; margin-top:14px; border-top:1px solid var(--line); padding-top:12px; }
    .pzq-timing { margin-right:auto; }
    .pzq-panel button.pzq-primary { color:white; background:#086e67; border-color:transparent; font-weight:600; }
    .pzq-panel button.pzq-primary:hover { background:#055953; }
    .pzq-panel button[disabled] { opacity:.6; cursor:default; }
    .pzq-choices { display:grid; gap:6px; max-height:220px; overflow:auto; }
    .pzq-choices button { text-align:left; overflow-wrap:anywhere; }
  `;

  function node(doc, tag, className, label) {
    const element = doc.createElementNS(html, tag);
    if (className) element.className = className;
    if (label) element.textContent = label;
    if (tag === "button") element.type = "button";
    return element;
  }

  function applyStyles(doc) {
    if (styles.has(doc)) return;
    const sheet = node(doc, "style");
    sheet.textContent = css;
    (doc.head || doc.documentElement).append(sheet);
    styles.set(doc, sheet);
  }

  function openResult(item, surface) {
    if (item?.id) openAttachment(item, surface).catch(api.logError);
  }

  function setPanel(surface, open) {
    const { panel, trigger } = surface;
    if (open) {
      const box = trigger.getBoundingClientRect();
      const win = trigger.ownerDocument.defaultView;
      panel.style.left = Math.max(10, Math.min(box.left, win.innerWidth - 390)) + "px";
      const top = Math.min(box.bottom + 7, Math.max(10, win.innerHeight - 300));
      panel.style.top = top + "px";
      panel.style.maxHeight = Math.max(80, win.innerHeight - top - 10) + "px";
    }
    panel.hidden = !open;
    trigger.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function launch(surface, item) {
    surface.items = null;
    activate(item, surface).catch(error => {
      api.logError(error);
      surface.status.textContent = "无法打开此附件。";
    });
  }

  function currentItems(surface) {
    const items = surface.selection();
    if (items.length !== 1) return [];
    const item = items[0];
    if (sourceKey(item)) return [item];
    return candidates(item);
  }

  function mount(doc, selection, libraryAnchor, readerAnchor) {
    if (surfaces.has(doc)) return syncTab(surfaces.get(doc));
    applyStyles(doc);
    const trigger = node(doc, "button", "pzq-control", "精校翻译");

    trigger.title = `论文离线译 ${version} · 翻译文档`;
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-controls", "paper-zh-quality-panel");
    const panel = node(doc, "section", "pzq-panel");
    panel.id = "paper-zh-quality-panel";
    panel.setAttribute("aria-label", `论文离线译 ${version}`);
    panel.hidden = true;
    const header = node(doc, "div", "pzq-header");
    const close = node(doc, "button", "pzq-close", "×");
    close.setAttribute("aria-label", "收起");
    header.append(node(doc, "span", "pzq-logo", "译"), node(doc, "strong", null, "论文离线译"),
      node(doc, "span", "pzq-version", version), close);
    const row = node(doc, "div", "pzq-row");
    const phase = node(doc, "span");
    const value = node(doc, "span", "pzq-value");
    row.append(phase, value);
    const review = node(doc, "div", "pzq-review");
    const detail = node(doc, "div", "pzq-detail");
    const status = node(doc, "p", "pzq-status");
    status.setAttribute("role", "status");
    const progress = node(doc, "progress", "pzq-progress");
    progress.setAttribute("aria-label", "当前阶段进度");
    progress.hidden = true;
    const timing = node(doc, "span", "pzq-timing");
    timing.hidden = true;
    const choices = node(doc, "div", "pzq-choices");
    const actions = node(doc, "div", "pzq-actions");
    const stopTask = node(doc, "button", null, "取消翻译");
    const retry = node(doc, "button", "pzq-primary", "重试");
    const chooseAnother = node(doc, "button", null, "换一份文档");
    const result = node(doc, "button", "pzq-primary", "打开译文");
    const collapse = node(doc, "button", "pzq-primary", "收起并继续");
    collapse.title = "收起面板，翻译继续运行";
    collapse.addEventListener("click", () => { setPanel(surface, false); trigger.focus(); });
    actions.append(timing, stopTask, collapse, chooseAnother, retry, result);
    panel.append(header, detail, row, progress, status, review, choices, actions);
    const surface = { phase, row, value, review, actions, collapse, trigger, panel, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result, selection, libraryAnchor, readerAnchor };
    surfaces.set(doc, surface);

    trigger.addEventListener("click", () => {
      if (!panel.hidden) {
        setPanel(surface, false);
        return;
      }
      surface.items = null;
      const task = api.getJob();
      const options = task?.running ? [] : currentItems(surface);
      if (task?.result && (task.reviewPages?.length || task.retained) &&
          singleItem(surface)?.id === task.source?.id) {
        setPanel(surface, true);
        updateSurface(surface);
        return;
      }
      if (options.length === 1 && sourceKey(options[0])) {
        launch(surface, options[0]);
        return;
      }
      setPanel(surface, true);
      if (options.length === 1) {
        launch(surface, options[0]);
      } else {
        if (!task?.running) surface.items = options;
        updateSurface(surface);
      }
    });
    close.addEventListener("click", () => {
      setPanel(surface, false);
      trigger.focus();
    });
    stopTask.addEventListener("click", cancel);
    chooseAnother.addEventListener("click", () => {
      const task = api.getJob();
      surface.items = candidates(task?.source?.parentItem).filter(item => item.id !== task?.source?.id);
      updateSurface(surface);
    });
    retry.addEventListener("click", () => {
      const source = api.getJob()?.source;
      if (source) launch(surface, source);
    });
    result.addEventListener("click", () => openResult(api.getJob()?.result, surface));
    const outside = event => {
      if (!panel.hidden && !panel.contains(event.target) && !trigger.contains(event.target)) setPanel(surface, false);
    };
    const escape = event => {
      if (!panel.hidden && event.key === "Escape") setPanel(surface, false);
    };
    doc.addEventListener("pointerdown", outside, true);
    doc.addEventListener("keydown", escape);
    const unwatch = watchSelection(surface);
    surface.cleanup = () => {
      unwatch();
      doc.removeEventListener("pointerdown", outside, true);
      doc.removeEventListener("keydown", escape);
    };
    (doc.body || doc.documentElement).append(panel);
    syncTab(surface);
  }

  function singleItem(surface) {
    const items = surface.selection();
    return items.length === 1 ? items[0] : null;
  }

  function watchSelection(surface) {
    const doc = surface.trigger.ownerDocument;
    const win = doc.defaultView;
    let tree, timer, disposed = false;
    const refresh = () => {
      if (disposed || win.closed) return;
      const tab = activeTab(win);
      if (tab && tab.type !== "library") return;
      const id = singleItem(surface)?.id;
      if (surface.selectionID !== id && !api.getJob()?.running) {
        surface.items = null;
        if (!surface.panel.hidden) setPanel(surface, false);
      }
      updateSurface(surface);
    };
    const detach = () => {
      tree?.onSelect?.removeListener?.(refresh);
      tree?.onRefresh?.removeListener?.(refresh);
    };
    const bind = () => {
      if (disposed || win.closed) return;
      const pane = win.ZoteroPane;
      const next = pane?.getLibraryView
        ? pane.getLibraryView(activeTab(win)?.id)?.itemsView
        : pane?.itemsView;
      if (next !== tree) {
        detach();
        tree = next;
        tree?.onSelect?.addListener?.(refresh);
        tree?.onRefresh?.addListener?.(refresh);
      }
      // Startup may precede the item tree. Poll only on hosts without events.
      if (!tree?.onSelect?.addListener && win.setTimeout && timer == null && !win.ZoteroPane?.getLibraryView) {
        timer = win.setTimeout(() => { win.clearTimeout(timer); timer = null; bind(); refresh(); }, 400);
      }
    };
    surface.bind = bind;
    return () => {
      disposed = true;
      if (timer != null) win.clearTimeout(timer);
      detach();
    };
  }

  function updateSurface(surface) {
    const { trigger, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result } = surface;
    const task = api.getJob();
    const selected = singleItem(surface);
    surface.selectionID = selected?.id;
    const translated = sourceKey(selected);
    const report = task?.result && !translated && selected?.id === task.source?.id &&
      (task.reviewPages?.length || task.retained);
    const label = report ? "核对译文" : task?.running
      ? (Number.isFinite(task.percent) ? `翻译 ${task.percent}%` : "翻译中…")
      : translated ? "查看原文" : "翻译文档";
    if (trigger.textContent !== label) {
      trigger.textContent = label;
      trigger.title = "论文离线译 " + version + " · " + label;
    }
    if (surface.renderedItems !== surface.items) choices.replaceChildren();
    const { phase, row, value, review, actions, collapse } = surface;
    const running = task?.running && !surface.items;
    const flagged = task?.reviewPages?.length || task?.retained;
    const stage = task?.status || "";
    phase.textContent = surface.items ? "英文 → 简体中文" : running ?
      (task.canceled ? "正在停止" : task.saving ? "保存译文" :
       /下载/.test(stage) ? "下载模型" : /检查译文/.test(stage) ? "检查译文" :
       /正文|翻译当前|翻译文档/.test(stage) ? "本地翻译" :
       /整理|分栏|版面/.test(stage) ? "处理版面" : "准备文档") :
      task?.result ? (flagged ? "建议核对" : "翻译完成") : task?.canceled ? "已取消" : "需要处理";
    row.dataset.alert = String(!surface.items && !running && (!task?.result || !!flagged));
    value.textContent = running && !task.saving && !task.canceled && Number.isFinite(task.percent)
      ? task.percent + "%" : "";
    review.hidden = Boolean(surface.items || !task?.reviewPages?.length);
    review.textContent = review.hidden ? "" : "检测到连续英文 · 第 " + task.reviewPages.join("、") +
      " 页。可能包含参考文献或专名，请对照原文确认。";
    actions.hidden = Boolean(surface.items);
    collapse.hidden = !running || task.canceled || task.saving;
    timing.hidden = !Number.isFinite(task?.elapsed) || Boolean(surface.items);
    if (!timing.hidden) {
      const minutes = Math.floor(task.elapsed / 60);
      const seconds = String(task.elapsed % 60).padStart(2, "0");
      timing.textContent = "已用时 " + minutes + ":" + seconds;
    }
    if (surface.items) {
      detail.textContent = "";
      status.textContent = surface.items.length ? "选择要翻译的文档"
        : "请选择 PDF、Office 文档、OpenDocument、EPUB、HTML、TXT、Markdown 或 CSV／TSV 附件。";
      if (surface.items === surface.renderedItems) return;
      surface.renderedItems = surface.items;
      for (const option of surface.items) {
        const button = node(choices.ownerDocument, "button", null, option.attachmentFilename || titleFor(option));
        button.addEventListener("click", () => launch(surface, option));
        choices.append(button);
      }
      progress.hidden = stopTask.hidden = retry.hidden = chooseAnother.hidden = result.hidden = true;
      return;
    }
    surface.renderedItems = null;
    detail.textContent = task?.title || "";
    status.textContent = task?.status || "选择文档后即可离线翻译。";
    progress.hidden = !task?.running || task.saving || task.canceled || !Number.isFinite(task.percent);
    if (Number.isFinite(task?.percent)) {
      progress.max = 100;
      progress.value = task.percent;
    } else {
      progress.removeAttribute("value");
    }
    stopTask.hidden = !task?.running;
    stopTask.disabled = Boolean(task?.canceled || task?.saving);
    retry.hidden = !task?.source || task.running || Boolean(task.result) || task.retryable === false;
    chooseAnother.hidden = !task?.source || task.running || task.retryable !== false ||
      !candidates(task.source.parentItem).some(item => item.id !== task.source.id);
    result.hidden = !task?.result;
  }

  function activeTab(window) {
    return window.Zotero_Tabs?.getTabInfo();
  }

  function syncTab(surface) {
    const { trigger, libraryAnchor, readerAnchor } = surface;
    const tab = activeTab(trigger.ownerDocument.defaultView);
    const inLibrary = !tab || tab.type === "library";
    const pane = trigger.ownerDocument.defaultView.ZoteroPane;
    surface.bind();
    // In Zotero 11 each library tab owns a toolbar with suffixed IDs.
    const anchor = inLibrary && pane?.getLibraryView
      ? pane.getLibraryView(tab?.id)?.getElement("zotero-tb-note-add")
      : inLibrary ? libraryAnchor : readerAnchor;
    if (!anchor) {
      trigger.hidden = true;
      if (!surface.panel.hidden) setPanel(surface, false);
      return;
    }
    if (trigger.previousElementSibling !== anchor) anchor.after(trigger);
    trigger.id = inLibrary ? "paper-zh-quality-library-button" : "paper-zh-quality-reader-button";
    trigger.hidden = !inLibrary && !["pdf", "epub"].includes(tab.subType);
    surface.items = null;
    if (!surface.panel.hidden) setPanel(surface, false);
    updateSurface(surface);
  }

  function unmount(doc) {
    const surface = surfaces.get(doc);
    if (surface) {
      surface.cleanup();
      surface.trigger.remove();
      surface.panel.remove();
      surfaces.delete(doc);
    }
    styles.get(doc)?.remove();
    styles.delete(doc);
  }

  return {
    start() {
      observer = Zotero.Notifier.registerObserver({
        notify(event) {
          if (event === "select" || event === "load") {
            for (const surface of surfaces.values()) syncTab(surface);
          }
        },
      }, ["tab"], "paper-zh-quality-offline");
    },
    stop() {
      if (observer) Zotero.Notifier.unregisterObserver(observer);
      for (const doc of styles.keys()) unmount(doc);
    },
    mountLibrary(window) {
      const doc = window.document;
      const libraryAnchor = doc.getElementById("zotero-tb-note-add");
      const readerAnchor = doc.getElementById("zotero-tb-tabs-menu");
      if (!readerAnchor) return;
      mount(doc, () => {
        const tab = activeTab(window);
        if (!tab || tab.type === "library") {
          const pane = window.ZoteroPane;
          if (pane?.getLibraryView) return pane.getLibraryView(tab?.id)?.itemsView?.getSelectedItems() || [];
          return pane?.getSelectedItems?.() || [];
        }
        const item = tab.data?.itemID && Zotero.Items.get(tab.data.itemID);
        return item ? [item] : [];
      }, libraryAnchor, readerAnchor);
    },
    unmount,
    closePanels() {
      for (const surface of surfaces.values()) if (!surface.panel.hidden) setPanel(surface, false);
    },
    update() {
      for (const [doc, surface] of surfaces) {
        if (doc.defaultView?.closed) unmount(doc);
        else updateSurface(surface);
      }
    },
    canOpenResult(surface, source) {
      if (!surface?.trigger.isConnected) return false;
      const selection = surface.selection();
      return selection.length === 1 && (selection[0].id === source.id || selection[0].id === source.parentItemID);
    },
  };
}

