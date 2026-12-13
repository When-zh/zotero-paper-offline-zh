function createView(api) {
  const { Zotero, candidates, sourceKey, titleFor, activate, cancel, openAttachment, version } = api;
  const html = "http://www.w3.org/1999/xhtml";
  const surfaces = new Map();
  const styles = new Map();
  let observer;
  const css = `
    .pzq-control, .pzq-panel { font-family: system-ui, sans-serif; font-size: 13px;
      color: var(--fill-primary, CanvasText); line-height: 1.45; }
    .pzq-control { box-sizing: border-box; display: inline-flex; align-items: center;
      gap: 5px; padding: 3px 8px; margin: 1px 4px; min-height: 25px; white-space: nowrap;
      border-radius: 5px; border: 1px solid var(--stroke-secondary, GrayText);
      background: var(--material-background, Canvas); cursor: pointer; }
    .pzq-control:hover, .pzq-panel button:hover {
      background: var(--fill-quinary, color-mix(in srgb, CanvasText 10%, Canvas)); }
    .pzq-control:focus-visible, .pzq-panel button:focus-visible {
      outline: 2px solid var(--accent-blue, Highlight); outline-offset: 2px; }
    .pzq-control[hidden], .pzq-panel[hidden], .pzq-panel [hidden] { display: none !important; }
    .pzq-panel { position: fixed; z-index: 2147480000; max-width: calc(100vw - 20px);
      width: 356px; box-sizing: border-box; padding: 14px;
      background: var(--material-background, Canvas); border: 1px solid var(--stroke-secondary, GrayText);
      border-radius: 9px; box-shadow: 0 8px 24px #0004; }
    .pzq-header { display:flex; align-items:center; justify-content:space-between; gap:10px; }
    .pzq-panel strong { font-size: 14px; }
    .pzq-detail { margin: 7px 0; overflow-wrap: anywhere; }
    .pzq-status { margin: 6px 0; color: var(--fill-secondary, CanvasText); overflow-wrap:anywhere; }
    .pzq-progress { box-sizing:border-box; width: 100%; height: 8px; margin: 6px 0 2px;
      accent-color: var(--accent-blue, Highlight); }
    .pzq-actions { display:flex; gap: 8px; justify-content:flex-end; flex-wrap:wrap; margin-top: 10px; }
    .pzq-panel button { font: inherit; color: inherit;
      background: var(--material-background, Canvas); cursor:pointer; border: 1px solid var(--stroke-secondary, GrayText);
      border-radius: 5px; padding: 3px 8px; }
    .pzq-panel button.pzq-close { border: none; font-size: 17px; line-height: 1; padding:3px 6px; }
    .pzq-panel button.pzq-primary {
      color: HighlightText; background: var(--accent-blue, Highlight); border-color: transparent;
    }
    .pzq-panel button[disabled] { opacity:.62; cursor: default; }
    .pzq-choices { display: grid; gap: 5px; max-height: 220px; overflow: auto; }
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

  function openResult(item) {
    if (item?.id) openAttachment(item).catch(api.logError);
  }

  function setPanel(surface, open) {
    const { panel, trigger } = surface;
    if (open) {
      const box = trigger.getBoundingClientRect();
      const win = trigger.ownerDocument.defaultView;
      panel.style.left = Math.max(10, Math.min(box.left, win.innerWidth - 366)) + "px";
      panel.style.top = box.bottom + 7 + "px";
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
    if (surfaces.has(doc)) return;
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
    header.append(node(doc, "strong", null, `论文离线译 ${version}`), close);
    const detail = node(doc, "div", "pzq-detail");
    const status = node(doc, "p", "pzq-status");
    status.setAttribute("role", "status");
    const progress = node(doc, "progress", "pzq-progress");
    progress.setAttribute("aria-label", "当前阶段进度");
    progress.hidden = true;
    const timing = node(doc, "div", "pzq-status");
    timing.hidden = true;
    const choices = node(doc, "div", "pzq-choices");
    const actions = node(doc, "div", "pzq-actions");
    const stopTask = node(doc, "button", null, "取消翻译");
    const retry = node(doc, "button", "pzq-primary", "重试");
    const chooseAnother = node(doc, "button", null, "换一份文档");
    const result = node(doc, "button", "pzq-primary", "打开译文");
    actions.append(stopTask, chooseAnother, retry, result);
    panel.append(header, detail, status, progress, timing, choices, actions);
    const surface = { trigger, panel, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result, selection, libraryAnchor, readerAnchor };
    surfaces.set(doc, surface);

    trigger.addEventListener("click", () => {
      if (!panel.hidden) {
        setPanel(surface, false);
        return;
      }
      surface.items = null;
      const task = api.getJob();
      const options = task?.running ? [] : currentItems(surface);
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
    result.addEventListener("click", () => openResult(api.getJob()?.result));
    const outside = event => {
      if (!panel.hidden && !panel.contains(event.target) && !trigger.contains(event.target)) setPanel(surface, false);
    };
    const escape = event => {
      if (!panel.hidden && event.key === "Escape") setPanel(surface, false);
    };
    doc.addEventListener("pointerdown", outside, true);
    doc.addEventListener("keydown", escape);
    surface.cleanup = () => {
      doc.removeEventListener("pointerdown", outside, true);
      doc.removeEventListener("keydown", escape);
    };
    (doc.body || doc.documentElement).append(panel);
    syncTab(surface);
  }

  function updateSurface(surface) {
    const { trigger, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result } = surface;
    const task = api.getJob();
    const selected = surface.selection()[0];
    const translated = sourceKey(selected);
    trigger.textContent = task?.running
      ? (Number.isFinite(task.percent) ? `翻译 ${task.percent}%` : "翻译中…")
      : translated ? "查看原文" : "翻译文档";
    choices.replaceChildren();
    timing.hidden = !task?.running || !task.elapsed || Boolean(surface.items);
    if (!timing.hidden) {
      const minutes = Math.floor(task.elapsed / 60);
      const seconds = String(task.elapsed % 60).padStart(2, "0");
      timing.textContent = "已用时 " + minutes + ":" + seconds + " · 可收起面板继续阅读";
    }
    if (surface.items) {
      detail.textContent = "";
      status.textContent = surface.items.length ? "选择要翻译的文档"
        : "请选择 PDF、Office 文档、OpenDocument、EPUB、HTML、TXT、Markdown 或 CSV／TSV 附件。";
      for (const option of surface.items) {
        const button = node(choices.ownerDocument, "button", null, option.attachmentFilename || titleFor(option));
        button.addEventListener("click", () => launch(surface, option));
        choices.append(button);
      }
      progress.hidden = stopTask.hidden = retry.hidden = chooseAnother.hidden = result.hidden = true;
      return;
    }
    detail.textContent = task?.title || "";
    status.textContent = task?.status || "选择文档后即可离线翻译。";
    progress.hidden = !task?.running;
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
    const anchor = inLibrary ? libraryAnchor : readerAnchor;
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
      if (!libraryAnchor || !readerAnchor) return;
      mount(doc, () => {
        const tab = activeTab(window);
        if (!tab || tab.type === "library") return window.ZoteroPane.getSelectedItems();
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

