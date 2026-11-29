# 可选的独立 DeepSeek 终端

手头只有 API Key、想单独开终端聊天时可选用此入口。已经在使用学习智能体，可以直接在原对话记笔记。[接入已有智能体](../README.md#在常用的-ai-里开始)

在项目目录执行 `python -m pip install -r requirements.txt`，然后运行下面的命令。按提示输入自己的 DeepSeek API Key，输入时隐藏。已经设置 `DEEPSEEK_API_KEY` 的用户可以直接开始。默认模型为 `deepseek-flash`，可用 `chat --model 模型名` 更换。

~~~sh
python -X utf8 notebook.py chat
~~~

1. 在这个终端对话里问「为什么一阶 RC 低通的输出取在电容两端时，高频会衰减？」。听懂后说「把刚才的原因记一下，顺手画个图」。DeepSeek 理解讨论内容，本地笔记工具查找落笔位置、画图并保存。终端会显示真实笔记位置和阅读链接。
2. 要贴实验截图，输入 `/attach "图片的完整路径"`，接着说「把这张示波器截图贴到刚才的解释下面」。原图在本地导入，模型收到附件名和编号。这个入口可以贴原图，讲解图中细节时可补一句你看到的现象。
3. 输入 `/new` 可以换一个学习对话，原有笔记仍可检索。`/quit` 退出。打开 `Start.cmd` 或运行 `python -X utf8 notebook.py open`，即可在书架上阅读、修改或导出。

学习对话、检索到的笔记和选中的教材摘录会发送给 DeepSeek。为新课找书时，客户端也可用同一把 Key 调用 DeepSeek 网页搜索，查询包含课程和已知书目信息。原书和截图保存在本机。API 按账户计费。电路、带角弧的几何图、函数曲线、手写字体与 PDF 都在本地绘制。可用 `python -X utf8 notebook.py --vault "E:\GPT\学习笔记" chat` 更换存放目录，打开书架时使用同一目录。[DeepSeek 官方 API](https://api-docs.deepseek.com/) · [工具调用说明](https://api-docs.deepseek.com/guides/tool_calls/)
