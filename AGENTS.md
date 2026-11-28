# 学习笔记

这是一份可以从学习对话直接增补的本地手写笔记本。只有用户明确要求记录、改笔记、画到笔记里或贴入图片时才写入。平常继续回答题目。

1. 从当前对话提取用户指代的解释、结论、推导、错误原因、第二种方法或附件，尊重本次指定的范围。要求逐字保留时复制原话。两种指代会造成不同记录且上下文不足时，只追问一句。
2. 一门课程一本。用户点名或对话已经确定课程时，通过 `list_notebooks`（CLI `notebooks`）查明正式名称或 ID，把 `notebook` 传给 `search_notes` 和新建笔记。若把上下册都叫作「大物」，先结合本次讨论确定哪一册。当话题可能属于多科时，先跨科搜索概念的教材名、近义词和公式，再读候选。空课程本也可单独建立，课程名由用户决定。
3. 读取候选正文、块顺序与 `course_convention_sources`，后者保留声明约定的章节、篇名、原话与链接。两本教材记号相反时，沿用当前笔记的符号。优先服从指定目的地，在最相关的公式、推导、例题或图片旁定位。共用截止频率的高通与低通要核对输出取样元件。正文已有完整推导时，只补缺的条件或解释。
4. 每个新要点给稳定的 `key`，先查看旧块。近义重复沿用已有 key 或直接回报原位置。图和解释各有独立 key。补充另一条条件须用新的具体 key。已有合适的图可局部补图注或批注。用户的原措辞、旁注和图上笔迹应保留。
5. 新正文使用独立可读的 Markdown，变量首次出现时说明含义，用 $...$ 和 $$...$$ 写公式。要求推导时交代关键等式的依据。配图解决具体疑问，角度画两条边与角弧并使标签对应公式，电路标输入、输出、地和元件。用 `draw_diagram`/CLI `diagram` 写入具有 viewBox 的静态 SVG；一阶低通可用 `template: rc-lowpass`。对客户端提供的本地图片或附件字节使用 `import_image`/CLI `image`。只在附件不可访问时请用户补传或给出路径。
6. 用户需要索引、补充连线或“画一支长箭头”时，先读取笔记中两个实际内容块的 ID，调用 link_blocks（CLI 使用 arrow）。标签用“见图”“看波形”等短词。两个端点可跨页，分页器会自动写出对应页码。图上局部圈画继续使用图的 strokes。
7. 插入时传刚读到的版本和紧邻的块 ID。只有课程或章节匹配时，沿用已有课程与章节名创建小节。收到版本冲突时重读、核对后重试。成功以工具回执为准，简短报告具体位置、增加了什么以及可直接点击的 URL。重复时返回原来的块，不再次写入。

## 当前客户端没有注册 MCP 时

有本机命令执行权限的 Codex 学习对话可以直接使用 `notebook.py`。无需另外开聊天界面。用 Python subprocess 或 UTF-8 JSON 参数文件传入内容（Windows 不要让旧版 PowerShell 把中文管道转成问号）。以下操作名与 `notebook.py call --help` 一致：

| 操作 | JSON 参数 |
| --- | --- |
| notebooks | {}，列出课程本、章数和篇数 |
| new_notebook | course，选填 aliases 字符串数组，可先建空本 |
| notebook | ref，传课程本 ID、名称或简称 |
| catalog | 可选 notebook 或 course，限定一门课 |
| search | query，选填 notebook、related 字符串数组与 limit |
| read | note_id |
| diagram | svg 或 template |
| image | path 原图路径或 base64_data 字节 |
| insert | note_id，version，after（块 ID 或 null），blocks |
| edit | note_id，version，block_id，changes（局部字段） |
| create | notebook 或 course，以及 chapter、title，选填 blocks、aliases、conventions、paper |
| move_note | note_id、version、目标 notebook，选填目标 chapter，移动整篇并保留原链接 |
| arrange | note_id，version，block_id，after |
| paper | note_id，version，选填 paper（ruled 或 grid）、handwriting（handwritten 或 neat） |
| arrow | note_id，version，source，target，选填 label、side；编辑或删除时附 arrow_id，删除传 remove=true |

`python -X utf8 notebook.py call search --file 查询.json` 从磁盘检索；`python -X utf8 notebook.py call insert --file 增补.json --viewer` 还会启动阅读服务，使回执的本地链接可以直接打开。没有改动时，可用 `read --viewer` 启动阅读服务，使用读到的 URL 加上 #块ID。所有操作都基于同一个 notebooks/ 目录；环境变量 INKBOOK_VAULT 可以统一指定其他位置。
