/**
 * CodeMirror setup for django-powerwiki
 *
 * This is not a vendored third-party file - it is here as the entry point
 * for the esbuild bundle.
 *
 * After making changes to this file, rebuild with `make codemirror`
 */
import {
  EditorView, keymap,
  highlightSpecialChars, drawSelection, dropCursor,
  rectangularSelection, crosshairCursor,
  highlightActiveLine,
} from "@codemirror/view";
import { EditorState } from "@codemirror/state";
import { history, defaultKeymap, historyKeymap } from "@codemirror/commands";
import { highlightSelectionMatches, searchKeymap } from "@codemirror/search";
import {
  indentOnInput, syntaxHighlighting, defaultHighlightStyle,
  bracketMatching, foldGutter, foldKeymap,
} from "@codemirror/language";
import {
  closeBrackets, autocompletion,
  closeBracketsKeymap, completionKeymap,
} from "@codemirror/autocomplete";
import { lintKeymap } from "@codemirror/lint";
import { markdown } from "@codemirror/lang-markdown";
import { rst } from "./codemirror-rst.js";

// basicSetup minus lineNumbers and highlightActiveLineGutter
const setup = [
  highlightSpecialChars(),
  history(),
  foldGutter(),
  drawSelection(),
  dropCursor(),
  EditorState.allowMultipleSelections.of(true),
  indentOnInput(),
  syntaxHighlighting(defaultHighlightStyle, { fallback: true }),
  bracketMatching(),
  closeBrackets(),
  autocompletion(),
  rectangularSelection(),
  crosshairCursor(),
  highlightActiveLine(),
  highlightSelectionMatches(),
  keymap.of([
    ...closeBracketsKeymap,
    ...defaultKeymap,
    ...searchKeymap,
    ...historyKeymap,
    ...foldKeymap,
    ...completionKeymap,
    ...lintKeymap,
  ]),
];

const languages = {
  markdown,
  rst: () => rst,
};

export function createEditor(textarea, modeName) {
  const langFactory = languages[modeName];

  const view = new EditorView({
    doc: textarea.value,
    extensions: [
      setup,
      EditorView.lineWrapping,
      keymap.of([{
        key: "Tab",
        run: (view) => {
          view.dispatch(view.state.replaceSelection("  "));
          return true;
        },
      }]),
      ...(langFactory ? [langFactory()] : []),
    ],
    parent: textarea.parentElement,
  });

  textarea.style.display = "none";

  const form = textarea.closest("form");
  const syncHandler = () => { textarea.value = view.state.doc.toString(); };
  if (form) form.addEventListener("submit", syncHandler);

  return {
    destroy() {
      if (form) form.removeEventListener("submit", syncHandler);
      view.destroy();
      textarea.style.display = "";
    },
  };
}
