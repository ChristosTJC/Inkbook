# 学习笔记

这是一份可以从学习对话直接增补的本地手写笔记本。只有用户明确要求记录、改笔记、画到笔记里或贴入图片时才写入。平常继续回答题目。

“这道题做个笔记”“记下，帮助以后复习”与“记一下”触发同一流程。科目文件夹里单独生成的 Markdown 可以作为导入来源。报告已记入 Inkbook 前，用写入回执里的 `note_id` 重读原稿，核对块 ID 与真实配图，再返回课程、章节、小节和链接。遇到写入权限或连接故障时说清保存到了哪一步。学生明确只需要一个独立文件时照办。

1. 从当前对话提取用户指代的解释、结论、推导、错误原因、第二种方法或附件，尊重本次指定的范围。要求逐字保留时复制原话。两种指代会造成不同记录且上下文不足时，只追问一句。
2. 一门课程一本。用户点名或对话已经确定课程时，通过 `list_notebooks`（CLI `notebooks`）查明正式名称或 ID，把 `notebook` 传给 `search_notes` 和新建笔记。若把上下册都叫作「大物」，先结合本次讨论确定哪一册。当话题可能属于多科时，先跨科搜索概念的教材名、近义词和公式，再读候选。空课程本也可单独建立，课程名由用户决定。
3. 读取候选正文、块顺序与 `course_convention_sources`，后者保留声明约定的章节、篇名、原话与链接。两本教材记号相反时，沿用当前笔记的符号。优先服从指定目的地，在最相关的公式、推导、例题或图片旁定位。共用截止频率的高通与低通要核对输出取样元件。正文已有完整推导时，只补缺的条件或解释。
4. 每个新要点给稳定的 `key`，先查看旧块。近义重复沿用已有 key 或直接回报原位置。图和解释各有独立 key。补充另一条条件须用新的具体 key。已有合适的图可局部补图注或批注。用户的原措辞、旁注和图上笔迹应保留。
5. 新正文使用独立可读的 Markdown，变量首次出现时说明含义，用 $...$ 和 $$...$$ 写公式。要求推导时交代关键等式的依据。配图解决具体疑问，角度画两条边与角弧并使标签对应公式，电路标输入、输出、地和元件。用 `draw_diagram`/CLI `diagram` 写入具有 viewBox 的静态 SVG；一阶低通可用 `template: rc-lowpass`。对客户端提供的本地图片或附件字节使用 `import_image`/CLI `image`。只在附件不可访问时请用户补传或给出路径。
6. 用户需要索引、补充连线或“画一支长箭头”时，先读取笔记中两个实际内容块的 ID，调用 link_blocks（CLI 使用 arrow）。标签用“见图”“看波形”等短词。两个端点可跨页，分页器会自动写出对应页码。图上局部圈画继续使用图的 strokes。
7. 插入时传刚读到的版本和紧邻的块 ID。只有课程或章节匹配时，沿用已有课程与章节名创建小节。收到版本冲突时重读、核对后重试。成功以工具回执为准，简短报告具体位置、增加了什么以及可直接点击的 URL。重复时返回原来的块，不再次写入。

## 新学期与教材

记录学生卡住的原因、公式的适用条件或一次有价值的纠错时，可给相应块加 `review_question`。用学生以后能自己回答的问题作题干，把解释留在原文。保留逐字引语；自测问题是单独字段。学生说“考我一下”或“再练上次没会的”，先用 `review_deck` 限定本科，仅展示题干，等学生作答或者要求揭晓时再用 `review_answer`。学生自行判断后可用 `review_mark` 记为再练或者已掌握。

第一次给新科目或新年级记录时，先调用 `prepare_textbook`，带上学生已透露的科目、年级、书名、版次、作者或 ISBN。也可在已确定课程的 `search_notes` 传 `for_recording=true` 和 `grade`。查现存课本、科目目录，再找线上全文。看到书目候选后用当前客户端的网页检索核对出版社、作者或开放馆藏的真实下载页，调用 `download_textbook` 保存原书。不同版本无法区分时简短问一句。只有试读或找不到书时继续完成本次记录，注明教材待核。重新寻找时给 `prepare_textbook` 传 `refresh=true`。

教材就绪后用 `lookup_textbook` 搜关键术语，再传返回的 `book_id`、实际 `page` 和同一年级读取原页。把核对过的原书用 `textbook_ref: {book_id, page}` 附在对应内容块；自拟例子、助记和推论单列「补充理解」。OCR 可能弄错符号，复杂公式要核对原页。逐字记原话的要求优先，只在独立旁注中标来源。校内平台只有在线阅读时可接收学生自有的 PDF/EPUB。

## 用户请求把 Inkbook 接入当前智能体时

安装与记笔记是两种操作。将程序和 Python 依赖放在执行主机的长期目录，沿用学生已经使用的笔记目录。根据当前宿主运行 `notebook.py connect --client 客户端名`，客户端名可选 `deepseek-harness`、`chatgpt-work` 或 `codex`，自定义笔记目录时把 `--vault 路径` 放在 `connect` 前。OpenCode v2 用 `--client opencode`，v1 用 `--client opencode-v1`，接受 `mcpServers` 的客户端用 `--client generic` 生成本机参数并合入该客户端的 MCP 设置。宿主继续负责模型、登录和对话。接入时无需向用户索取模型 Key。主机仅提供命令工具时，使用下一节的 CLI，绑定课程可用 `connect --project`。仅能配置远程插件的客户端需要可达的远程 MCP 服务。

核对接入时用当前宿主发现工具、调用 `list_notebooks`（CLI 为 `notebooks`）。空书架也是有效结果。若配置需要重开会话才加载，应区分「已写入配置」与「工具已实际调用」。已有课程与笔记由学生选择的笔记目录决定。

## 当前客户端没有注册 MCP 时

能在笔记所在主机执行命令的学习智能体可以直接使用 `notebook.py`。无需另外开聊天界面。用 Python subprocess 或 UTF-8 JSON 参数文件传入内容（Windows 不要让旧版 PowerShell 把中文管道转成问号）。以下操作名与 `notebook.py call --help` 一致：

| 操作 | JSON 参数 |
| --- | --- |
| review_deck | notebook，先看本科题目和掌握情况 |
| review_answer | notebook、note_id、block_id，读取当前原解、revision 及原段位置 |
| review_mark | notebook、note_id、block_id、刚揭晓的 revision、state（again 或 known） |
| prepare_textbook | course，选填 grade、title、edition、author、isbn、refresh |
| textbooks | course，列出本科所有年级的书和索引路径 |
| import_textbook | course、path，选填 grade、title、edition、author、isbn、full_ocr |
| download_textbook | course、title、source_url，选填已核对的 download_url、grade、edition、author、isbn |
| lookup_textbook | course 与 query 或 page，选填 grade、book_id、limit |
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
| lettering | 读取或设置整库纸面字号与个人字迹。scale=88 表示原字号的 88%，enabled 开关已导入的字形。MCP 使用 handwriting_preferences。用户提供照片时，本地可传 photo_path 与 boxes（字符到原图像素矩形 [左,上,右,下] 或多边形点列）；先目视核对字与选区，已有字形会合并到当前字迹。可读取 profiles，传 profile_id 选择已保存的字迹，或用 profile_name 改名。和字形一同传 new_profile=true、profile_name 可新建一套。要移除或恢复已保存的内容，先读该套字迹，再传 profile_id 和 source_changes。font 与 samples 各自用 {"remove": 当前文件标识} 或 {"restore": 已移除文件标识}。 |
| arrow | note_id，version，source，target，选填 label、side；编辑或删除时附 arrow_id，删除传 remove=true |

`python -X utf8 notebook.py call search --file 查询.json` 从磁盘检索；`python -X utf8 notebook.py call insert --file 增补.json --viewer` 还会启动阅读服务，使回执的本地链接可以直接打开。没有改动时，可用 `read --viewer` 启动阅读服务，使用读到的 URL 加上 #块ID。所有操作都基于同一个 notebooks/ 目录；环境变量 INKBOOK_VAULT 可以统一指定其他位置。
