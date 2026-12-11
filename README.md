# 论文离线译 3.0.3

在 Zotero 中将带英文文字层的 PDF 翻译为中文。译文尽量沿用原版式，并保存为单独的 PDF 附件。3.0.3 按语义完整的文本块处理流程图文字和表格标签，保留数值和单位。

## 安装与使用

1. 下载发布页中的 `paper-zh-offline-3.0.3.xpi`。
2. 打开 Zotero 的「工具 → 插件」，从齿轮菜单选择「从文件安装插件」。
3. 选中一份英文 PDF，点击「精校翻译」。

插件面向 Windows，安装包声明兼容 Zotero 8–10，已在 Windows 上的 Zotero 10 验证。安装包约 469 MB。首次使用需要下载约 1.35 GB 的本地翻译模型。模型文件通过 SHA-256 校验后缓存。翻译请求由本机运行的 llama.cpp 处理，无需 API 密钥。

本版为试用版。适用于有文字层的英文 PDF，含行内公式的句子仍可能断开，嵌入图片中的文字可能保留原样。核对关键结论时可随时切回原文。

## 源码与依赖

`addon/` 是 Zotero 前端。仓库根目录的 Python 文件处理 PDF、版面和本地模型调用。原构建脚本 `build.py` 需要 Windows 嵌入式 Python、对应的 Python 依赖、llama.cpp Windows 运行时和版面资源，资源版本见 [发布准备记录](RELEASE-PREP.md)。`upstream-patches/` 收录已打包的 BabelDOC 缓存配置改动。

插件代码采用 [AGPL-3.0-or-later](LICENSE)。第三方组件采用各自的许可，见 [第三方组件说明](addon/THIRD-PARTY.md)。
