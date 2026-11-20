import { addCtrlKeyListener } from "./keys.js";
import { createEditor } from "./codemirror.js";

const markupEngineToMode = {
  "powerwiki.markup.rest.RestructuredText": "rst",
  "powerwiki.markup.md.Markdown": "markdown",
};

const formEditSave = document.getElementById("powerwiki__form-edit__save");
if (formEditSave) {
  const formMarkupEngine = document.querySelector(
    '.powerwiki__form-edit select[name="markup_engine"]'
  );
  const formContent = document.querySelector(
    '.powerwiki__form-edit__content textarea[name="content"]'
  );

  addCtrlKeyListener("s", () => formEditSave.click());

  let editor;
  const initEditor = () => {
    if (editor) editor.destroy();
    const mode = markupEngineToMode[formMarkupEngine.value] ?? null;
    editor = createEditor(formContent, mode);
  };

  formMarkupEngine.addEventListener("change", initEditor);
  initEditor();
}
