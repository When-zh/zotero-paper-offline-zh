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
    .pzq-choices { display:grid; gap:6px; max-height:290px; overflow:auto; }
    .pzq-list { display:grid; gap:5px; max-height:156px; overflow:auto; }
    .pzq-list label { overflow-wrap:anywhere; }
    .pzq-choices:has(.pzq-list) { max-height:none; }
    .pzq-batch-row progress { height:4px; margin:0; }
    .pzq-batch-row { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center;
      gap:4px 8px; padding:9px 10px; background:var(--tile); border-radius:8px; }
    .pzq-batch-row strong { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .pzq-batch-row small { color:var(--muted); overflow-wrap:anywhere; }
    .pzq-batch-row small[data-alert=true] { color:var(--warn); }
    .pzq-batch-row button { grid-column:2; grid-row:1/3; }
    .pzq-mode { display:block; padding:8px 10px; background:var(--tile); border-radius:8px;
      color:var(--ink); font-size:13px; cursor:pointer; }
    .pzq-mode input { vertical-align:middle; accent-color:var(--brand); margin:0 7px 2px 0; }
    .pzq-mode small { display:block; font-size:12px; color:var(--muted); margin:3px 0 0 21px; }
    .pzq-notice {display:block;font-size:12px;color:var(--muted);padding:4px 10px;line-height:1.6;}
    .pzq-choices button { text-align:left; overflow-wrap:anywhere; }
    .pzq-choices:has(.pzq-directions) { max-height:none; overflow:visible; }
    /* Zotero's toolbar button height is too short for a two-line guide. */
    .pzq-panel .pzq-guide button,.pzq-panel .pzq-directions button {
      appearance:none; box-sizing:border-box; display:flex; justify-content:center;
      height:auto!important; max-height:none!important; margin:0; min-width:0;
      line-height:1.4; white-space:normal; }
    .pzq-guide { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin:6px 0 3px; }
    .pzq-panel .pzq-guide button { background:var(--soft); border:1px solid transparent;
      color:var(--brand); padding:9px 11px; border-radius:9px; text-align:left;
      flex-direction:column; align-items:flex-start; min-height:58px; gap:3px; }
    .pzq-panel .pzq-guide button:hover,.pzq-panel .pzq-guide button[aria-expanded=true] { border-color:var(--brand); }
    .pzq-guide small { display:block; margin:0; color:var(--muted); font-size:12px; }
    .pzq-directions { display:grid; grid-template-columns:1fr 1fr; gap:7px; padding:8px 0 2px;
      position:sticky; bottom:0; background:var(--paper); }
    .pzq-panel .pzq-directions button { align-items:center; text-align:center;
      min-height:38px; padding:6px 4px; font-weight:600; }
    .pzq-mode:has(input:checked) { box-shadow:inset 3px 0 var(--brand); }
    .pzq-mode:has(input:disabled) { opacity:.65; cursor:default; }
    .pzq-options { display:grid; gap:0; background:var(--tile); border-radius:9px; overflow:hidden; }
    .pzq-options .pzq-mode { position:relative; border-radius:0; display:grid; grid-template-columns:auto auto minmax(0,1fr); align-items:center;
      column-gap:7px; padding:9px 10px; }
    .pzq-options .pzq-mode input { margin:0; }
    .pzq-options .pzq-mode + .pzq-mode::after { content:""; position:absolute;
      inset:0 0 auto 3px; height:1px; background:var(--line); }
    .pzq-options .pzq-mode small { margin:0; line-height:1.45; }
    .pzq-network { color:var(--brand); font-weight:600; font-size:12px; margin-top:4px; }
    .pzq-network[data-live=true] { color:var(--warn); }
    .pzq-detail { margin-top:10px; max-height:5em; }
    .pzq-row { margin-top:10px; }
    .pzq-notice { padding:2px 3px; }
    .pzq-panel:has(.pzq-directions) { padding-bottom:9px; }
    .pzq-panel:has(.pzq-guide):has(.pzq-directions) .pzq-row { display:none; }
    .pzq-panel:has(.pzq-guide):has(.pzq-directions) .pzq-status { margin:5px 0 0; }
    .pzq-panel:has(.pzq-directions) .pzq-detail { padding:8px 10px; }
    .pzq-panel:has(.pzq-list) .pzq-list { max-height:118px; }
    .pzq-panel:has(.pzq-list) .pzq-mode:not(.pzq-options .pzq-mode) { padding:5px 9px; }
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

  function launch(surface, item, reverse = false, mode = {}) {
    surface.items = null;
    activate(item, surface, reverse, mode).catch(error => {
      api.logError(error);
      surface.status.textContent = "无法打开此附件。";
    });
  }

  function currentItems(surface) {
    const items = surface.selection();
    if (items.length !== 1) {
      const unique = new Map();
      for (const item of items) for (const source of candidates(item)) unique.set(source.id,source);
      return [...unique.values()];
    }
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
    const direction = node(doc, "button", null, "切换方向");
    direction.addEventListener("click", () => {
      surface.items = [api.getJob().source];
      updateSurface(surface);
    });
    const collapse = node(doc, "button", "pzq-primary", "收起并继续");
    collapse.title = "收起面板，翻译继续运行";
    collapse.addEventListener("click", () => { setPanel(surface, false); trigger.focus(); });
    actions.append(direction, timing, stopTask, collapse, chooseAnother, retry, result);
    panel.append(header, detail, row, progress, status, review, choices, actions);
    const surface = { direction, phase, row, value, review, actions, collapse, trigger, panel, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result, selection, libraryAnchor, readerAnchor };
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
      if (!task?.running && !(task?.tasks && task.selectionID === surface.selectionID)) surface.items = options;
      updateSurface(surface);
    });
    close.addEventListener("click", () => {
      setPanel(surface, false);
      trigger.focus();
    });
    stopTask.addEventListener("click", () => cancel());
    chooseAnother.addEventListener("click", () => {
      const task = api.getJob();
      surface.items = candidates(task?.source?.parentItem).filter(item => item.id !== task?.source?.id);
      updateSurface(surface);
    });
    retry.addEventListener("click", () => {
      const source = api.getJob()?.source;
      if (source) launch(surface, source, api.getJob().reverse, api.getJob());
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
      const id = surface.selection().map(i=>i.id).join(",");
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

  function renderBatch(surface,batch) {
    const {detail,status,choices,phase,value,progress,actions,stopTask,collapse}=surface;
    const tasks=batch.tasks, total=tasks.length;
    const done=tasks.filter(t=>!t.running).length;
    const saved=tasks.filter(t=>t.result).length;
    const canceled=tasks.filter(t=>!t.running && t.canceled).length;
    const failed=done-saved-canceled;
    const queued=tasks.filter(t=>t.queued).length;
    detail.textContent=(batch.reverse?"中译英":"英译中")+" · "+total+" 篇";
    phase.textContent=batch.running?"批量翻译中":"批量处理结束";
    value.textContent="已处理 "+done+" / "+total;
    progress.setAttribute("aria-label","已处理文档数");
    progress.hidden=false; progress.max=total; progress.value=done;
    surface.row.dataset.alert=String(failed>0);
    status.textContent=[batch.running?"处理中 "+(total-done-queued)+" · 排队 "+queued:"", "成功 "+saved,
      failed?"失败 "+failed:"", canceled?"取消 "+canceled:""].filter(Boolean).join(" · ");
    for(const control of [surface.review,surface.direction,surface.retry,surface.result,surface.chooseAnother,surface.timing]) control.hidden=true;
    actions.hidden=false;
    stopTask.hidden=!batch.running;
    stopTask.disabled=!tasks.some(t=>t.running&&!t.canceled&&!t.saving);
    stopTask.textContent="取消全部";
    collapse.hidden=!batch.running;
    if(surface.batch!==batch){
      surface.again?.remove();
      surface.batch=batch;
      surface.renderedItems=null;
      surface.refreshPick=null;
      choices.replaceChildren();
      const doc=choices.ownerDocument;
      surface.batchRows=tasks.map((task,i)=>{
        const line=node(doc,"div","pzq-batch-row");
        const title=node(doc,"strong",null,(i+1)+". "+task.title);
        title.title=task.title;
        const text=node(doc,"small");
        const button=node(doc,"button");
        button.addEventListener("click",()=>{
          const t=batch.tasks[i];
          if(t.result) openResult(t.result,surface);
          else if(t.running) api.cancelOne(t);
          else api.retryBatch(t);
        });
        const bar=node(doc,"progress","pzq-progress");
        bar.max=100;
        bar.setAttribute("aria-label",task.title+" 当前阶段进度");
        line.append(title,text,button,bar);
        choices.append(line);
        return {line,text,button,bar};
      });
      const again=node(doc,"button",null,"重新选择本批文档");
      again.addEventListener("click",()=>{
        surface.items=batch.tasks.map(t=>t.source).filter(item=>!item.deleted);
        updateSurface(surface);
      });
      surface.again=again;
      actions.append(again);
    }
    surface.again.hidden=batch.running;
    tasks.forEach((t,i)=>{
      const entry=surface.batchRows[i];
      const {line,text,button,bar}=entry;
      const stamp=[t.status,t.percent,t.network,t.busy,t.canceled,t.saving,t.running,t.queued].join("|");
      if(entry.stamp===stamp) return;
      entry.stamp=stamp;
      bar.hidden=!t.running||t.queued||t.canceled||t.saving||!Number.isFinite(t.percent);
      if(!bar.hidden) bar.value=t.percent;
      line.dataset.state=t.result?"saved":t.queued?"queued":t.running?"active":t.canceled?"canceled":"failed";
      const percent=t.running&&!t.canceled&&!t.saving&&Number.isFinite(t.percent)?(t.estimated?"约 ":"")+t.percent+"% · ":"";
      text.textContent=percent+t.status+(t.reviewPages?.length?" 核对第 "+t.reviewPages.join("、")+" 页":"")+(t.network?" · "+t.network:"");
      text.dataset.alert=String((!t.running&&!t.result)||!!t.retained||!!t.reviewPages?.length);
      button.textContent=t.result?"打开":t.running?"取消":"重试";
      button.disabled=!!(t.running&&(t.saving||t.canceled))||(!t.running&&!t.result&&!!t.busy);
      button.setAttribute("aria-label",button.textContent+" "+t.title);
    });
  }

  function guide(choices,pdf) {
    const doc=choices.ownerDocument;
    const cards=node(doc,"div","pzq-guide");
    const info=node(doc,"div","pzq-notice");
    info.hidden=true;
    info.setAttribute("role","status");
    function card(name,hint,description){
      const b=node(doc,"button");
      b.setAttribute("aria-expanded","false");
      b.append(node(doc,"strong",null,name),node(doc,"small",null,hint));
      b.addEventListener("click",()=>{
        const show=b.getAttribute("aria-expanded")!=="true";
        for(const other of cards.children)other.setAttribute("aria-expanded","false");
        b.setAttribute("aria-expanded",String(show));
        info.textContent=description;
        info.hidden=!show;
      });
      cards.append(b);
    }
    card("批量翻译","Ctrl / Shift 多选","回到文库，按住 Ctrl 逐篇点选，或按 Shift 连选，再点工具栏「批量翻译」。最多同时处理两篇。");
    card("双语对照",pdf?"悬停译文看原文":"适用于 PDF","在 Zotero 主窗口打开新翻译的 PDF。鼠标停留约 0.6 秒看原文，Alt + 右键固定，Esc 关闭。");
    choices.append(cards,info);
  }

  function networkOptions(choices,batch) {
    const doc=choices.ownerDocument;
    const caption=node(doc,"div","pzq-network");
    const options=node(doc,"div","pzq-options");
    const notice=node(doc,"div","pzq-notice");
    notice.setAttribute("role","status");
    const option=(name,description,cls,enabled=false)=>{
      const label=node(doc,"label","pzq-mode");
      const box=node(doc,"input",cls);
      box.type="checkbox";
      box.checked=enabled;
      label.append(box,node(doc,"strong",null,name),node(doc,"small",null,description));
      options.append(label);
      return box;
    };
    const terms=option("联网查词","向维基百科发送候选术语。","pzq-terms",api.termsEnabled());
    if(!batch)terms.addEventListener("change",()=>api.setTerms(terms.checked));
    let cloud,review;
    if(api.cloudHost){
      cloud=option("云端加速","电脑忙时，并行翻译部分原文。","pzq-cloud");
      review=option("智能精校","云端重译未通过校验的片段。","pzq-cloud-review");
      notice.title=api.cloudHost;
    }
    function update(){
      const live=!!(cloud?.checked||review?.checked);
      caption.dataset.live=String(live);
      caption.textContent=live?"已选择云端辅助 · 仅本次及重试":"正文在本机翻译";
      notice.hidden=!cloud;
      notice.textContent=live?
        (batch?"每份勾选的文档":"本篇文档")+"每次最多发送 12,000 字符，经 Cloudflare 转发至阿里云百炼，可能跨境。保密材料请关闭联网功能。":
        "免费体验 · 额度用完或连接失败时自动转回本机。";
    }
    options.addEventListener("change",update);
    update();
    choices.append(caption,options,notice);
    return ()=>({terms:terms.checked,cloud:!!cloud?.checked,review:!!review?.checked});
  }

  function updateSurface(surface) {
    const { trigger, detail, status, progress, timing, choices, stopTask, retry, chooseAnother, result } = surface;
    const task = api.getJob();
    const selected = singleItem(surface);
    surface.selectionID = surface.selection().map(i=>i.id).join(",");
    const translated = sourceKey(selected);
    const report = task?.result && !translated && selected?.id === task.source?.id &&
      (task.reviewPages?.length || task.retained);
    const percentage = (task?.estimated ? "约 " : "") + task?.percent + "%";
    const label = task?.tasks && (task.running || (!surface.items && task.selectionID === surface.selectionID))
      ? (task.running ? "批量翻译 " + task.tasks.filter(t=>!t.running).length + "/" + task.tasks.length : "批量结果")
      : report ? "核对译文" : task?.running
      ? (Number.isFinite(task.percent) ? `${/下载/.test(task.status) ? "下载" : "翻译"} ${percentage}` :
         Number.isFinite(task.blocks) && /正在翻译正文/.test(task.status) ? `已处理 ${task.blocks} 块` : "翻译中…")
      : translated ? "查看原文" : surface.selection().length>1 ? "批量翻译" : "翻译文档";
    if (trigger.textContent !== label) {
      trigger.textContent = label;
      trigger.title = "论文离线译 " + version + " · " + label +
        (translated && /-r6\.pdf$/i.test(selected.attachmentFilename) ? " · 悬停 0.6 秒看原文，按住 Alt 右键固定，Esc 关闭" : "");
    }
    if (task?.tasks && !surface.items) return renderBatch(surface,task);
    if (surface.batch || surface.renderedItems !== surface.items) choices.replaceChildren();
    surface.again?.remove();
    surface.batch = null;
    surface.batchRows = null;
    progress.setAttribute("aria-label","当前阶段进度");
    stopTask.textContent = "取消翻译";
    const { phase, row, value, review, actions, collapse } = surface;
    const running = task?.running && !surface.items;
    const flagged = task?.reviewPages?.length || task?.retained;
    const stage = task?.status || "";
    phase.textContent = surface.items ? (surface.items.length === 1 ? "单篇翻译" : "选择文档") : running ?
      (task.canceled ? "正在停止" : task.saving ? "保存译文" :
       /下载/.test(stage) ? "下载模型" : /检查译文/.test(stage) ? "检查译文" :
       /正文|翻译当前|翻译文档/.test(stage) ? ((task.cloud || task.review) ? "正文翻译" : "本地翻译") :
       /排版|绘制|字体|保存 PDF/.test(stage) ? "生成译文" :
       /整理|分栏|版面|公式|识别段落/.test(stage) ? "处理版面" : "准备文档") :
      task?.result ? (flagged ? "建议核对" : "翻译完成") : task?.canceled ? "已取消" : "需要处理";
    row.dataset.alert = String(!surface.items && !running && (!task?.result || !!flagged));
    value.textContent = running && !task.saving && !task.canceled && Number.isFinite(task.percent)
      ? percentage : "";
    review.hidden = Boolean(surface.items || !task?.reviewPages?.length);
    review.textContent = review.hidden ? "" : "第 " + task.reviewPages.join("、") +
      (task.reverse ? " 页请核对数字、公式、残留中文及英文断词。"
                    : " 页检测到连续英文，可能包含参考文献或专名，请对照原文确认。");
    actions.hidden = Boolean(surface.items);
    surface.direction.hidden = !task?.source || Boolean(task.running);
    collapse.hidden = !running || task.canceled || task.saving;
    timing.hidden = !Number.isFinite(task?.elapsed) || Boolean(surface.items);
    if (!timing.hidden) {
      const minutes = Math.floor(task.elapsed / 60);
      const seconds = String(task.elapsed % 60).padStart(2, "0");
      timing.textContent = "已用时 " + minutes + ":" + seconds;
    }
    if (surface.items) {
      const single = surface.items.length === 1;
      detail.textContent = single ? titleFor(surface.items[0]) : "";
      status.textContent = single ? (/\.pdf$/i.test(surface.items[0].attachmentFilename) ? "保留原件，译文另存为 PDF 附件。" : "译文将另存为附件，原文保留。") : surface.items.length ? "选择要翻译的文档"
        : "请选择 PDF、Office 文档、OpenDocument、EPUB、HTML、TXT、Markdown 或 CSV／TSV 附件。";
      if (surface.items === surface.renderedItems) {
        surface.refreshPick?.();
        return;
      }
      surface.refreshPick=null;
      surface.renderedItems = surface.items;
      const doc = choices.ownerDocument;
      if (single || !surface.items.length) guide(choices,single && /\.pdf$/i.test(surface.items[0].attachmentFilename));
      if (task?.tasks) {
        const history=node(doc,"button",null,"查看上次批量结果");
        history.addEventListener("click",()=>{surface.items=null;updateSurface(surface);});
        choices.append(history);
      }
      const directions=node(doc,"div","pzq-directions");
      if (surface.items.length>1) {
        const items=surface.items;
        phase.textContent="批量翻译";
        status.textContent="勾选原附件，统一选择方向。已有译文直接复用。";
        detail.textContent=api.batchLimit()===2 ? "最多同时翻译 2 篇，其余自动排队" : "设备资源有限，将逐篇翻译";
        const list=node(doc,"div","pzq-list");
        const controls=[];
        const toggle=node(doc,"button","pzq-toggle");
        const refresh=surface.refreshPick=()=>{
          phase.textContent="批量翻译";
          status.textContent="统一选择方向。开启云端辅助或重新翻译会另存新译文。";
          detail.textContent=api.batchLimit()===2?"最多同时翻译 2 篇，其余自动排队":"设备资源有限，将逐篇翻译";
          const count=controls.filter(c=>c.checked).length;
          toggle.textContent=count===items.length?"取消全选":"全选";
          value.textContent="已选 "+count+" / "+items.length;
          for(const b of choices.querySelectorAll(".pzq-start")) b.disabled=!count;
        };
        for(const item of items){
          const label=node(doc,"label","pzq-mode");
          const box=node(doc,"input","pzq-pick");
          box.type="checkbox";box.checked=true;
          box.addEventListener("change",refresh);
          controls.push(box);
          label.append(box,node(doc,"span",null,titleFor(item)));
          label.title=item.attachmentFilename;
          list.append(label);
        }
        toggle.addEventListener("click",()=>{
          const pick=controls.some(c=>!c.checked);
          controls.forEach(c=>{c.checked=pick;});
          refresh();
        });
        choices.append(toggle,list);
        const serial=node(doc,"input");serial.type="checkbox";
        if(api.batchLimit()>1){
          const label=node(doc,"label","pzq-mode");
          label.append(serial,node(doc,"span",null,"逐篇翻译 · 减少同时占用的内存"));
          choices.append(label);
        }
        const readOptions=networkOptions(choices,true);
        const fresh=node(doc,"input");fresh.type="checkbox";
        const freshLabel=node(doc,"label","pzq-mode");
        freshLabel.append(fresh,node(doc,"span",null,"重新翻译 · 保留已有译文"));
        choices.append(freshLabel);
        for(const reverse of [false,true]){
          const button=node(doc,"button","pzq-start",reverse?"中文 → 英文":"英文 → 简体中文");
          button.addEventListener("click",()=>{
            const picked=items.filter((_,i)=>controls[i].checked);
            if(!picked.length || api.getJob()?.running) return;
            surface.items=null;
            api.startBatch(picked,reverse,{...readOptions(),fresh:fresh.checked,serial:serial.checked,selectionID:surface.selectionID});
          });
          directions.append(button);
        }
        choices.append(directions);
        refresh();
      } else if (single) {
        const option = (title, note, enabled) => {
          const wrapper = node(doc, "label", "pzq-mode");
          const box = node(doc, "input");
          box.type = "checkbox";
          box.checked = enabled;
          wrapper.append(box, node(doc, "strong", null, title), node(doc, "small", null, note));
          choices.append(wrapper);
          return box;
        };
        const readOptions=networkOptions(choices,false);
        const source = surface.items[0];
        const fresh = (api.findResult(source, false) || api.findResult(source, true))
          ? option("重新翻译", "另存一份，保留已有译文。", false) : null;
        for (const reverse of [false, true]) {
          const button = node(choices.ownerDocument, "button", null, reverse ? "中文 → 英文" : "英文 → 简体中文");
          button.addEventListener("click", () => {
            launch(surface, source, reverse, { ...readOptions(),
              fresh: !!fresh?.checked });
          });
          directions.append(button);
        }
        choices.append(directions);
      }
      if(directions.firstChild)directions.firstChild.classList.add("pzq-primary");
      progress.hidden = stopTask.hidden = retry.hidden = chooseAnother.hidden = result.hidden = true;
      return;
    }
    surface.renderedItems = null;
    surface.refreshPick=null;
    detail.textContent = task?.title ? (task.reverse ? "中译英 · " : "英译中 · ") + task.title : "";
    status.textContent = (task?.status || "选择文档后即可离线翻译。") +
      (task?.network && !task.canceled ? " · " + task.network : "");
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

  function bindParallel(surface, tab) {
    surface.parallelStop?.();
    const item = tab?.data?.itemID && Zotero.Items.get(tab.data.itemID);
    if (!item || !sourceKey(item) || !/-r6\.pdf$/i.test(item.attachmentFilename)) return;
    const host = surface.trigger.ownerDocument.defaultView;
    let disposed = false, retry, detach;
    surface.parallelStop = () => {
      disposed = true;
      host.clearTimeout(retry);
      try { detach?.(); } catch (_) { /* Tab already destroyed. */ }
    };
    api.loadIndex(item).then(index => {
      if (!index) return;
      function connect(n) {
        if (disposed) return;
        try {
          const reader = Zotero.Reader.getByTabID(tab.id);
          const outer = reader?._iframeWindow?.wrappedJSObject;
          const frame = outer?._reader?._primaryView?._iframeWindow || outer?.document.querySelector("iframe")?.contentWindow;
          const win = frame?.wrappedJSObject || frame;
          const viewer = win?.PDFViewerApplication?.pdfViewer;
          if (viewer?.getPageView(0)?.viewport && win.document.querySelector(".page")) {
            detach = installParallel(host,win,viewer,index);
            return;
          }
        } catch (error) {
          // Reader objects can be replaced while a PDF is opening.
          if (n === 480) api.logError(error);
        }
        if (n < 480) retry = host.setTimeout(() => connect(n+1),250);
      }
      connect(0);
    }).catch(api.logError);
  }

  function installParallel(host,win,viewer,index) {
    const doc = win.document;
    let timer, card, current, pinned;
    function hide() {
      host.clearTimeout(timer);
      card?.remove();
      current = card = null;
      pinned = false;
    }
    function hit(e) {
      const page = e.target.closest?.(".page[data-page-number]");
      const number = page?.dataset.pageNumber;
      const rows = index[number];
      if (!rows) return;
      const vp = viewer.getPageView(Number(number)-1)?.viewport;
      if (!vp) return;
      const rect = (page.querySelector("canvas") || page).getBoundingClientRect();
      const [x,y] = vp.convertToPdfPoint((e.clientX-rect.left)*vp.width/rect.width,
                                         (e.clientY-rect.top)*vp.height/rect.height);
      return rows.find(([,boxes]) => boxes.some(([l,b,r,t]) => x>=l && x<=r && y>=b && y<=t));
    }
    function show(row,x,y,lock) {
      hide();
      current = row;
      pinned = lock;
      card = node(doc,"aside","pzq-original");
      card.setAttribute("role","tooltip");
      card.style.cssText = "position:fixed;z-index:2147483646;box-sizing:border-box;width:max-content;max-width:min(460px,90vw);max-height:42vh;overflow:auto;background:#fcfdfb;color:#162f36;padding:12px 16px;border:1px solid #aacac3;border-radius:10px;box-shadow:0 5px 24px #102f3533;font:15px/1.65 system-ui,sans-serif;white-space:pre-wrap;overflow-wrap:anywhere;pointer-events:"+(lock?"auto":"none");
      const head = node(doc,"div",null,lock ? "原文    ·    Esc 关闭" : "原文    ·    Alt + 右键固定");
      head.style.cssText = "font:600 12px/2 system-ui;color:#086e67";
      card.append(head,node(doc,"div",null,row[0]));
      doc.body.append(card);
      card.style.left = Math.max(6,Math.min(x+10,win.innerWidth-card.offsetWidth-10))+"px";
      card.style.top = (y+22+card.offsetHeight<win.innerHeight ? y+22 : Math.max(6,y-card.offsetHeight-16))+"px";
    }
    function move(e) {
      if (pinned) return;
      if (e.buttons || !win.getSelection()?.isCollapsed) return hide();
      const row = hit(e);
      if (row && current===row && card) return;
      hide();
      if (!row) return;
      const x=e.clientX,y=e.clientY;
      timer = host.setTimeout(() => show(row,x,y,false),600);
    }
    function context(e) {
      if (!e.altKey) return hide();
      const row = hit(e);
      if (!row) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      show(row,e.clientX,e.clientY,true);
    }
    const handlers = {
      mousemove:move, contextmenu:context,
      mousedown:e => { if (!card?.contains(e.target)) hide(); },
      keydown:e => { if (e.key==="Escape") hide(); },
      scroll:e => { if (e.target!==card) hide(); },
      mouseout:e => { if (!e.relatedTarget && !pinned) hide(); },
      pagehide:hide
    };
    for (const [type,fn] of Object.entries(handlers)) win.addEventListener(type,fn,true,true);
    return () => {
      hide();
      for (const [type,fn] of Object.entries(handlers)) win.removeEventListener(type,fn,true);
    };
  }

  function syncTab(surface) {
    const { trigger, libraryAnchor, readerAnchor } = surface;
    const tab = activeTab(trigger.ownerDocument.defaultView);
    const inLibrary = !tab || tab.type === "library";
    const pane = trigger.ownerDocument.defaultView.ZoteroPane;
    surface.bind();
    bindParallel(surface, tab);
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
      surface.parallelStop?.();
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
        notify(event,type,ids,extra) {
          if (type === "item") {
            if (event === "delete") for (const id of ids) {
              api.dropIndex(extra?.[id]).catch(api.logError);
            }
            return;
          }
          if (event === "select" || event === "load") {
            for (const surface of surfaces.values()) syncTab(surface);
          }
        },
      }, ["tab","item"], "paper-zh-quality-offline");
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
    readerOpened(win,item) {
      const tab = activeTab(win);
      const surface = surfaces.get(win.document);
      if (surface && tab?.data?.itemID === item.id) bindParallel(surface,tab);
    },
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

