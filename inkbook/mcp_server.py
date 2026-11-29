from typing import Literal
from .stdio import StdioTools
from pydantic import BaseModel, ConfigDict, Field

from .api import dispatch, notebook_scope
from .store import Vault
from .textbook_tools import TextbookSession, register_textbooks


class TextbookRef(BaseModel):
    book_id: str = Field(description="Real book ID from lookup_textbook.")
    page: int = Field(ge=1, description="One-based PDF page or EPUB layout position returned by lookup.")


class NewBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["markdown","aside","image"] = "markdown"
    key: str = Field(description="Stable idea key. Reuse an existing key for a repeat. Give the figure its own key.")
    label: str | None = None
    review_question: str | None = Field(default=None, max_length=280,
        description="Optional focused recall question answered by this exact block. Keep quoted source wording untouched.")
    review_excluded: bool | None = Field(default=None,
        description="Set true when the student asks to remove this block from self-tests. Set false to restore it.")
    text: str | None = Field(default=None, description="Editable Markdown with $inline$ or $$display$$ LaTeX.")
    asset: str | None = None
    caption: str | None = None
    width: float | None = None
    align: Literal["left","center","right"] | None = None
    textbook_ref: TextbookRef | None = None


def notebook_tools(v: Vault, *, image_importer=None, textbook_importer=None, web_search=None):
    from .viewer import with_viewer
    app=StdioTools((
        "Inkbook 是当前学习对话的课程笔记工具。学生说「记一下」「做个笔记」「把刚才那一步补到公式旁」时，直接用本次讨论确定内容。"
        "用 list_notebooks 确认课程，search_notes 检索，read_note 阅读原段，再 insert_blocks 增补或 create_note 新建。"
        "首次为新课或新年级记录时先 prepare_textbook。写入后用回执的 note_id 回读，核对目标块，回复科目、位置和链接。"
        "无需让学生换聊天窗口、复制讨论或提供模型 Key。平常提问、引用例句或说「先别记」时继续讨论。"
        "记录学生卡住的原因、适用条件等可复习要点时，可在对应原文块的 review_question 填一个具体自测题。"
        "题干保留学生的疑问，答案来自同块。只有要点适合自测时才附题，逐字保留的正文照录。已有块要加题，用 edit_block 只改 review_question。"
        "学生要考前自测时，review_deck 取本科的题，先只问一道；学生作答或要求揭晓后用 review_answer 阅读原解释。"
        "学生明确表示掌握或想再练时才 review_mark。"
        "首次为某科目或新年级记录时先 prepare_textbook，携带用户给出的书名、年级、版次、作者或 ISBN。"
        "先找已有原书，再主动联网寻找出版社、作者或开放馆藏的全文。遇到书目线索，用客户端网页搜索核对正式页面、版次及下载入口后调用 download_textbook。"
        "无法区分两个版本时只问一句；找不到可下载原书仍记录讨论，说明教材待核。"
        "用 lookup_textbook 先按知识点查章，再读实际页，原教材依据用 textbook_ref 引用。AI 的例子、助记或直观解释另标「补充理解」。"
        "一本笔记本对应一个科目。点名了模电、大物等课程或本次对话已明确课程时，用 list_notebooks 核对书目，"
        "把 notebook 编号一并传给 search_notes 和 create_note。只在本科检索，两个同样合理的课程先澄清。"
        "先 search_notes，加入同义词、学科术语和用户点名的位置，必要时 list_notebooks；"
        "read_note 阅读候选正文及符号约定。course_convention_sources 会标明约定来自哪篇笔记；教材约定冲突时优先沿用目标篇。"
        "先匹配指定落点，然后匹配公式或段落，核对已经记录的知识和配图。"
        "仅信息不足且会写成两种不同内容时简短追问。重复的记录沿用现有 key。"
        "只插入缺少的条件、推导、疑问或图，保留用户原话与手动批注。使用 insert_blocks 的 after 指向已读块。"
        "如果只有章节匹配，create_note 在原课程和章节下建新小节。显式要求画图时生成带标签的 SVG 或使用电路模板；"
        "几何角度、积分域、电路连接值得主动配图。用当前客户端的图片导入工具接收用户交付的真实附件。"
        "需要索引、段落补充或从公式指向图时，读取两个块的 ID 后用 link_blocks 画页边长箭头。"
        "成功后报告路径、新内容和工具返回的可点击 url。"))
    books = TextbookSession(v,web_search)
    register_textbooks(app,books,textbook_importer)
    def finish(result):
        return with_viewer(v,result)
    @app.register
    def search_notes(query:str, related:list[str]|None=None, limit:int=8,
                     notebook:str|None=None, course:str|None=None, grade:str|None=None, for_recording:bool=False)->dict:
        """Search saved notes, with each match linked to its exact block. Return a matching url when the student wants to revisit a passage.
        For a capture request set for_recording=true. Pass the known course or notebook and use related for alternative terminology."""
        scope = notebook_scope(v,notebook,course)
        result = {}
        if for_recording and scope:
            ready = books.prepare(scope,grade)
            result["textbook"] = (books.lookup(scope,query[:360],grade,limit=3)
                                  if ready["status"]=="ready" else ready)
        return {**result,"results":finish(v.search(query,related,limit,notebook=scope))}
    @app.register
    def list_notebooks(notebook:str|None=None,course:str|None=None)->dict:
        """List real course notebooks, including empty ones. Pass a course or ID to return its chapters, notes and an openable course link."""
        scope=notebook_scope(v,notebook,course)
        books=v.notebooks() if scope is None else [finish(v.notebook(scope))]
        return {"notebooks":books,"notes":v.catalog(notebook=scope)}
    @app.register
    def create_notebook(course:str,aliases:list[str]|None=None)->dict:
        """Create an empty course notebook, for example 大学物理. Reusing a known name returns the same book."""
        return finish(v.create_notebook(course,aliases))
    @app.register
    def read_note(note_id:str)->dict:
        """Read the current note and revision. course_convention_sources names the originating notes and chapters, with the current note first. Preserve its notation when textbooks differ."""
        return finish(v.context(note_id))
    @app.register
    def review_deck(notebook:str)->dict:
        """List this course's self-test questions and progress. Ask one question at a time and wait before revealing."""
        return dispatch(v,"review_deck",{"notebook":notebook})
    @app.register
    def review_answer(notebook:str,note_id:str,block_id:str)->dict:
        """Reveal the selected question's current original note block, figure, sources and revision."""
        return finish(dispatch(v,"review_answer",{"notebook":notebook,"note_id":note_id,"block_id":block_id}))
    @app.register
    def review_mark(notebook:str,note_id:str,block_id:str,revision:str,state:Literal["again","known"])->dict:
        """Record an explicit self-assessment after showing the original answer. Pass its returned revision."""
        return dispatch(v,"review_mark",{"notebook":notebook,"note_id":note_id,"block_id":block_id,
                                         "revision":revision,"state":state})
    @app.register
    def create_note(chapter:str,title:str,course:str|None=None,blocks:list[NewBlock]|None=None,aliases:list[str]|None=None,conventions:list[str]|None=None,paper:Literal["ruled","grid"]="ruled",notebook:str|None=None,grade:str|None=None)->dict:
        """Create a topic under the chosen course/chapter only after inspecting candidates. The same path is idempotent."""
        if course is None:
            if notebook is None:
                raise ValueError("请选择课程笔记本或提供科目")
            course=v.notebook(notebook)["course"]
        blocked,status = books.before_write(notebook or course,grade,title,any(b.textbook_ref for b in blocks or []))
        if blocked:
            return blocked
        rendered = books.cited_blocks(notebook or course,grade,blocks or [])
        return {**finish(v.create(course,chapter,title,rendered,aliases,conventions,paper,notebook=notebook)),
                "textbook_status":status}
    @app.register
    def move_note(note_id:str,version:str,notebook:str,chapter:str|None=None)->dict:
        """Move a note to an existing course notebook, optionally to another chapter. Keeps block and note links."""
        return finish(v.move_note(note_id,version,notebook,chapter))
    @app.register
    def insert_blocks(note_id:str,version:str,after:str|None,blocks:list[NewBlock],grade:str|None=None)->dict:
        """Insert immediately after a real block ID, or at the beginning with null. A repeated key, text or image is retained once."""
        course = v.read(note_id)["course"]
        query = " ".join((b.label or b.text or "") for b in blocks if b.kind!="image")
        blocked,status = books.before_write(course,grade,query,any(b.textbook_ref for b in blocks))
        if blocked:
            return blocked
        return {**finish(v.insert(note_id,version,after,books.cited_blocks(course,grade,blocks))),"textbook_status":status}
    @app.register
    def edit_block(note_id:str,version:str,block_id:str,changes:dict,grade:str|None=None)->dict:
        """Patch only named fields. Text accepts text/label. Images accept caption, width, align, strokes or label. All kinds accept review_question (empty clears a custom prompt) and review_excluded (true hides the card, false restores it)."""
        query = changes.get('text') or changes.get('caption')
        if isinstance(query,str) and query:
            blocked,_ = books.before_write(v.read(note_id)['course'],grade,query)
            if blocked:
                return blocked
        return finish(v.edit(note_id,version,block_id,changes))
    @app.register
    def handwriting_preferences(scale:int|None=None, enabled:bool|None=None,
                                profile_id:str|None=None, profile_name:str|None=None, source_changes:dict|None=None)->dict:
        """List saved handwriting, set size, select or rename a profile. To remove or restore a source, pass
        its profile_id and source_changes, e.g. {"font":{"remove":<current font ID>}}. Use the returned
        font or samples ID for removal, or the corresponding removed_sources ID for restoration."""
        from .lettering import update
        cfg=update(v,scale=scale,enabled=enabled,profile_id=profile_id,profile_name=profile_name,source_changes=source_changes)
        return {"scale":cfg["scale"],"enabled":cfg["enabled"],"sample_count":len(cfg["characters"]),
                "has_imported_font":bool(cfg["font"]),"active_profile":cfg["active_profile"],
                "profiles":[{"id":item["id"],"name":item["name"],"font":item["font"],"samples":item["samples"],
                             "removed_sources":{key:source[key] for key,source in item.get("removed_sources",{}).items()}}
                            for item in cfg["profiles"]]}
    @app.register
    def link_blocks(note_id:str,version:str,source:str|None=None,target:str|None=None,label:str="",
                    side:Literal["left","right"]="right",arrow_id:str|None=None,remove:bool=False)->dict:
        """Draw a long margin arrow from one block to another in the same note, including across pages.
        Read the note first and pass its revision and the two block IDs. Use a brief label like 见图.
        A repeated source/target pair is idempotent. To edit or remove one, pass its arrow_id."""
        return finish(v.arrow(note_id,version,source,target,label,side,arrow_id,remove))
    @app.register
    def draw_diagram(svg:str|None=None,template:Literal["rc-lowpass"]|None=None)->dict:
        """Save an original vector diagram with a viewBox, labels and geometry, or use the labeled RC low-pass template. Insert the returned asset as an image block."""
        return dispatch(v,"diagram",{"svg":svg,"template":template})
    def import_image(path:str|None=None,base64_data:str|None=None)->dict:
        """Store the original accessible local PNG, JPEG, WebP, GIF or static SVG, or explicit base64 attachment bytes. Insert returned asset near the explanation."""
        return dispatch(v,"image",{"path":path,"base64_data":base64_data},local=True)
    app.register(image_importer or import_image)
    return app


def serve(v: Vault):
    notebook_tools(v).run()
