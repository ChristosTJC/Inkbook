# 页间 Inkbook

一门大学课程，一本手写笔记。在学习对话里说「把刚才我卡住的地方记一下」，AI 会查找已有笔记，把解释补到对应的公式、例题或图旁边。可以直接用自己的 DeepSeek API Key，也可以接入 Codex 等支持本地 MCP 的客户端。浏览器可以按科翻页、改原文、粘贴截图、画批注，再把期末要复习的那门课导成 PDF。可编辑的笔记、原图和笔迹保存在自己的电脑上。

| 截止频率、容抗与波形 | 低通电路与实验记录 |
| --- | --- |
| <img src="examples/handwriting/RC-waveform.png" width="300" alt="手写笔记页，截止频率的页边箭头指向同页的波形"> | <img src="examples/handwriting/RC-circuit.png" width="300" alt="手写续页，带输入、输出、元件与参考地的电路图"> |

[打开两页 RC 笔记](examples/handwriting/RC-handwritten.pdf) · [打开模拟电路课程本 PDF](examples/handwriting/Analog-circuits.pdf) · [打开四篇笔记跨科合订本](examples/handwriting/Study-notebook.pdf)

## 开始使用

需要 Python 3.10 或更新版本。把仓库克隆或解压到长期保留的位置，在包含 `notebook.py` 的目录运行。macOS 和 Linux 上可用 `python3`。

~~~sh
python -m pip install -r requirements.txt
python -X utf8 notebook.py open
~~~

Windows 也可以双击 `Start.cmd`。默认阅读地址为 `http://127.0.0.1:8765/`。导出需要 Chromium，可使用已有的 Chrome、Edge 或 Chromium，也可以运行 `python -m playwright install chromium` 安装匹配的浏览器。导出时可用环境变量 `INKBOOK_BROWSER` 指定可执行文件。

想从示例开始，可以在**空笔记目录**运行下面的命令。书架会出现四本，模拟电路、概率论各有两篇可编辑笔记，大学物理、复变函数留给你写第一篇。已有笔记可直接在新版打开，旧文件按原有课程自动出现在书架上。

~~~sh
python -X utf8 examples/demo.py notebooks
~~~

## 只有 DeepSeek API Key

安装上面的 Python 依赖后，在项目目录打开终端运行下面的命令。按提示输入自己的 DeepSeek API Key，输入时隐藏。已经设置 `DEEPSEEK_API_KEY` 的用户可以直接开始。默认模型为 `deepseek-flash`，可用 `chat --model 模型名` 更换。

~~~sh
python -X utf8 notebook.py chat
~~~

1. 在这个终端对话里问「为什么一阶 RC 低通的输出取在电容两端时，高频会衰减？」。听懂后说「把刚才的原因记一下，顺手画个图」。DeepSeek 理解讨论内容，本地笔记工具查找落笔位置、画图并保存。终端会显示真实笔记位置和阅读链接。
2. 要贴实验截图，输入 `/attach "图片的完整路径"`，接着说「把这张示波器截图贴到刚才的解释下面」。原图在本地导入，模型收到附件名和编号。这个入口可以贴原图，讲解图中细节时可补一句你看到的现象。
3. 输入 `/new` 可以换一个学习对话，原有笔记仍可检索。`/quit` 退出。打开 `Start.cmd` 或运行 `python -X utf8 notebook.py open`，即可在书架上阅读、修改或导出。

学习对话、检索到的笔记和选中的教材摘录会发送给 DeepSeek。为新课找书时，客户端也可用同一把 Key 调用 DeepSeek 网页搜索，查询包含课程和已知书目信息。原书和截图保存在本机。API 按账户计费。电路、带角弧的几何图、函数曲线、手写字体与 PDF 都在本地绘制。可用 `python -X utf8 notebook.py --vault "E:\GPT\学习笔记" chat` 更换存放目录，打开书架时使用同一目录。[DeepSeek 官方 API](https://api-docs.deepseek.com/) · [工具调用说明](https://api-docs.deepseek.com/guides/tool_calls/)

如果已经在支持本地 MCP 的客户端里使用 DeepSeek，可以继续在那个客户端学习。在其 MCP 设置中添加 stdio 服务，命令使用本机 Python，参数依次填写 `-X`、`utf8`、`notebook.py 的绝对路径`、`mcp`。API Key 填在那个客户端的 DeepSeek 模型设置里。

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

1. AI 先找该课程和年级已选的原书，再检查科目文件夹里的 PDF 或 EPUB。把环境变量 `INKBOOK_COURSE_DIR` 设为已有课程的上级目录，例如 `E:\期末复习`，即可匹配「模拟电路」和「模电」这类已登记别名。也可在 DeepSeek 对话里输入 `/attach "教材完整路径.pdf"` 并说「这本用作本学期教材」。
2. 本地没有合适的书时，会查在线书目，并由当前 AI 核对出版社、作者或开放馆藏提供的完整下载入口。书名和版次能确认时，下载到本科目的教材目录。同名教材有多个可行版本时，AI 会问书名、作者、版次或 ISBN。只有目录、试读或在线阅读时，保留线索，本次讨论仍可记为「教材待核」。恢复网络或新增线索后可要求「重新找教材」。
3. 导入时生成可点页码的 Markdown 目录和 SQLite 全文索引。正文检索会返回章节、摘录、书上印刷页与 PDF 实际页。EPUB 使用固定排版位置。扫描教材先识别目录和抽样页，读取某页时补识别；调用导入时指定 `full_ocr: true` 可建立全书 OCR。Windows 使用已安装的系统 OCR 语言包，其他系统可安装 Tesseract 简体中文和英语语言数据。无法辨认的页保留原图供核对。
4. AI 为当前知识点查索引、读对应页，在原笔记附近增补。教材依据附原书页链接，直观解释和自拟例题标为「补充理解」。原书、书目信息、`教材索引.md` 与全文索引存于 `笔记目录/课程/科目/教材/年级或通用/书名-摘要/`。换对话或重启后继续使用。

不用对话也可导入。创建 UTF-8 文件 `教材.json`，然后运行 `python -X utf8 notebook.py call import_textbook --file 教材.json`。

~~~json
{"course":"模拟电路","grade":"大二","title":"电子技术基础 模拟部分","edition":"第7版","path":"E:/期末复习/模电/电子技术基础-模拟部分-第7版.pdf","full_ocr":true}
~~~

## 在其他项目里直接说「记一下」

如果平时在单独的课程文件夹和 AI 学习，在 Inkbook 目录运行一次下面的命令，将那个项目连到同一个笔记库。例如这条命令会保留原有项目说明，并把「这道题做个笔记，记下，帮助以后复习」接入 Inkbook。新的项目对话读取项目指令后，就能根据讨论检索、增补、回读，并返回具体段落。已有对话可明确要求重新读取项目指令。

~~~powershell
python -X utf8 notebook.py connect --project "E:\期末复习\模拟电路" --course "模拟电路"
~~~

在同一条命令末尾加 `--with-mcp`，可以同时为本机 Codex 注册笔记工具。项目绑定和注册结果会分别显示；加 `--show` 可先预览设置。

项目指令引用当前安装和笔记库的绝对路径。学习客户端需要能调用已注册的 Inkbook 工具，或有权限在本机运行 Python 并写入这个笔记库。普通网页 ChatGPT 里的本地文件链接本身不会注册工具。若回执只有一份独立 Markdown 而没有 Inkbook 笔记编号，可先在书架或 `notebook.py call search` 搜题名确认。[Codex 项目指令](https://developers.openai.com/codex/guides/agents-md/) · [ChatGPT 的 MCP 接入方式](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

本机 Codex 的各项目可以共用一套笔记。在上述目录一次性运行：

~~~sh
python -X utf8 notebook.py connect
~~~

这条命令用当前 Python、项目入口和笔记目录的**绝对路径**注册名为 `inkbook` 的用户级 stdio MCP。它会寻找 PATH 上的 Codex，也支持在 VS Code 的 Codex 扩展中寻找命令。重开另一个项目的 Codex 对话，用 `/mcp` 查看，再说「列出我的学习笔记」。读到自己的课程后，可以直接说「这个公式只记适用条件」或「从这个公式画一支长箭头指向波形，标上‘看波形’」。笔记工具本身无需模型 API Key。

项目移动后应更新注册路径。使用手工配置或无命令行的客户端时，`python -X utf8 notebook.py connect --show` 会输出本机的配置。也可把其中的 command 和 args 填入支持本地 stdio 的其他 MCP 客户端。普通网页聊天要具备访问本机工具的能力，才能连接这份笔记。[Codex 的 MCP 配置](https://developers.openai.com/codex/mcp/)

在直接打开本仓库的 Codex 项目中，`AGENTS.md` 还提供命令行调用方式。有本地工具权限的 AI 可以用 `notebook.py call` 完成同样的记录。客户端限制本机端口时，可以从对话打开课程目录或带锚点的阅读快照。今后增补或移动笔记，原文件链接仍可使用。

## 一次记录怎样落到原文

1. 当前对话中的 AI 解析「这段」「第二种方法」及本次指定的范围，平常讨论期间不会写入。
2. 工具从磁盘检索课程、章节、标题、别名与正文。点名某门课时可限定书本，跨科讨论则保留各科相关候选。比如「粒子位置的概率密度」也能找到物理课的波函数。AI 可以补充近义词，再阅读候选原文和配图。
3. 优先服从点名的位置，在同一知识点的公式、例题或图旁补缺。只有课程或章节匹配时，在已有归属下创建小节。
4. 块编号指定插入位置，版本检查保护并发编辑。AI 对照语义，工具再以稳定键、归一化正文和图片散列检查重复。回执给出具体位置和打开链接。

## 手写、长箭头和原图批注

- **自己的字迹。** 在书架点「字迹与字号」，选「从笔记照片采字」。框住一个写清楚的字，输入对应文字，点「添加这个字」，同一张照片上的字可以一起保存。以后继续加照片即可扩充，也可导入已有 TTF 或 OTF。手写模式按已采字形、已导入字体、Long Cang 的顺序选字，工整楷体使用霞鹜文楷。照片中的数字和拉丁字母也可用于普通数学变量，分式、根号和上下标仍由 KaTeX 排版。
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

`tests/test_deepseek.py` 以模拟的 API 回包驱动真实终端入口和笔记工具，验证查找低通、插入电路图、近义重记及换对话贴原图。在线模型对一句话的实际理解，可用自己的 Key 在 `notebook.py chat` 中重试同一组问题。

测试使用项目依赖中的 PyMuPDF 检查教材索引、PDF 书签和页面文字。用例覆盖不同大学课程里同名知识点的归档和移动、手机阅读和课程导出，也覆盖高通干扰项、截止频率旁的局部补写、重复配图、独立 MCP 进程的二次检索和图上批注。长箭头用例在源段与目标之间插入长文，检查跨页后的两端页码和点击往返。波形示例为正弦稳态仿真，幅值比与相位来自一阶 RC 频率响应。[大学生使用场景测试记录](docs/student-testing.md)

## 与 Panache 的关系

本项目参考了 Panache 的手写排版和本地 MCP 设计，直接复用其一阶 RC 的 Circuitikz 示例路径。Inkbook 独立实现了课程笔记库、候选检索、局部增补、去重、跨对话保存、图片批注与页边长箭头。仓库包含对应源码、AGPL-3.0 许可证以及字体和依赖的版权声明。[Panache](https://github.com/SXP-Simon/Panache) · [复用明细](THIRD_PARTY.md) · [项目许可证](LICENSE)
