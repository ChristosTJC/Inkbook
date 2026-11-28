(async () => {
  try {
    if (!window.inkSnapshot) throw new Error('请从笔记本选择导出');
    await Book.paginate(document.getElementById('pages'), window.inkSnapshot);
    window.inkReady = true;
  } catch (error) { window.inkError = error.message; }
})();
