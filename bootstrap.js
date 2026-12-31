const pluginID = "paper-zh-quality@local.codex";
const qualityTitle = reverse => reverse ? "英文译文 · " : "精校中文 · ";
const formats = {
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  odt: "application/vnd.oasis.opendocument.text",
  ods: "application/vnd.oasis.opendocument.spreadsheet",
  odp: "application/vnd.oasis.opendocument.presentation",
  epub: "application/epub+zip",
  html: "text/html",
  htm: "text/html",
  xhtml: "application/xhtml+xml",
  txt: "text/plain",
  md: "text/markdown",
  markdown: "text/markdown",
  csv: "text/csv",
  tsv: "text/tab-separated-values",
};
let addonURI;
let runtimeVersion;
let stopped;
let job;
let view;
let runtimeTask;

// Set only after the operator has provisioned and verified the service.
const serviceURL = "";
function indexPath(item) {
  return PathUtils.join(Services.dirsvc.get("ProfD", Ci.nsIFile).path, "paper-zh-runtime",
    "parallel", item.libraryID + "-" + item.key + ".json");
}
async function dropIndex(item) {
  if (Number.isInteger(item?.libraryID) && /^[A-Z0-9]{8}$/.test(item.key)) {
    await IOUtils.remove(indexPath(item), {ignoreAbsent:true});
  }
}
async function loadIndex(item) {
  const path = indexPath(item);
  return await IOUtils.exists(path) ? IOUtils.readJSON(path) : null;
}

function install() {}

function startup({ rootURI, version }) {
  addonURI = rootURI;
  runtimeVersion = version;
  stopped = false;
  if (!Zotero.isWin) return;
  const ui = {};
  Services.scriptloader.loadSubScript(rootURI + "view.js", ui, "UTF-8");
  view = ui.createView({
    Zotero, candidates, sourceKey, titleFor, activate, cancel, openAttachment,
    version, findResult, loadIndex, dropIndex,
    cloudHost: serviceURL ? Services.io.newURI(serviceURL).host : "",
    termsEnabled: () => Zotero.Prefs.get("extensions." + pluginID + ".termLookup", true) === true,
    setTerms: enabled => Zotero.Prefs.set("extensions." + pluginID + ".termLookup", enabled, true),
    getJob: () => job, startBatch, cancelOne, retryBatch, batchLimit,
    logError: error => Zotero.logError(error),
  });
  view.start();
  for (const window of Zotero.getMainWindows()) view.mountLibrary(window);
}

function onMainWindowLoad({ window }) {
  view?.mountLibrary(window);
}

function onLibraryViewLoad({ window }) {
  view?.mountLibrary(window);
}

function onMainWindowUnload({ window }) {
  view?.unmount(window.document);
}

function shutdown() {
  stopped = true;
  cancel();
  view?.stop();
  view = null;
}

function uninstall() {}

function isSource(item) {
  return Boolean(item && !item.deleted && item.isFileAttachment() && formatFor(item) && !sourceKey(item));
}

function formatFor(item) {
  const ext = /\.([a-z0-9]+)$/i.exec(item?.attachmentFilename || "")?.[1].toLowerCase();
  return Object.hasOwn(formats, ext) ? ext : null;
}

function sourceKey(item) {
  if (!item?.isFileAttachment() || !formatFor(item)) return null;
  return /^paper-zh-(?:(?:layout|en)-)?([A-Z0-9]{8})(?:-r\d+)?\.[a-z0-9]+$/i.exec(item.attachmentFilename)?.[1];
}

async function openAttachment(item, surface) {
  const owner = surface?.trigger?.ownerDocument?.defaultView;
  const win = owner && !owner.closed ? owner : Zotero.getMainWindow();
  if (item.isPDFAttachment() || formatFor(item) === "epub") {
    await Zotero.Reader.open(item.id, undefined, { window: win });
    view?.readerOpened(win,item);
  } else {
    const pane = win?.ZoteroPane;
    if (pane) await pane.viewAttachment(item.id);
  }
}

function candidates(item) {
  if (!item || item.deleted) return [];
  if (isSource(item)) return [item];
  return item.isRegularItem() ? Zotero.Items.get(item.getAttachments()).filter(isSource) : [];
}

function attachName(source, reverse) {
  const format = formatFor(source);
  const revision = "-r6";
  return `paper-zh-${reverse ? "en-" : ""}${source.key}${revision}.${format}`;
}

function titleFor(source) {
  const title = source.getField("title")?.trim();
  if (title && !/^(pdf|full text pdf|全文|全文 pdf)$/i.test(title)) return title;
  return source.attachmentFilename?.replace(/\.[a-z0-9]+$/i, "") || source.parentItem?.getField("title") || "文档";
}

function findResult(source, reverse) {
  if (source.parentItem) {
    return Zotero.Items.get(source.parentItem.getAttachments())
      .slice().sort((a,b) => b.id - a.id)
      .find(item => !item.deleted && item.isFileAttachment()
        && item.attachmentFilename === attachName(source, reverse) && item.getField("title").startsWith(qualityTitle(reverse)));
  }
  const key = Zotero.Prefs.get(`extensions.${pluginID}.${reverse ? "englishResult400" : "layoutResult320"}.${source.libraryID}.${source.key}`, true);
  if (!key) return null;
  const item = Zotero.Items.getByLibraryAndKey(source.libraryID, key);
  return item && !item.deleted && item.attachmentFilename === attachName(source, reverse) ? item : null;
}

function runtime() {
  runtimeTask ??= prepareRuntime().catch(error => {
    runtimeTask = null;
    throw error;
  });
  return runtimeTask;
}

async function prepareRuntime() {
  const dir = Services.dirsvc.get("ProfD", Ci.nsIFile).path;
  const destination = PathUtils.join(dir, "paper-zh-runtime", runtimeVersion + "-release4");
  const ready = PathUtils.join(destination, ".ready");
  if (await IOUtils.exists(ready) && await IOUtils.exists(PathUtils.join(destination, "pythonw.exe"))) {
    return destination;
  }

  await IOUtils.makeDirectory(destination, { createAncestors: true });
  const file = Services.io.newURI(addonURI).QueryInterface(Ci.nsIJARURI)
    .JARFile.QueryInterface(Ci.nsIFileURL).file;
  const reader = Cc["@mozilla.org/libjar/zip-reader;1"].createInstance(Ci.nsIZipReader);
  reader.open(file);
  try {
    const directories = new Set();
    const members = reader.findEntries(null);
    let index = 0;
    while (members.hasMore()) {
      if (stopped) throw new Error("Plugin disabled during setup");
      const entry = members.getNext();
      if (!entry.startsWith("runtime/") || entry.endsWith("/")) continue;
      const parts = entry.slice("runtime/".length).split("/");
      if (parts.some(part => !part || part === "." || part === ".." || /[:\\]/.test(part))) {
        throw new Error("Invalid runtime archive path");
      }
      const path = PathUtils.join(destination, ...parts);
      const parent = PathUtils.parent(path);
      if (!directories.has(parent)) {
        await IOUtils.makeDirectory(parent, { createAncestors: true, ignoreExisting: true });
        directories.add(parent);
      }
      await IOUtils.remove(path, { ignoreAbsent: true });
      try {
        reader.extract(entry, Zotero.File.pathToFile(path));
      } catch (error) {
        throw new Error(`Unable to unpack ${entry}: ${error}`, { cause: error });
      }
      if (++index % 24 === 0) {
        if (index % 240 === 0 && job?.running && !job.canceled) {
          for (const task of job.tasks || [job]) {
            if (task.running && !task.queued && !task.canceled) {
              publish(task, { status: "首次准备组件 · 已解包 " + index + " 个文件" });
            }
          }
        }
        await Zotero.Promise.delay(1);
      }
    }
  } finally {
    reader.close();
  }
  await IOUtils.writeUTF8(ready, runtimeVersion);
  return destination;
}

async function readState(file) {
  try {
    return await IOUtils.readJSON(file);
  } catch (error) {
    if (error.name === "NotFoundError" || error.name === "NotReadableError" || error.name === "SyntaxError") return {};
    Zotero.debug(`论文离线译暂时无法读取进度 ${error}`);
    return {};
  }
}

function publish(task, patch) {
  if (job !== task && !job?.tasks?.includes(task)) return;
  Object.assign(task, patch);
  view?.update();
}

function batchLimit() {
  try {
    const ram = Number(Services.sysinfo.getProperty("memsize"));
    const cpus = Number(Services.sysinfo.getProperty("cpucount"));
    if ((ram > 0 && ram < 7.5 * 1024 ** 3) || (cpus > 0 && cpus < 4)) return 1;
  } catch {}
  return 2;
}

function cancelOne(task, defer=false) {
  if (!task?.running || task.saving || task.canceled) return;
  const queued = task.queued;
  Object.assign(task, { canceled:true, queued:false, running:!queued, status:queued ? "已取消" : "正在取消…" });
  if (task.process) void task.process.kill(0).catch(Zotero.logError);
  if (!defer) view?.update();
}

function cancel() {
  if (job?.tasks) {
    for (const task of job.tasks) cancelOne(task,true);
    pump(job);
  } else cancelOne(job);
}

function makeTask(source, reverse, mode) {
  return { source, reverse, fresh: !!mode.fresh, terms: !!mode.terms, cloud: !!mode.cloud && !!serviceURL,
    review: !!mode.review && !!serviceURL, started: Date.now(), running: true,
    status: "正在检查文档…", title: titleFor(source) };
}

function startBatch(items, reverse, mode) {
  if (stopped || job?.running) return;
  const unique = new Map(items.filter(isSource).map(item=>[item.id,item]));
  if (!unique.size) return;
  const limit = mode.serial ? 1 : Math.min(unique.size,batchLimit());
  const tasks = Array.from(unique.values(), source=>({
    ...makeTask(source,reverse,mode), queued:true, status:"等待翻译", parallel:limit>1
  }));
  job = {tasks, limit, active:0, running:true, reverse, selectionID:mode.selectionID};
  pump(job);
}

function retryBatch(task) {
  if (stopped || !job?.tasks?.includes(task) || task.running || task.result || task.busy) return;
  const next = {...makeTask(task.source,task.reverse,task), queued:true, status:"等待重试", parallel:task.parallel};
  job.tasks[job.tasks.indexOf(task)] = next;
  pump(job);
}

function pump(batch) {
  if (batch !== job) return;
  while (!stopped && batch.active < batch.limit) {
    const task = batch.tasks.find(t=>t.queued);
    if (!task) break;
    Object.assign(task,{queued:false,busy:true,started:Date.now(),status:"正在检查文档…"});
    batch.active++;
    batch.running=true;
    runTask(task,null,true).finally(()=>{
      task.busy=false;
      batch.active--;
      pump(batch);
    });
  }
  batch.running = batch.active>0 || batch.tasks.some(t=>t.queued);
  view?.update();
}

async function spawn(task, engine, args) {
  const { Subprocess } = ChromeUtils.importESModule("resource://gre/modules/Subprocess.sys.mjs");
  task.process = await Subprocess.call({
    command: PathUtils.join(engine, "pythonw.exe"),
    arguments: [PathUtils.join(engine, "academic.py"), ...args, engine, ...(task.parallel ? ["--batch"] : []), ...(task.reverse ? ["--to-en"] : []),
      ...(task.terms ? ["--terms"] : []), ...(task.cloud ? ["--cloud"] : []), ...(task.review ? ["--review"] : [])],
    ...((task.cloud || task.review) ? {environment: {PAPER_ZH_SERVICE:serviceURL}, environmentAppend:true} : {}),
    workdir: engine
  });
  if (task.canceled || stopped) await task.process.kill(0);
  return task.process.wait();
}

function waitHint(stage, idle, modelAge = Infinity) {
  if (idle >= 15 && modelAge < 15 && /正文|翻译当前|翻译文档|整理标题/.test(stage)) {
    return ` · 本阶段计数已保持 ${idle} 秒，最近 15 秒内模型日志有更新。`;
  }
  if (idle < 90) return "";
  const reason = /下载/.test(stage) ? "请检查网络和磁盘空间。"
    : /正文|翻译当前|翻译文档|整理标题/.test(stage) ? "长段落或本地模型运算较慢时可能需要更多时间。"
    : /模型|启动/.test(stage) ? "请检查可用内存和安全软件拦截记录。"
    : "复杂版面可能耗时较长。";
  return ` · 已有 ${idle} 秒未收到新进度。${reason}` +
    (idle >= 300 ? "若仍无变化，可以取消后重试，或提供当前阶段和插件版本以便排查。" : "");
}

async function activate(source, initiatingWindow, reverse = false, mode = {}) {
  if (stopped || !source || job?.running) return;
  if (!isSource(source)) {
    const key = sourceKey(source);
    const original = key && Zotero.Items.getByLibraryAndKey(source.libraryID, key);
    if (isSource(original)) await openAttachment(original, initiatingWindow);
    return;
  }
  job = makeTask(source,reverse,mode);
  view?.update();
  return runTask(job,initiatingWindow,false);
}

async function runTask(task, initiatingWindow, batch) {
  const {source,reverse}=task;
  const format = formatFor(source);
  let folder;
  let timer;
  try {
    const existing = !task.cloud && !task.review && !task.fresh && findResult(source, reverse);
    if (existing && await existing.fileExists() && !task.canceled) {
      publish(task, { running: false, result: existing, status: "已找到译文" });
      if (batch) return;
      view?.closePanels();
      await openAttachment(existing, initiatingWindow);
      return;
    }
    const library = Zotero.Libraries.get(source.libraryID);
    if (!library.editable || !library.filesEditable) {
      publish(task, { running: false, status: "当前文库没有保存附件的权限。" });
      return;
    }
    if (source.deleted) throw Object.assign(new Error("原文已删除。"),{userMessage:true});
    const input = await source.getFilePathAsync();
    if (!input) {
      publish(task, { running: false, status: "原文件尚未下载。请先打开原文，再点翻译。" });
      return;
    }

    publish(task, { status: "正在准备离线模型… 首次使用需要解包。" });
    const engine = await runtime();
    if (stopped || task.canceled) return;
    folder = await IOUtils.createUniqueDirectory(PathUtils.tempDir, "zotero-paper-zh");
    const output = PathUtils.join(folder, attachName(source, reverse));
    const status = PathUtils.join(folder, "progress.json");
    publish(task, { status: "正在读取原文…" });
    let lastChange = Date.now(), previous;
    const inferenceLog = PathUtils.join(folder, "inference.log");
    let logSize, lastWrite = 0;
    timer = setInterval(async () => {
      const state = await readState(status);
      if (state.error) return;
      const { percent } = state;
      const raw = state.stage || "正在启动翻译程序…";
      const mark = JSON.stringify([raw, percent, state.step]);
      if (mark !== previous) {
        previous = mark;
        lastChange = Date.now();
      }
      const idle = Math.floor((Date.now() - lastChange) / 1000);
      // Inspect only file metadata. Windows may defer timestamps while the handle is open.
      let modelAge = Infinity;
      if (idle >= 15 && /正文|翻译当前|翻译文档|整理标题/.test(raw)) {
        const stat = await IOUtils.stat(inferenceLog).catch(() => null);
        if (stat) {
          if (logSize !== undefined && logSize !== stat.size) lastWrite = Date.now();
          logSize = stat.size;
          modelAge = (Date.now() - Math.max(lastWrite, stat.lastModified || 0)) / 1000;
        }
      }
      const stage = raw + waitHint(raw, idle, modelAge);
      const elapsed = Math.floor((Date.now() - task.started) / 1000);
      if (!task.canceled && !task.saving && task.running && stage &&
          (stage !== task.status || percent !== task.percent || elapsed !== task.elapsed)) {
        publish(task, { status: stage, percent, elapsed, blocks: state.blocks,
          estimated: !!state.estimated, network: state.network || "" });
      }
    }, 650);
    if (task.canceled || stopped) return;
    const { exitCode } = await spawn(task, engine, [input, output, status]);
    if (stopped || task.canceled) return;
    if (exitCode !== 0 || !await IOUtils.exists(output)) {
      const state = await readState(status);
      const log = PathUtils.join(folder, "error.log");
      const details = await IOUtils.readUTF8(log).catch(() => "");
      if (details) Zotero.logError(details);
      if (details || !state.error) {
        const report = [
          new Date().toISOString(), `插件 ${runtimeVersion}，退出代码 ${exitCode}`,
          state.error || state.stage || "未收到翻译进度", details
        ].join("\n");
        const history = PathUtils.join(PathUtils.parent(engine), `last-error-${runtimeVersion}.log`);
        await IOUtils.writeUTF8(history, report, { tmpPath: history + "." + source.key + ".tmp" }).catch(Zotero.logError);
      }
      const error = new Error(state.error || `本地翻译程序在「${state.stage || "启动"}」意外退出（代码 ${exitCode}）。请检查可用内存和安全软件拦截记录后重试。`);
      error.userMessage = true;
      error.retryable = state.retryable !== false;
      throw error;
    }
    if (task.canceled || stopped) return;
    publish(task, { saving: true, status: "正在保存到 Zotero…" });
    const result = await Zotero.Attachments.importFromFile({
      file: output,
      libraryID: source.libraryID,
      parentItemID: source.parentItemID || undefined,
      collections: source.parentItemID ? undefined : source.getCollections(),
      title: qualityTitle(reverse) + task.title,
      contentType: formats[format]
    });
    let parallel = false;
    if (format === "pdf") {
      try {
        const path = indexPath(result);
        const file = output.slice(0,-4) + ".pairs.json";
        if (await IOUtils.exists(file)) {
          await IOUtils.makeDirectory(PathUtils.parent(path), {createAncestors:true});
          await IOUtils.copy(file,path);
          parallel = true;
        }
      } catch (error) { Zotero.logError(error); }
    }
    if (!source.parentItemID) {
      Zotero.Prefs.set(`extensions.${pluginID}.${reverse ? "englishResult400" : "layoutResult320"}.${source.libraryID}.${source.key}`, result.key, true);
    }
    const { retained, reviewPages = [], blocks, network } = await readState(status);
    const finished = "译文已保存" +
      (retained ? "，" + retained + " 个文本块可能保留原文" : "") +
      (reviewPages.length ? "，请核对下列页面。" : "。") +
      (parallel ? "悬停译文可查看原文。" : format === "pdf" ? "未找到可对照的句段。" : "");
    publish(task, { running: false, saving: false, result, status: finished, retained, reviewPages, blocks, network,
      elapsed: Math.floor((Date.now() - task.started) / 1000) });
    const main = Zotero.getMainWindow();
    if (!batch && main && view?.canOpenResult(initiatingWindow, source) &&
        ((!reviewPages.length && !retained) || initiatingWindow.panel.hidden)) {
      view.closePanels();
      await openAttachment(result, initiatingWindow);
    }
  } catch (error) {
    if (!stopped && !task.canceled) {
      if (!error.userMessage) Zotero.logError(error);
      publish(task, { running: false, saving:false, retryable: error.retryable !== false, status: task.result
        ? "已保存，点击「打开译文」重试。"
        : error.userMessage ? error.message : task.saving
          ? "译文未能保存到 Zotero。请检查文库写入权限和磁盘空间后重试。"
          : `「${task.status}」未完成。请检查文件访问权限、磁盘空间和安全软件拦截记录后重试。` });
    }
  } finally {
    if (timer) clearInterval(timer);
    if (task.canceled) publish(task, { running: false, status: "已取消。可重新翻译。" });
    if (folder) {
      await IOUtils.remove(folder, { recursive: true, ignoreAbsent: true }).catch(Zotero.logError);
    }
  }
}

