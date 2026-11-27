// Builds the Word export: the merged text with a real Word footnote at each place
// where the editions differ, written like a printed critical apparatus. Pydurma's own
// DocxSerializer needs pandoc, which can't run in the browser, so the file is made
// here with the docx library.
//
// docx: the docx module (https://docx.js.org), passed in so this file can also be
// tested outside the browser.

// A, B, C... for the editions (then AA, AB... after Z)
export function siglaFor(names) {
  return names.map((_, i) => (i < 26 ? String.fromCharCode(65 + i) : String.fromCharCode(64 + Math.floor(i / 26)) + String.fromCharCode(65 + (i % 26))));
}

export function siglaKey(names) {
  const sigla = siglaFor(names);
  return names.map((name, i) => `${sigla[i]} = ${name}`).join(" · ");
}

// One note, like a printed critical apparatus: the reading kept in the merged text, "]",
// then each other reading with the editions that have it ("om." when an edition has
// nothing there). The editions that agree with the kept reading are not repeated.
//   དུ ] ངུ C          སྐད་ ] རྐད་ C; ད་ D          ce ] om. B
// options.punctuation: false to leave out the readings that differ from the kept one
// only in punctuation or spacing
export function apparatusNote(segment, names, options = { punctuation: true }) {
  const sigla = siglaFor(names);
  const clean = (text) => text.replace(/\s+/g, " ").trim();
  const kept = clean(segment.readings[segment.chosen] ?? segment.text);
  // a reading without any letter where the kept one has letters (only a tsheg, a daṇḍa,
  // a comma left) is an omission
  const hasLetters = (text) => /[\p{L}\p{M}]/u.test(text);
  const shown = (text) => (!text || (hasLetters(kept) && !hasLetters(text)) ? "om." : text);
  const others = new Map();   // reading as shown -> sigla, in the order of the editions
  const words = (text) => text.replace(/[^\p{L}\p{M}\p{N}]/gu, "");
  segment.readings.forEach((reading, i) => {
    const text = clean(reading);
    if (text === kept) return;
    if (!options.punctuation && words(text) === words(kept) && words(kept)) return;
    const key = shown(text);
    if (!others.has(key)) others.set(key, []);
    others.get(key).push(sigla[i]);
  });
  const variants = [...others].map(([text, who]) => `${text} ${who.join(" ")}`);
  return `${kept || "—"} ] ${variants.join("; ")}`;
}

// include(segment): whether that difference gets a footnote (all of them by default)
export function buildDocx(docx, result, title, include = () => true, options = { punctuation: true }) {
  const { Document, Paragraph, TextRun, FootnoteReferenceRun, HeadingLevel } = docx;
  const footnotes = {};
  const paragraphs = [
    new Paragraph({ text: title, heading: HeadingLevel.HEADING_1 }),
    new Paragraph({
      children: [new TextRun({
        text: `${result.language} · ${result.segments.filter((s) => s.note && include(s)).length} notes`,
        italics: true,
      })],
    }),
    new Paragraph({ children: [new TextRun({ text: "Editions: ", bold: true }), new TextRun(siglaKey(result.names))] }),
    new Paragraph({ text: "" }),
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
    if (segment.note && include(segment)) {
      noteNumber += 1;
      const note = apparatusNote(segment, result.names, options);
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
