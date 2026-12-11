# 论文离线译 3.0.3

在 Zotero 中离线翻译带英文文字层的 PDF，尽量保留原版式，并将译文另存为 PDF 附件。

## 安装与使用

1. 前往 [GitHub Release](https://github.com/When-zh/zotero-paper-offline-zh/releases/tag/v3.0.3) 下载 `paper-zh-offline-3.0.3.xpi`。
2. 在 Zotero 打开「工具 → 插件」，从齿轮菜单选择「从文件安装插件」。
3. 选中英文 PDF，点击「精校翻译」。

面向 Windows。安装包声明兼容 Zotero 8–10，已在 Windows 上的 Zotero 10 验证。安装包约 469 MB，首次使用下载约 1.35 GB 的模型。下载后在本机翻译，无需 API 密钥。

本版为试用版。含行内公式的句子可能断开，图片中的文字可能保留原样。

## 源码与许可证

发布页的 `paper-zh-offline-3.0.3-source.zip` 包含目录结构、构建脚本和 BabelDOC 缓存配置改动。插件代码采用 [AGPL-3.0-or-later](LICENSE)。第三方组件见 [声明](THIRD-PARTY.md)，运行时版本和版面资源校验值见 [清单](RUNTIME-INVENTORY.json)。
