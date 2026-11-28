const visualIntro = /\b(?:graph|chart|diagram|table|figure|photograph|image) (?:below |above )?(?:shows?|illustrates?|gives?|represents?)\b/i;
const examInstruction = /^(?:\([ivxlcdm]+\)\s*)?(?:analyse|calculate|compare|complete|describe|determine|draw|estimate|explain|give|identify|name|plot|predict|state|suggest|use|what|which|why|how)\b/i;

export function formatTutorQuestionLabel(label: string) {
  return label.replace(/^(\d+)\(([a-z])\(([ivxlcdm]+)\)\)$/i, '$1($2)($3)');
}

export function tutorQuestionLayout(prompt: string, assetDescriptions: string[]) {
  const lines = prompt.split(/\r?\n/);
  const cue = lines.findIndex((line) => visualIntro.test(line));
  const instruction = lines.findIndex((line, index) => index > cue && examInstruction.test(line.trim()));
  if (!assetDescriptions.length || cue < 0) {
    return { beforeVisuals: prompt, afterVisuals: '' };
  }
  if (instruction < 0) {
    return { beforeVisuals: lines.slice(0, cue + 1).join('\n'), afterVisuals: lines.slice(cue + 1).join('\n').trim() };
  }
  const between = lines.slice(cue + 1, instruction).map((line) => line.trim()).filter(Boolean);
  const reviewedLabels = assetDescriptions.flatMap((description) => {
    const match = description.match(/Visible source labels\/text:\s*(.*)$/i);
    return match ? match[1].toLowerCase().match(/[^\W_]+(?:\.\d+)?/g) ?? [] : [];
  });
  // Old imports sometimes appended the graph's extracted ticks and labels to
  // the prose. Hide only a block identified by the reviewed visual metadata.
  const number = /^[-−+]?\d+(?:\.\d+)?$/;
  const isLegacyGraphText = between.filter((line) => number.test(line)).length >= 4 &&
    between.every((line) => (line.toLowerCase().match(/[^\W_]+(?:\.\d+)?/g) ?? [])
      .every((token) => reviewedLabels.includes(token)));
  const isNumberedKaryotype = between.length === 23 &&
    between.slice(0, 22).every((line, index) => line === String(index + 1)) &&
    /^(?:XX|XY|X0|XXY|XYY|XXX)$/i.test(between[22]) &&
    assetDescriptions.some((description) => /karyotype/i.test(description));
  return {
    beforeVisuals: lines.slice(0, isLegacyGraphText || isNumberedKaryotype ? cue + 1 : instruction).join('\n').trim(),
    afterVisuals: lines.slice(instruction).join('\n').trim(),
  };
}

export function tutorQuestionTextBlocks(content: string) {
  const lines = content.split(/\r?\n/);
  const blocks: ({ kind: 'text'; text: string } | { kind: 'table'; header: string[]; rows: string[][] })[] = [];
  const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());
  const hasCells = (line: string) => line.includes('|') && cells(line).length >= 2;
  let start = 0;
  while (start < lines.length) {
    let end = start + 1;
    const header = cells(lines[start]);
    if (hasCells(lines[start])) {
      while (end < lines.length && hasCells(lines[end]) && cells(lines[end]).length === header.length) end++;
    }
    const rows = lines.slice(start + 1, end).map(cells)
      .filter((row) => !row.every((cell) => /^:?-{3,}:?$/.test(cell)));
    if (rows.length) {
      blocks.push({ kind: 'table', header, rows });
    } else {
      const previous = blocks.at(-1);
      if (previous?.kind === 'text') previous.text += '\n' + lines.slice(start, end).join('\n');
      else blocks.push({ kind: 'text', text: lines.slice(start, end).join('\n') });
    }
    start = end;
  }
  return blocks;
}
