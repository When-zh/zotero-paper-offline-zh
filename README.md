## 论文离线译 · Paper Offline Translate

在 Zotero 中把英文论文和文档翻译为简体中文。选中附件，点击 **翻译文档** 即可另存同格式译文，方便随时对照原文。

**[下载 Windows 安装包](https://github.com/When-zh/zotero-paper-offline-zh/releases)** · [反馈问题](https://github.com/When-zh/zotero-paper-offline-zh/issues)

### 支持的文件

| 类型 | 格式 | 译文输出 |
| --- | --- | --- |
| PDF | `.pdf` | 尽量沿用原页结构，保留分栏、公式和图表 |
| Office | `.docx`、`.xlsx`、`.pptx` | 保留文档结构、图片、公式和数值，中文长度可能影响换行 |
| OpenDocument | `.odt`、`.ods`、`.odp` | 同格式保存译文 |
| 电子书、网页和文本 | `.epub`、`.html`、`.htm`、`.xhtml`、`.txt`、`.md`、`.markdown`、`.csv`、`.tsv` | 同格式保存译文和可识别的文档结构 |

### 安装与使用

1. 下载发布页的 `.xpi` 文件。
2. 在 Zotero 中打开「工具 → 插件」，从齿轮菜单选择「从文件安装插件」。
3. 选中英文原附件，点击工具栏的「翻译文档」。

适用于 Windows。安装包声明兼容 Zotero 8–10，已在 Windows 上的 Zotero 10 测试。首次使用下载约 1.35 GB 的 Hy-MT3 学术翻译模型。模型下载并校验后，文档由本机处理，无需账号或 API 密钥。

PDF 需要可读取的英文文字层。扫描件和图片内的文字须先做 OCR。复杂公式周围、艺术字体和紧凑图表的显示取决于原文的编码和留白。

### 源码与许可

插件源码采用 [AGPL-3.0-or-later](LICENSE)，第三方组件采用各自的许可证，见 [第三方许可](THIRD-PARTY.md)。发布页提供源码归档和 SHA-256 校验文件。

English-to-Simplified-Chinese document translation for Zotero on Windows. Translations run locally after the model download and are saved as separate attachments.
