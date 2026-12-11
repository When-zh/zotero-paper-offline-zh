const pluginID = "paper-zh-quality@local.codex";
const qualityTitle = "精校中文 · ";
let addonURI;
let runtimeVersion;
let stopped;
let job;
let view;
let runtimeTask;

async function install() {
  const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  const addon = await AddonManager.getAddonByID(pluginID);
  if (addon) addon.applyBackgroundUpdates = AddonManager.AUTOUPDATE_DISABLE;
}

function startup({ rootURI, version }) {
  addonURI = rootURI;
  runtimeVersion = version;
  stopped = false;
  if (!Zotero.isWin) return;
  const ui = {};
  Services.scriptloader.loadSubScript(rootURI + "view.js", ui, "UTF-8");
  view = ui.createView({
    Zotero, candidates, isSource, titleFor, activate, cancel,
    getJob: () => job,
    logError: error => Zotero.logError(error),
  });
  view.start();
  for (const window of Zotero.getMainWindows()) view.mountLibrary(window);
}

function onMainWindowLoad({ window }) {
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
  return Boolean(item && !item.deleted && item.isPDFAttachment() && !sourceKey(item));
}

function sourceKey(item) {
  return /^paper-zh-(?:layout-)?([A-Z0-9]{8})\.pdf$/i.exec(item?.attachmentFilename || "")?.[1];
}

function candidates(item) {
  if (!item || item.deleted) return [];
  if (isSource(item)) return [item];
  return item.isRegularItem() ? Zotero.Items.get(item.getAttachments()).filter(isSource) : [];
}

function attachName(source) {
  return `paper-zh-${source.key}.pdf`;
}

function titleFor(source) {
  const title = source.getField("title")?.trim();
  if (title && !/^(pdf|full text pdf|全文|全文 pdf)$/i.test(title)) return title;
  return source.attachmentFilename?.replace(/\.pdf$/i, "") || source.parentItem?.getField("title") || "PDF";
}

function findResult(source) {
  if (source.parentItem) {
    return Zotero.Items.get(source.parentItem.getAttachments())
      .find(item => !item.deleted && item.isPDFAttachment()
        && item.attachmentFilename === attachName(source) && item.getField("title").startsWith(qualityTitle));
  }
  const key = Zotero.Prefs.get(`extensions.${pluginID}.layoutResult.${source.libraryID}.${source.key}`, true);
  if (!key) return null;
  const item = Zotero.Items.getByLibraryAndKey(source.libraryID, key);
  return item && !item.deleted ? item : null;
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
  const destination = PathUtils.join(dir, "paper-zh-runtime", runtimeVersion);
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
      reader.extract(entry, Zotero.File.pathToFile(path));
      if (++index % 24 === 0) await Zotero.Promise.delay(1);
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
  if (job !== task) return;
  Object.assign(task, patch);
  view?.update();
}

function cancel() {
  if (!job?.running || job.saving) return;
  publish(job, { canceled: true, status: "正在取消…" });
  if (job.process) void job.process.kill(0).catch(Zotero.logError);
}

async function spawn(task, engine, args) {
  const { Subprocess } = ChromeUtils.importESModule("resource://gre/modules/Subprocess.sys.mjs");
  task.process = await Subprocess.call({
    command: PathUtils.join(engine, "pythonw.exe"),
    arguments: [PathUtils.join(engine, "academic.py"), ...args, engine],
    workdir: engine
  });
  if (task.canceled || stopped) await task.process.kill(0);
  return task.process.wait();
}

async function activate(source, initiatingWindow) {
  if (stopped || !source || job?.running) return;
  if (!isSource(source)) {
    const key = sourceKey(source);
    const original = key && Zotero.Items.getByLibraryAndKey(source.libraryID, key);
    if (isSource(original)) await Zotero.Reader.open(original.id);
    return;
  }
  const task = { source, running: true, status: "正在检查 PDF…", title: titleFor(source) };
  job = task;
  view?.update();
  let folder;
  let timer;
  try {
    const existing = findResult(source);
    if (existing && await existing.fileExists() && !task.canceled) {
      publish(task, { running: false, result: existing, status: "已找到原版式译文" });
      view?.closePanels();
      await Zotero.Reader.open(existing.id);
      return;
    }
    const library = Zotero.Libraries.get(source.libraryID);
    if (!library.editable || !library.filesEditable) {
      publish(task, { running: false, status: "当前文库没有保存 PDF 附件的权限。" });
      return;
    }
    const input = await source.getFilePathAsync();
    if (!input) {
      publish(task, { running: false, status: "原 PDF 尚未下载。请先打开原文，再点翻译。" });
      return;
    }

    publish(task, { status: "正在准备离线模型… 首次使用需要解包。" });
    const engine = await runtime();
    if (stopped || task.canceled) return;
    folder = await IOUtils.createUniqueDirectory(PathUtils.tempDir, "zotero-paper-zh");
    const output = PathUtils.join(folder, attachName(source));
    const status = PathUtils.join(folder, "progress.json");
    publish(task, { status: "正在读取原文…" });
    timer = setInterval(async () => {
      const { stage, percent } = await readState(status);
      if (!task.canceled && !task.saving && task.running && stage &&
          (stage !== task.status || percent !== task.percent)) {
        publish(task, { status: stage, percent });
      }
    }, 650);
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
        const history = PathUtils.join(PathUtils.parent(engine), "last-error-3.0.3.log");
        await IOUtils.writeUTF8(history, report, { tmpPath: history + ".tmp" }).catch(Zotero.logError);
      }
      const error = new Error(state.error || `本地翻译程序未能完成（退出代码 ${exitCode}）。`);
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
      title: qualityTitle + task.title,
      contentType: "application/pdf"
    });
    if (!source.parentItemID) {
      Zotero.Prefs.set(`extensions.${pluginID}.layoutResult.${source.libraryID}.${source.key}`, result.key, true);
    }
    const { retained } = await readState(status);
    const finished = retained > 0 ? `已保存原版式译文，${retained} 段保留原文。` : "原版式译文已保存";
    publish(task, { running: false, saving: false, result, status: finished });
    const main = Zotero.getMainWindow();
    if (main && view?.canOpenResult(initiatingWindow, source)) {
      view.closePanels();
      await Zotero.Reader.open(result.id);
    }
  } catch (error) {
    if (!stopped && !task.canceled) {
      if (!error.userMessage) Zotero.logError(error);
      publish(task, { running: false, retryable: error.retryable !== false, status: task.result
        ? "已保存，点击「打开译文」重试。"
        : error.userMessage ? error.message : "翻译未完成。请确认能打开原 PDF，然后重试。" });
    }
  } finally {
    if (timer) clearInterval(timer);
    if (task.canceled) publish(task, { running: false, status: "已取消。可重新翻译。" });
    if (folder) {
      await IOUtils.remove(folder, { recursive: true, ignoreAbsent: true }).catch(Zotero.logError);
    }
  }
}

