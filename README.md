# 页间 Inkbook

在你平时用的 AI 对话里说「把刚才我卡住的那一步记到公式旁边」。当前智能体理解你指的是哪一步，Inkbook 帮它找到课程和原段，把解释、公式或图补进去。笔记在你选的目录里，一门课一本，可以导出成手写 PDF。模型和登录沿用当前智能体，Inkbook 这一侧无需填写模型 API Key。

| 截止频率、容抗与波形 | 低通电路与实验记录 |
| --- | --- |
| <img src="examples/handwriting/RC-waveform.png" width="300" alt="手写笔记页，截止频率的页边箭头指向同页的波形"> | <img src="examples/handwriting/RC-circuit.png" width="300" alt="手写续页，带输入、输出、元件与参考地的电路图"> |

[打开两页 RC 笔记](examples/handwriting/RC-handwritten.pdf) · [打开模拟电路课程本 PDF](examples/handwriting/Analog-circuits.pdf) · [打开四篇笔记跨科合订本](examples/handwriting/Study-notebook.pdf)

## 在常用的 AI 里开始

如果你的智能体可以运行本机命令，可以直接把这句话发给它。

> 帮我把 https://github.com/ChristosTJC/Inkbook 接进我现在用的这个智能体。用现有的笔记库，没有就新建一个。接好后用 Inkbook 列出我的课程。

手动接入时，把仓库克隆或解压到一个长期保留的位置。用 Python 3.10 或更新版本在包含 `notebook.py` 的目录运行 `python -m pip install -r requirements.txt`，再选自己正在用的客户端。macOS 和 Linux 可用 `python3`，虚拟环境请使用装依赖的那个 Python。

| 你平时用哪个智能体 | 在 Inkbook 目录运行一次 | 会得到什么 |
| --- | --- | --- |
| DeepSeek Harness（本机 DSH） | `python notebook.py connect --client deepseek-harness` | 将 Inkbook 添加到 DSH 的用户配置。重新加载或重启原来的 Harness 即可继续用当前模型。 |
| ChatGPT Work 桌面端（本机执行） | `python notebook.py connect --client chatgpt-work` | 在本机 Codex 主机注册，重开会话，用 `/mcp` 可查看。 |
| Codex CLI / IDE | `python notebook.py connect --client codex` | 与同一主机的 Work 桌面端共用注册，两个入口任选一个执行。 |
| OpenCode | `python notebook.py connect --client opencode` | v2 将输出的 `mcp.servers.inkbook` 合入已有设置。v1 请改用 `--client opencode-v1`，合入 `mcp.inkbook`。 |
| Claude Code、Cursor 等支持本地 stdio 的客户端 | `python notebook.py connect --client generic` | 输出 `mcpServers.inkbook` 的 JSON。支持这个格式的客户端可合入该条目。使用表单的客户端填服务名 `inkbook`、命令和分项参数。 |

接完先在原客户端的新会话里说 **「列出我的 Inkbook 课程」**。第一次看到空书架也算连通。之后照常问问题，听懂时说「把刚才那一步记一下」。换客户端时使用同一个笔记目录，就能读回前一个客户端写下的那一段。

默认笔记在安装目录的 `notebooks/`。已有自己的笔记时，在上表命令的 `connect` 前加 `--vault "E:\GPT\学习笔记"`，每个客户端和书架都指向同一目录。接入命令使用当前 Python、程序和笔记库的绝对路径。DeepSeek Harness 的用户层为 `$DSH_HOME/cordis.patch.yml`（通常是 `~/.dsh/cordis.patch.yml`），Codex 本机用户层通常是 `~/.codex/config.toml`。`--show` 可以预览要添加的设置。[DeepSeek Harness 的 MCP 接法](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/mcp-memory.md) · [Work 和 Codex 的 MCP 配置](https://learn.chatgpt.com/docs/extend/mcp) · [OpenCode 的 MCP 配置](https://opencode.ai/docs/mcp-servers/)

**使用云端 ChatGPT Work 时**，先看该会话能访问哪份笔记。如果执行环境能运行 Python、读取 Inkbook 并写入持久化的笔记目录，可按下方「在课程项目中记笔记」绑定，通过命令工具直接读写。只提供远程插件的网页会话需要可访问的远程 MCP 插件。本仓库随附的是本地 stdio 服务，书架地址 `127.0.0.1:8765` 只供本机阅读。[ChatGPT 各端的连接方式](https://learn.chatgpt.com/docs/extend/mcp)

## 打开书架

运行 `python -X utf8 notebook.py open`，Windows 也可以双击 `Start.cmd`。默认阅读地址为 `http://127.0.0.1:8765/`。更新后若「自测」或「字迹与字号」显示「未知操作」，请重新运行新版启动器，在新打开的页面继续。启动器会识别旧服务，必要时换一个本机端口打开原笔记库。导出需要 Chromium，可使用已有的 Chrome、Edge 或 Chromium，也可以运行 `python -m playwright install chromium` 安装匹配的浏览器。导出时可用环境变量 `INKBOOK_BROWSER` 指定可执行文件。

想从示例开始，可以在**空笔记目录**运行 `python -X utf8 examples/demo.py notebooks`。模拟电路、概率论各有两篇可编辑笔记，大学物理、复变函数留给你写第一篇。

## 按科目用一学期

![桌面版按科书架](examples/handwriting/Course-shelf.png)

- **开学建本。** 在「我的书架」点「新建笔记本」，只填科目名就能先建空本。课程名称由你输入，大学英语、艺术史或专业课都可以，课程别名可选。
- **上课补记。** 在模电对话里说「把刚才高频衰减的原因记在截止频率下面，配个图」。当前 AI 先在《模拟电路》里核对原文，再补解释和接线图。若两学期都有大物，说「大物下册」可以指到对应的一本。
- **课后回看。** 打开封面即可看本科章节、检索标题和正文。每本单独记住阅读位置。同科临时翻阅另一篇，再按「后退」会回到原页。从对话点进指定段落时，优先跳到那个段落。
- **归错科目。** 在章节目录下选「移动当前笔记」，选择目标课程与章节。原段落链接、图片、手绘和页边箭头会随原稿一起移动。

### 考前用自己的疑问自测

在书架上直接点科目的「自测」，先想答案，想好再点「查看解释」。题目取自你记过的疑问，解释使用当前笔记的原文、公式或配图。可以标为「还要再练」或「已掌握」，也可以跳回当时的那一段。不同科目的进度独立保存。后来修正原解释，相应题目会回到待复习。

在学习对话里说「把我弄混的地方记一下，下次用这个考我」。AI 可以把问题和解释一起存进同一个内容块。已有的疑问小标题和明确的问答段落也能直接自测。想把普通段落加入时，打开「编辑原文」，给这一块填一个「自测问题」即可。

## 第一次按教材记笔记

开课时可以说「大二模电用康华光、张林《电子技术基础 模拟部分》第 7 版，把刚才共射放大电路的低频响应记一下」。以后在这门课只说「记一下」即可。换年级时说出年级，换教材时说出新书或版次。课程本侧栏的「本课教材」可打开各年级的原书和章节索引。

1. AI 先找该课程和年级已选的原书，再检查科目文件夹里的 PDF 或 EPUB。把环境变量 `INKBOOK_COURSE_DIR` 设为已有课程的上级目录，例如 `E:\期末复习`，即可匹配「模拟电路」和「模电」这类已登记别名。也可把自己的教材交给能读取该附件的智能体，说「这本用作本学期教材」，让它用 `import_textbook` 导入本机可读的文件。
2. 本地没有合适的书时，会查在线书目，并由当前 AI 核对出版社、作者或开放馆藏提供的完整下载入口。书名和版次能确认时，下载到本科目的教材目录。同名教材有多个可行版本时，AI 会问书名、作者、版次或 ISBN。只有目录、试读或在线阅读时，保留线索，本次讨论仍可记为「教材待核」。恢复网络或新增线索后可要求「重新找教材」。
3. 导入时生成可点页码的 Markdown 目录和 SQLite 全文索引。正文检索会返回章节、摘录、书上印刷页与 PDF 实际页。EPUB 使用固定排版位置。扫描教材先识别目录和抽样页，读取某页时补识别；调用导入时指定 `full_ocr: true` 可建立全书 OCR。Windows 使用已安装的系统 OCR 语言包，其他系统可安装 Tesseract 简体中文和英语语言数据。无法辨认的页保留原图供核对。
4. AI 为当前知识点查索引、读对应页，在原笔记附近增补。教材依据附原书页链接，直观解释和自拟例题标为「补充理解」。原书、书目信息、`教材索引.md` 与全文索引存于 `笔记目录/课程/科目/教材/年级或通用/书名-摘要/`。换对话或重启后继续使用。

不用对话也可导入。创建 UTF-8 文件 `教材.json`，然后运行 `python -X utf8 notebook.py call import_textbook --file 教材.json`。

~~~json
{"course":"模拟电路","grade":"大二","title":"电子技术基础 模拟部分","edition":"第7版","path":"E:/期末复习/模电/电子技术基础-模拟部分-第7版.pdf","full_ocr":true}
~~~

## 在课程项目中记笔记

平时从单独的课程文件夹向 AI 提问时，在 Inkbook 目录执行下面的命令。它将课程、笔记库和调用方法写进那门课的项目指令，保留原有内容。提供命令工具、可读到项目指令的智能体能直接用 Python 接入。

~~~powershell
python -X utf8 notebook.py --vault "E:\GPT\学习笔记" connect --project "E:\期末复习\模拟电路" --course "模拟电路"
~~~

重开课程会话，说「这道题做个笔记，记下，帮助以后复习」。智能体先查原稿，增补后再回读，给出笔记位置和段落链接。客户端若无法读取本机路径，可把程序和笔记目录放在执行环境能访问的持久位置。不同设备要读写同一本笔记，需要能访问同一份数据。

如需一次完成项目绑定和客户端注册，在命令末尾加 `--client deepseek-harness`、`--client chatgpt-work` 或 `--client codex`。原有的 `connect` 和 `connect --project … --with-mcp` 仍可用于本机 Codex。[Codex 项目指令](https://developers.openai.com/codex/guides/agents-md/)

## 一次记录怎样落到原文

1. 当前对话中的 AI 解析「这段」「第二种方法」及本次指定的范围，平常讨论期间不会写入。
2. 工具从磁盘检索课程、章节、标题、别名与正文。点名某门课时可限定书本，跨科讨论则保留各科相关候选。比如「粒子位置的概率密度」也能找到物理课的波函数。AI 可以补充近义词，再阅读候选原文和配图。
3. 优先服从点名的位置，在同一知识点的公式、例题或图旁补缺。只有课程或章节匹配时，在已有归属下创建小节。
4. 块编号指定插入位置，版本检查保护并发编辑。AI 对照语义，工具再以稳定键、归一化正文和图片散列检查重复。回执给出具体位置和打开链接。

## 手写、长箭头和原图批注

- **自己的字迹。** 在书架点「字迹与字号」，在「已保存的字迹」中选「新建字迹」，可以给它取名。从照片里框住一个字，输入对应文字，点「添加这个字」。一张图可以取多个字，点「保存并应用」后重新打开就能看到字迹名称和已采的字。采一个「电」只覆盖「电」。想直接使用已有的整套字体，可以导入 TTF 或 OTF。选中已有字迹可以补字、改名或切换，同一个笔记库共用当前选择。采字和导入字体可分别移除，点「保存并应用」生效。重新打开同一套字迹，可以恢复刚移除的采字或字体。手写模式按已采字形、已导入字体、Long Cang 的顺序选字，工整楷体使用霞鹜文楷。照片中的数字和拉丁字母也可用于普通数学变量，分式、根号和上下标仍由 KaTeX 排版。
- **字号。** 这个面板对整套笔记生效。选 88% 就比原字号小 12%，可以随时调回 100%。单篇与合订本 PDF、PNG 和离线阅读使用相同设置。个人字体放在自己的笔记目录内，备份时一起保留。学习对话也可以说「把笔记字号调到 88%」。
- **长箭头**连接同篇笔记中两个实际内容块。点原文选起点，再点「长箭头」，选终点、左右页边及短标签。在公式块中优先贴近公式，在图片块中对齐图片。同页用连贯的弯箭头，跨页在两端写「至 P2」「自 P1」等本篇页码。点击标记可往返。插入新段、移动内容或切换字迹后重新计算箭头。纸面页码也保留在导出中。
- **截图与画笔**支持 Ctrl+V 和选择本地图片。可调整宽度、对齐和前后位置，在原图上圈画或画箭头。批注使用原图归一化坐标，换纸、缩放或导出后仍与图对齐。
- **手动写笔记**可在「新建笔记」粘贴 Markdown，双击内容或用「编辑原文」修改。数学可用 `$…$`、`$$…$$`、`\(…\)`、`\[…\]`。横线纸适合连续书写，方格纸适合推导和画图。

## 导出与备份

浏览器右上角可以选本篇 PDF、当前科目 PDF、全部科目 PDF 或当前页 PNG。菜单显示课程名和篇数。在导出的课程 PDF 中，打开阅读器的「书签」或「大纲」即可跳到某一章或某一篇。预览与导出使用同一套手写排版。

~~~sh
python -X utf8 notebook.py call notebooks
python -X utf8 notebook.py export 模拟电路.pdf --course 模电
python -X utf8 notebook.py export 全部课程.pdf
python -X utf8 notebook.py export topic.pdf --note 笔记编号
python -X utf8 notebook.py export page.png --note 笔记编号 --page 1
~~~

`notebooks/subjects.json` 保存已登记的课程本和别名。`notebooks/notes/*.json` 是可编辑源文件，含 Markdown、LaTeX、块编号、原图批注和页边引用。`notebooks/assets/` 保存原图和矢量图。备份时复制整个 `notebooks/`。日常笔记目录已加入 Git 忽略规则，仓库内的图片与 PDF 来自教学示例。自定义数据位置可用 `--vault` 或环境变量 `INKBOOK_VAULT`。`--vault`、`--port` 放在子命令前。注册 MCP 和启动网页时使用同一目录。

## 复现验收

~~~sh
python -m unittest discover -s tests
python -X utf8 tests/check_arrows.py
python -X utf8 tests/check_pagination.py
python -X utf8 tests/check_bookshelf.py
python -X utf8 tests/check_subject_pdf.py
python -X utf8 examples/acceptance.py --vault replay-notes --out replay-output
~~~

测试使用项目依赖中的 PyMuPDF 检查教材索引、PDF 书签和页面文字。用例覆盖不同大学课程里同名知识点的归档和移动、手机阅读和课程导出，也覆盖高通干扰项、截止频率旁的局部补写、重复配图、独立 MCP 进程的二次检索和图上批注。长箭头用例在源段与目标之间插入长文，检查跨页后的两端页码和点击往返。波形示例为正弦稳态仿真，幅值比与相位来自一阶 RC 频率响应。[大学生使用场景测试记录](docs/student-testing.md)

## 只有 API Key 时

只持有 DeepSeek API Key 的用户也可以在独立终端中聊天和记笔记，沿用同一笔记库。[独立终端用法](docs/standalone-chat.md)

## 与 Panache 的关系

本项目参考了 Panache 的手写排版和本地 MCP 设计，直接复用其一阶 RC 的 Circuitikz 示例路径。Inkbook 独立实现了课程笔记库、候选检索、局部增补、去重、跨对话保存、图片批注与页边长箭头。仓库包含对应源码、AGPL-3.0 许可证以及字体和依赖的版权声明。[Panache](https://github.com/SXP-Simon/Panache) · [复用明细](THIRD_PARTY.md) · [项目许可证](LICENSE)
