# 论文离线译

在 Zotero 里把英文论文翻译成简体中文。选中附件，点击 **翻译文档**，译本会以原文件格式另存为新附件。读译文时，可以在同一文库里随时打开原文核对。

**[下载 Windows 安装包](https://github.com/When-zh/zotero-paper-offline-zh/releases/latest)** · [安装指南](#安装与使用) · [反馈与建议](#反馈与建议)

## 为什么选择论文离线译

- **从文库直接翻译。** 论文、课件和研究资料都可以从 Zotero 附件发起翻译，译文会自动加入文库。
- **保留阅读所需的结构。** PDF 尽量沿用原页的分栏、图表和公式位置。Word、Excel、PowerPoint 和 EPUB 等文件以同格式另存，便于继续编辑或阅读。
- **针对论文处理上下文。** 翻译前会尝试还原 PDF 被换行或字体拆开的句子，并在翻译时结合邻近文本和术语提示。3.1.1 改进了装饰字体、分散字母和摘要标题的识别。
- **在本机处理文档。** 首次下载模型后即可离线翻译，文档内容无需发送给云端翻译服务，也无需注册翻译服务或配置 API 密钥。

## 安装与使用

适用于 **Windows**。安装包声明兼容 Zotero 8–10，已在 Windows 的 Zotero 10 中测试。

### 从插件市场安装

如果 Zotero 中已安装「插件市场」，打开市场，搜索 **论文离线译**，点击 **安装** 即可。安装前可以查看市场显示的版本。若仍显示 **3.0.3 试用版**，可以按下面的方式安装 **3.1.1**。

### 从 GitHub 手动安装

1. 从发布页下载 Windows 的 .xpi 安装包。[前往发布页](https://github.com/When-zh/zotero-paper-offline-zh/releases/latest)
2. 在 Zotero 中打开 **工具 → 插件 → 齿轮 → 从文件安装插件**，选择下载的 .xpi 文件。

### 开始翻译

在文库里选中英文原附件，点击工具栏上的 **翻译文档**。第一次翻译会联网下载并校验约 1.35 GB 的模型，完成后即可离线使用。

## 支持的文件

| 类型 | 扩展名 | 译文输出 |
| --- | --- | --- |
| PDF | .pdf | 同格式另存，尽量保留分栏、公式和图表 |
| Office | .docx、.xlsx、.pptx | 同格式另存，保留文档结构、图片、公式与数值 |
| OpenDocument | .odt、.ods、.odp | 同格式另存文本、表格或演示文稿 |
| 电子书、网页和文本 | .epub、.html、.htm、.xhtml、.txt、.md、.markdown、.csv、.tsv | 同格式另存，保留可识别的文件结构 |

PDF 需要可选中的文字层。扫描件和图片里的文字需要先做 OCR。复杂排版的效果取决于原文编码和页面留白。可编辑文档中的中文长度变化可能引起重新换行或分页。

## 翻译模型

3.1.1 使用腾讯混元发布的 **Hy-MT3-1.8B（Q4_K_M 量化版）**，由 llama.cpp 在本机运行。Hy-MT3 是专门面向机器翻译的模型。整篇 PDF 的阅读效果也取决于文字提取、上下文和回排。引用关键结论、数字和术语时，可以直接对照原附件。[腾讯混元官方模型卡](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF)

## 反馈与建议

安装、翻译和排版问题，以及希望支持的新格式，都欢迎提交。公开问题可发到 [GitHub Issues](https://github.com/When-zh/zotero-paper-offline-zh/issues)。也可以直接联系作者 When-zh，[写邮件至 1121403317@qq.com](mailto:1121403317@qq.com)。

反馈时可以带上 Zotero 和插件版本、文件类型、报错文字或页码。如果是译文问题，一小段可公开的原文、现有译文和你认为更准确的译法就很有帮助。

## 源码与许可

插件源码采用 AGPL-3.0-or-later，第三方组件遵循各自许可。发布页提供源码归档与 SHA-256 校验文件。[源码许可](LICENSE) · [第三方许可](THIRD-PARTY.md) · [版本记录](https://github.com/When-zh/zotero-paper-offline-zh/releases)

English-to-Simplified-Chinese document translation for Zotero on Windows. After the initial model download, translation runs locally and saves a separate attachment in the original file format.
