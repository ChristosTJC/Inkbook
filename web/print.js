// Chromium makes PDF bookmarks from the printed accessibility headings, including their page positions.
function pdfOutline(sheets, docs, scope) {
  const notes = new Map(docs.map(note => [note.id, note]));
  const noteLevel = {all:3, notebook:2, note:1}[scope];
  let previous = null;
  let bodyLevels = [];

  function breadcrumb(text, level) {
    const span = document.createElement('span');
    span.textContent = text;
    if (level) {
      span.setAttribute('role', 'heading');
      span.setAttribute('aria-level', String(level));
    }
    return span;
  }

  for (const sheet of sheets) {
    const note = notes.get(sheet.dataset.note);
    const title = sheet.querySelector('.paper-title');
    if (note !== previous) {
      const newCourse = note.course !== previous?.course;
      const newChapter = newCourse || note.chapter !== previous?.chapter;
      if (newChapter && scope !== 'note') {
        sheet.querySelector('.paper-meta > span').replaceChildren(
          breadcrumb(note.course, scope === 'all' && newCourse ? 1 : 0),
          '   /   ', breadcrumb(note.chapter, noteLevel - 1));
      }
      title.setAttribute('aria-level', String(noteLevel));
      bodyLevels = [];
      previous = note;
    } else {
      title.setAttribute('role', 'presentation');
    }
    for (const heading of sheet.querySelectorAll('.page-flow :is(h1,h2,h3,h4,h5,h6)')) {
      const depth = Number(heading.tagName.slice(1));
      while (bodyLevels.length && bodyLevels.at(-1) >= depth) bodyLevels.pop();
      bodyLevels.push(depth);
      heading.setAttribute('aria-level', String(Math.min(6, noteLevel + bodyLevels.length)));
    }
  }
}

(async () => {
  try {
    if (!window.inkSnapshot) throw new Error('请从笔记本选择导出');
    if (window.inkLettering) await Book.loadLettering(window.inkLettering);
    const sheets = await Book.paginate(document.getElementById('pages'), window.inkSnapshot);
    if (window.inkPrint) {
      document.title = window.inkPrint.title;
      if (window.inkPrint.format === 'pdf') pdfOutline(sheets, window.inkSnapshot, window.inkPrint.scope);
    }
    window.inkReady = true;
  } catch (error) { window.inkError = error.message; }
})();
