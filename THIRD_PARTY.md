# 来源、授予的许可及本次开发

项目采用 AGPL-3.0-only。完整许可证位于 LICENSE。项目源代码随发行包提供。

| 来源 | 在项目中的用途 |
| --- | --- |
| SXP-Simon/Panache，提交 eefc4d23aa50b52694ef0fbb8585f9938c5da2cf | 从 `app/test/support/circuit_examples.dart` 中保留 relative RC filter 的 Circuitikz 电路路径，存放在 `templates/rc-lowpass.circuitikz`。本项目的 Python 绘图函数读取该模板，绘制元件并增加输出端、极性和共地标注。感谢 Simon 及 Panache 贡献者。 |
| Panache 的设计参考 | 研读中英文 README、许可证、`crates/panache-mcp/src/drafts.rs`、MCP 说明、工作簿与电路生成示例。按节带版本写入、底纸与手写预览、按页 PNG 与整稿 PDF 提供了设计参考。 |
| KaTeX 0.16.9 | 离线排版数学符号、分式、矩阵与向量。JavaScript、CSS 和 WOFF2 数学字体随包提供。 |
| markdown-it 13.0.2 | 离线解析 Markdown，禁用原始 HTML。 |
| PyMuPDF / MuPDF，AGPL-3.0 | 通过 Python 依赖安装，用于在本机读取 PDF、EPUB、书签、页标签及扫描页面。Windows 扫描识别调用系统 Windows.Media.Ocr，其他平台可用 Tesseract 语言数据。 |
| LXGW WenKai GB Screen 1.530 | 霞鹜文楷中文手写字形。保留原发布的 48 个覆盖 GB2312 的 WOFF2 分片与版权声明，缺字由系统中文字体接续。 |
| Long Cang / 陈小敏，SIL OFL 1.1 | 正文手写字迹取自书法家手稿字形。随包保留 Fontsource 发布的 WOFF2 分片和原字体许可，见 licenses/LongCang-OFL.txt。 |
| Python MCP SDK、Playwright | 安装时由 pip 提供，分别用于标准 stdio 协议及浏览器导出。 |

本次编写了跨笔记检索、候选上下文与符号约定读取、块级落笔和去重、并发版本检查、原图和归一化笔迹保存、浏览器编辑、分页与导出。实际运行的排版后端是本项目的浏览器页面。分发内容中的上游代码和字体分别保留对应许可证。

- [Panache 固定版本](https://github.com/SXP-Simon/Panache/tree/eefc4d23aa50b52694ef0fbb8585f9938c5da2cf)
- [RC 示例原文](https://github.com/SXP-Simon/Panache/blob/eefc4d23aa50b52694ef0fbb8585f9938c5da2cf/app/test/support/circuit_examples.dart)
- [MCP 草稿版本实现](https://github.com/SXP-Simon/Panache/blob/eefc4d23aa50b52694ef0fbb8585f9938c5da2cf/crates/panache-mcp/src/drafts.rs)
- [手写样例](https://github.com/SXP-Simon/Panache/blob/eefc4d23aa50b52694ef0fbb8585f9938c5da2cf/crates/handwriting-core/examples/notebook_preview.rs)
- [KaTeX](https://github.com/KaTeX/KaTeX/tree/v0.16.9) 与 [KaTeX 数学字体](https://github.com/KaTeX/katex-fonts)
- [markdown-it](https://github.com/markdown-it/markdown-it/tree/13.0.2)
- [霞鹜文楷屏幕版](https://github.com/lxgw/LxgwWenKai-Screen) 与 [所用网页字体分片](https://github.com/Prism-Shadow/penguin-harness/tree/32b5ebb83404afe07b27bd60147f741988b95418/packages/ui/src/themes/doodle/fonts)

2026-11-28 新增了基于 Long Cang 的手写字迹、按块引用的长箭头与跨页索引、浏览器编辑及用户级 Codex 跨项目注册。项目由 Inkbook 独立维护。

- [字体元数据及原许可](https://github.com/google/fonts/tree/main/ofl/longcang) · [随包分片的固定版本](https://github.com/fontsource/font-files/tree/5a72889057f592bb0659629e38337359f94d53b2/fonts/google/long-cang)
