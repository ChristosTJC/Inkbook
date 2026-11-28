from typing import Literal
from .stdio import StdioTools
from pydantic import BaseModel, ConfigDict, Field

from .api import dispatch, notebook_scope
from .store import Vault


class NewBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["markdown","aside","image"] = "markdown"
    key: str = Field(description="Stable idea key. Reuse an existing key for a repeat. Give the figure its own key.")
    label: str | None = None
    text: str | None = Field(default=None, description="Editable Markdown with $inline$ or $$display$$ LaTeX.")
    asset: str | None = None
    caption: str | None = None
    width: float | None = None
    align: Literal["left","center","right"] | None = None


def notebook_tools(v: Vault, *, image_importer=None):
    from .viewer import with_viewer
    app=StdioTools((
        "正常学习时只讨论。收到「记一下」等明确指令，结合当前对话解析指代和范围。"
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
    def finish(result):
        return with_viewer(v,result)
    @app.register
    def search_notes(query:str, related:list[str]|None=None, limit:int=8,
                     notebook:str|None=None, course:str|None=None)->dict:
        """Search on-disk notes. Pass notebook or course when the class is known, e.g. 大物.
        A scoped query only returns notes in that course. Use related for alternative terminology."""
        return {"results":v.search(query,related,limit,notebook=notebook_scope(v,notebook,course))}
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
    def create_note(chapter:str,title:str,course:str|None=None,blocks:list[NewBlock]|None=None,aliases:list[str]|None=None,conventions:list[str]|None=None,paper:Literal["ruled","grid"]="ruled",notebook:str|None=None)->dict:
        """Create a topic under the chosen course/chapter only after inspecting candidates. The same path is idempotent."""
        if course is None:
            if notebook is None:
                raise ValueError("请选择课程笔记本或提供科目")
            course=v.notebook(notebook)["course"]
        return finish(v.create(course,chapter,title,[b.model_dump(exclude_none=True) for b in blocks or []],
                               aliases,conventions,paper,notebook=notebook))
    @app.register
    def move_note(note_id:str,version:str,notebook:str,chapter:str|None=None)->dict:
        """Move a note to an existing course notebook, optionally to another chapter. Keeps block and note links."""
        return finish(v.move_note(note_id,version,notebook,chapter))
    @app.register
    def insert_blocks(note_id:str,version:str,after:str|None,blocks:list[NewBlock])->dict:
        """Insert immediately after a real block ID, or at the beginning with null. A repeated key, text or image is retained once."""
        return finish(v.insert(note_id,version,after,[b.model_dump(exclude_none=True) for b in blocks]))
    @app.register
    def edit_block(note_id:str,version:str,block_id:str,changes:dict)->dict:
        """Patch only named fields. Text accepts text/label. Images accept caption, width (15–100%), align, strokes or label."""
        return finish(v.edit(note_id,version,block_id,changes))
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
