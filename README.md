# 论文离线译 · Paper Offline Translate

在 Zotero 中把英文论文和文档翻译成简体中文。选中附件，点 **翻译文档**，译文会以同格式保存为新附件，方便随时对照原文。

**[下载 Windows 安装包](https://github.com/When-zh/zotero-paper-offline-zh/releases/download/v3.1.1/paper-zh-offline-3.1.1.xpi)** · [版本记录](https://github.com/When-zh/zotero-paper-offline-zh/releases) · [反馈问题](https://github.com/When-zh/zotero-paper-offline-zh/issues)

## 支持的文件

| 类型 | 格式 | 译文输出 |
| --- | --- | --- |
| PDF | `.pdf` | 尽量沿用原页结构，保留分栏、公式和图表 |
| Office | `.docx`、`.xlsx`、`.pptx` | 保留文档结构、图片、公式和数值，文字长度变化可能引起重新换行 |
| OpenDocument | `.odt`、`.ods`、`.odp` | 同格式保存文字、表格或演示文稿 |
| 电子书、网页和文本 | `.epub`、`.html`、`.htm`、`.xhtml`、`.txt`、`.md`、`.markdown`、`.csv`、`.tsv` | 同格式保存译文，保留可识别的文档结构 |

## 安装与使用

1. 下载发布页上的 `.xpi` 文件。
2. 在 Zotero 里打开 **工具 → 插件 → 齿轮 → 从文件安装插件**，选择这个文件。
3. 选中英文原附件，点击工具栏的 **翻译文档**。

适用于 Windows。安装包声明兼容 Zotero 8–10，已在 Windows 上的 Zotero 10 测试。首次翻译需要下载约 1.35 GB 的 Hy-MT3 学术翻译模型。模型下载并完成校验后，文档由本机处理，无需账号或 API 密钥。

## 阅读与排版

PDF 需要可读取的英文文字层。扫描件和图片内的文字须先做 OCR。复杂公式周围、艺术字体和紧凑图表的显示取决于原文的编码和留白。引用关键结论和术语时可用原附件逐段对照。

## 源码和许可

Zotero 界面由 JavaScript 实现，文档解析和翻译由内置 Python 运行时处理。插件源码采用 [AGPL-3.0-or-later](LICENSE)，第三方组件使用各自的许可，见 [第三方许可](THIRD-PARTY.md)。发布页提供源码归档和 SHA-256 校验文件。

English-to-Simplified-Chinese document translation for Zotero on Windows. It runs locally after the initial model download and saves translations as separate attachments.
