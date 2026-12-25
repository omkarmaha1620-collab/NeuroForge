import { useEffect, useRef } from "react";
import * as monaco from "monaco-editor/esm/vs/editor/editor.api";
import "monaco-editor/esm/vs/basic-languages/python/python.contribution";
import "monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution";
import "monaco-editor/esm/vs/basic-languages/sql/sql.contribution";
import "monaco-editor/esm/vs/basic-languages/typescript/typescript.contribution";
import "monaco-editor/esm/vs/basic-languages/javascript/javascript.contribution";
import Worker from "monaco-editor/esm/vs/editor/editor.worker?worker";

self.MonacoEnvironment = { getWorker: () => new Worker() };
monaco.editor.defineTheme("forge", {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "keyword", foreground: "c293ff" },
    { token: "keyword.flow", foreground: "c293ff" },
    { token: "string", foreground: "a8d99a" },
    { token: "number", foreground: "efaa83" },
    { token: "comment", foreground: "738196", fontStyle: "italic" },
    { token: "identifier", foreground: "d4def2" },
    { token: "type.identifier", foreground: "70d4eb" },
    { token: "delimiter", foreground: "aab6cc" },
    { token: "operators", foreground: "b7a3ff" },
    { token: "predefined", foreground: "83bbff" },
    { token: "function", foreground: "81b8ff" },
    { token: "type", foreground: "6fcfdf" },
  ],
  colors: {
    "editor.background": "#101116",
    "editor.foreground": "#dce1ed",
    "editorLineNumber.foreground": "#596173",
    "editorLineNumber.activeForeground": "#bfc6d5",
    "editor.lineHighlightBackground": "#181922",
    "editor.selectionBackground": "#423766",
    "editorIndentGuide.background1": "#22242e",
    "editorIndentGuide.activeBackground1": "#343649",
    "editorCursor.foreground": "#ba9aff",
    "editorBracketHighlight.foreground1": "#ecc280",
    "editorBracketHighlight.foreground2": "#c497f6",
    "editorBracketHighlight.foreground3": "#83b9fc",
    "scrollbar.shadow": "#00000000",
    "scrollbarSlider.background": "#474b6040",
  },
});
// Add Python semantic hints that are absent from the standalone Monarch grammar.
function accents(editor: monaco.editor.IStandaloneCodeEditor) {
  const set = editor.createDecorationsCollection();
  function update() {
    const model = editor.getModel();
    if (
      !model ||
      model.getLanguageId() !== "python" ||
      model.getLineCount() > 1500
    )
      return;
    const items: monaco.editor.IModelDeltaDecoration[] = [];
    model.getLinesContent().forEach((line, i) => {
      if (/^\s*(#|"""|')/.test(line)) return;
      for (const m of line.matchAll(/\b([A-Z]\w*|[a-z_]\w*(?=\())\b/g)) {
        if (/["']/.test(line.substring(0, m.index))) continue;
        items.push({
          range: new monaco.Range(
            i + 1,
            m.index + 1,
            i + 1,
            m.index + 1 + m[0].length,
          ),
          options: {
            inlineClassName: /^[A-Z]/.test(m[0]) ? "python-type" : "python-fn",
          },
        });
      }
    });
    set.set(items);
  }
  update();
  editor.onDidChangeModelContent(update);
}
export default function Code({
  file,
  content,
  onChange,
  onPosition,
  readOnly,
  fontSize,
}: {
  file: string;
  content: string;
  onChange: (v: string) => void;
  onPosition: (v: string) => void;
  readOnly: boolean;
  fontSize: number;
}) {
  const root = useRef<HTMLDivElement>(null);
  const latest = useRef({ onChange, onPosition });
  latest.current = { onChange, onPosition };
  const instance = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  useEffect(() => {
    const model = monaco.editor.createModel(
      content,
      undefined,
      monaco.Uri.file("/" + file),
    );
    const editor = monaco.editor.create(root.current!, {
      model,
      theme: "forge",
      automaticLayout: true,
      readOnly,
      domReadOnly: readOnly,
      fontSize,
      fontFamily: "JetBrains Mono, monospace",
      lineHeight: Math.round(fontSize * 1.72),
      padding: { top: 14, bottom: 22 },
      minimap: { enabled: false },
      glyphMargin: false,
      folding: false,
      lineNumbersMinChars: 3,
      lineDecorationsWidth: 20,
      scrollBeyondLastLine: false,
      renderLineHighlight: "line",
      overviewRulerLanes: 0,
      hideCursorInOverviewRuler: true,
      overviewRulerBorder: false,
      contextmenu: false,
      wordWrap: "off",
      bracketPairColorization: { enabled: true },
      scrollbar: { verticalScrollbarSize: 8, horizontalScrollbarSize: 8 },
      links: false,
      stickyScroll: { enabled: false },
    });
    instance.current = editor;
    accents(editor);
    editor.onDidChangeModelContent(() =>
      latest.current.onChange(editor.getValue()),
    );
    editor.onDidChangeCursorPosition((e) =>
      latest.current.onPosition(
        "Ln " + e.position.lineNumber + ", Col " + e.position.column,
      ),
    );
    return () => {
      editor.dispose();
      model.dispose();
      instance.current = null;
    };
  }, [file]);
  useEffect(() => {
    if (instance.current && instance.current.getValue() !== content)
      instance.current.setValue(content);
  }, [content]);
  useEffect(
    () =>
      instance.current?.updateOptions({
        readOnly,
        domReadOnly: readOnly,
        fontSize,
        lineHeight: Math.round(fontSize * 1.72),
      }),
    [readOnly, fontSize],
  );
  return <div className="absolute inset-0" ref={root} />;
}
