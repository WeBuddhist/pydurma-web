// Builds the Word export: the merged text with a real Word footnote at each place
// where the editions differ (the same notes as the Markdown export, which comes
// from Pydurma's MdSerializer). Pydurma's own DocxSerializer needs pandoc, which
// can't run in the browser, so the file is made here with the docx library.
//
// docx: the docx module (https://docx.js.org), passed in so this file can also be
// tested outside the browser.

export function buildDocx(docx, result, title) {
  const { Document, Paragraph, TextRun, FootnoteReferenceRun, HeadingLevel } = docx;
  const footnotes = {};
  const paragraphs = [
    new Paragraph({ text: title, heading: HeadingLevel.HEADING_1 }),
    new Paragraph({
      children: [new TextRun({
        text: `${result.language} · editions: ${result.names.join(", ")} · ${result.n_differences} notes`,
        italics: true,
      })],
    }),
  ];
  let runs = [];
  let noteNumber = 0;

  for (const segment of result.segments) {
    const lines = segment.text.split("\n");
    lines.forEach((line, i) => {
      if (i > 0) {
        paragraphs.push(new Paragraph({ children: runs }));
        runs = [];
      }
      if (line) runs.push(new TextRun(line));
    });
    if (segment.note) {
      noteNumber += 1;
      const note = segment.note.replace(/\s*\n\s*/g, " ");
      footnotes[noteNumber] = { children: [new Paragraph({ children: [new TextRun(note)] })] };
      runs.push(new FootnoteReferenceRun(noteNumber));
    }
  }
  if (runs.length) paragraphs.push(new Paragraph({ children: runs }));

  return new Document({
    creator: "Pydurma",
    title,
    footnotes,
    sections: [{ children: paragraphs }],
  });
}
