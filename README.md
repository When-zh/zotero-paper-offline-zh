# 论文离线译

**在 Zotero 里读中文译本，随时回到英文原文。**

选中论文附件，点击 **翻译文档**。论文离线译会在你的电脑上完成英译中，把简体中文译本另存为同格式附件。读到实验结果时，打开原文就能核对数字、公式和图注。

**[下载 Windows 安装包](https://github.com/When-zh/zotero-paper-offline-zh/releases/latest)**　·　[安装与使用](#安装与使用)　·　[版本记录](https://github.com/When-zh/zotero-paper-offline-zh/releases)　·　[联系作者](#反馈与建议)

## 为什么选择论文离线译

| 阅读场景 | 插件怎样帮你 |
| --- | --- |
| 精读双栏论文 | 尽量把中文放回原来的段落位置，保留图表、公式与分栏，方便对照上下文。 |
| 处理专业名词 | 结合标题、邻近文本和学科术语判断词义，检查专名拼写、数值和公式标记。 |
| 阅读补充材料 | Word 译本仍可编辑，Excel 表格和 PowerPoint 幻灯片按原格式另存。 |
| 在路上读文献 | 模型下载并校验后即可断网翻译。插件自动管理运行环境，无需手动安装 Python、启动服务或申请 API 密钥。 |

## 3.1.4 有哪些改进

- **减少整段漏译。** 单独处理列表圆点，遇到行内公式标记丢失时尝试重新翻译。对照 PDF 文字层，修复部分被挤在一起的英文单词。
- **结合语境保留专名。** 例如，比较语言模型的价格时保留 Haiku，谈日本诗歌时译为“俳句”。扩充统计学、海洋学、工程学等领域的术语。
- **更清楚地看到进度。** 根据处理器和可用内存并行翻译独立文本块，复用同一文档中的相同请求。面板显示当前阶段、已用时间及处理进度，可以收起后继续阅读。

## 安装与使用

适用于 **Windows x64 / ARM64**。安装包声明兼容 Zotero 8–10，主要在 Windows 上使用 Zotero 10 测试。

### 从插件市场安装

已安装「插件市场」的用户可直接搜索 **论文离线译**，点击 **安装** 或 **更新**。市场按自己的节奏同步版本。如需最新版本，也可从 GitHub 安装。

### 从 GitHub 安装

1. 在[最新发布页](https://github.com/When-zh/zotero-paper-offline-zh/releases/latest)的 Assets 中下载以 `.xpi` 结尾的文件。
2. 打开 Zotero，依次选择 **工具 → 插件 → 齿轮 → 从文件安装插件**，选中刚下载的文件。

### 开始翻译

展开文库条目，选中英文附件，点击 **翻译文档**。首次使用需要联网下载约 **1.35 GB** 的翻译模型。下载中断时可点击「重试」继续。处理时间取决于电脑性能、文档长度和排版复杂度。

从旧版升级后，想重译以前的 PDF，请选中**英文原附件**再次翻译。3.1.4 会保留旧版译本。若找到本版已生成的译本，插件会直接打开它。

## 支持的文件

| 类型 | 扩展名 |
| --- | --- |
| 论文 | PDF |
| Office | DOCX、XLSX、PPTX |
| OpenDocument | ODT、ODS、ODP |
| 电子书与网页 | EPUB、HTML、HTM、XHTML |
| 文本与表格 | TXT、MD、MARKDOWN、CSV、TSV |

PDF 需要可读取的文字层。扫描页和图片内的文字需要先做 OCR。复杂公式、特殊字体和密集图表可能出现漏译或错位，可编辑文档也可能重新换行或分页。引用论文时，请对照原文核实术语、数值和结论。

## 模型与数据处理

本版使用腾讯混元 **Hy-MT3-1.8B** 的 Q4_K_M 量化版，通过 llama.cpp 在本机运行。翻译时无需向云端翻译服务发送论文正文。译本作为 Zotero 附件保存，是否同步取决于你的 Zotero 设置。[官方模型说明](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF)

## 反馈与建议

哪一个术语译得不对？哪一页的公式挤到了正文里？欢迎通过 [GitHub Issues](https://github.com/When-zh/zotero-paper-offline-zh/issues) 反馈，或直接写信给作者 When-zh：[1121403317@qq.com](mailto:1121403317@qq.com)。

请附上 Zotero 版本、插件版本、文件格式及问题页码。遇到误译时，一小段可公开的原文、实际译文和建议译法就能帮助复现问题。截图请遮去私人信息。

## 源码与许可

插件源码采用 [AGPL-3.0-or-later](LICENSE)。第三方组件遵循各自许可，详见[第三方说明](THIRD-PARTY.md)。发布页提供安装包和 SHA-256 校验值。

Paper Offline Translate for Zotero on Windows translates English documents into Simplified Chinese locally and saves each translation as a separate attachment.
