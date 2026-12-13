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

## 3.2.1 有哪些改进

- **按钮跟随选中文档。** 从中文译本切回其他原件，工具栏会重新显示「翻译文档」。

- **少等一会儿。** 同一篇文档里，编号不同、说明相同的图表可以复用译文。模型启动时并行加载版面组件，表格和文本框也可以并行翻译。
- **核对关键信息。** 检查部分否定表达、数值与单位的对应关系和不等号。遇到异常会尝试重译，无法可靠还原时保留原文。
- **知道从哪一页开始核对。** PDF 生成后扫描连续英文，面板列出可能需要核对的页码。参考文献和专名也可能触发提示，短语或图片中的文字可能无法发现。
- **翻译时可以继续阅读。** 面板显示处理阶段、耗时和进度。点击「收起并继续」，再点工具栏按钮即可查看当前进展。

## 安装与使用

适用于 **Windows x64 / ARM64**。安装包声明兼容 Zotero 8–10，主要在 Windows 上使用 Zotero 10 测试。

### 从插件市场安装

已安装「插件市场」的用户可直接搜索 **论文离线译**，点击 **安装** 或 **更新**。市场按自己的节奏同步版本。如需最新版本，也可从 GitHub 安装。

### 从 GitHub 安装

1. 在[最新发布页](https://github.com/When-zh/zotero-paper-offline-zh/releases/latest)的 Assets 中下载以 `.xpi` 结尾的文件。
2. 打开 Zotero，依次选择 **工具 → 插件 → 齿轮 → 从文件安装插件**，选中刚下载的文件。

### 开始翻译

展开文库条目，选中英文附件，点击 **翻译文档**。首次使用需要联网下载约 **1.35 GB** 的翻译模型。下载中断时可点击「重试」继续。处理时间取决于电脑性能、文档长度和排版复杂度。

从旧版升级后，想重译以前的 PDF，请选中**英文原附件**再次翻译。3.2.1 会保留旧版译本。若找到本版已生成的译本，插件会直接打开它。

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
