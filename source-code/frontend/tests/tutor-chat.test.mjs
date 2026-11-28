import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import ts from 'typescript';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
const url = (source) =>
  `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
const image = url(
  `import {createElement} from ${JSON.stringify(import.meta.resolve('react'))}; export default function Image({unoptimized,...props}) { return createElement('img', {...props,'data-direct-image':String(unoptimized)}); }`,
);
let source = ts.transpileModule(
  readFileSync(
    new URL('../features/tutor-chat-elements.tsx', import.meta.url),
    'utf8',
  ),
  {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
    },
  },
).outputText;
for (const name of [
  'react',
  'react/jsx-runtime',
  'lucide-react',
  'next/image',
]) {
  const target = name === 'next/image' ? image : import.meta.resolve(name);
  source = source
    .replaceAll(JSON.stringify(name), JSON.stringify(target))
    .replaceAll(`'${name}'`, JSON.stringify(target));
}
const {
  TutorMessageContent,
  TutorTextbookEvidence,
  TutorChatAvatar,
  TutorAnswerBasis,
  TutorTopicMatches,
} = await import(url(source));
const render = (Component, props) =>
  renderToStaticMarkup(createElement(Component, props));

test('tutor explanations render paragraphs, emphasis and lists without changing scientific notation', () => {
  const html = render(TutorMessageContent, {
    content:
      'Water is **H₂O**.\n\n1. Heat 5cm³ of water.\n2. Observe the change.\n\n- Keep the temperature at −7°C.\n- Record `0.0005g`.',
  });
  assert.match(html, /<strong>H₂O<\/strong>/);
  assert.match(html, /<ol start="1">/);
  assert.equal((html.match(/<li>/g) || []).length, 4);
  assert.match(html, /<code>0\.0005g<\/code>/);
  assert.match(html, /5cm³/);
  assert.match(html, /−7°C/);
});
test('model and student text cannot inject HTML, scripts or clickable model URLs', () => {
  for (const formatted of [true, false]) {
    const html = render(TutorMessageContent, {
      formatted,
      content:
        '<script>alert(1)</script>\n[Click](javascript:alert(1))\n<img src=x onerror=alert(1)>',
    });
    assert.doesNotMatch(html, /<script|<img|<a\b/);
    assert.match(html, /&lt;script&gt;/);
  }
  assert.match(
    render(TutorMessageContent, {
      formatted: false,
      content: '**my question**',
    }),
    /\*\*my question\*\*/,
  );
});
test('textbook evidence is closed initially and absent when no evidence exists', () => {
  const children = createElement(
    'a',
    { href: '/api/v1/private-source' },
    'Source page',
  );
  const html = render(TutorTextbookEvidence, {
    sourceCount: 2,
    visualCount: 1,
    children,
  });
  assert.match(html, /<details class="tutor-textbook-evidence">/);
  assert.doesNotMatch(html, /<details[^>]*\bopen/);
  assert.match(html, /2 sources · 1 visual aid/);
  assert.match(html, /<summary>/);
  assert.match(html, /Source page/);
  assert.equal(
    render(TutorTextbookEvidence, { sourceCount: 0, visualCount: 0, children }),
    '',
  );
});
test('tutor avatars use direct static images and supply a default when no preset is available', () => {
  const html = render(TutorChatAvatar, {
    name: 'Chemistry',
    src: '/akuru-bots/akuru-bot-celebrate.png',
  });
  assert.match(html, /data-direct-image="true"/);
  assert.match(html, /src="\/akuru-bots\/akuru-bot-celebrate.png\?v=/);
  assert.doesNotMatch(html, /_next\/image/);
  assert.match(
    render(TutorChatAvatar, { name: 'Tutor' }),
    /src="\/akuru-bots\/akuru-bot-say.png\?v=/,
  );
});

const scrollSource = ts.transpileModule(
  readFileSync(new URL('../lib/tutor-chat-scroll.ts', import.meta.url), 'utf8'),
  {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ES2022,
    },
  },
).outputText;
const { scrollTutorTurnIntoView } = await import(url(scrollSource));
test('nested conversation scrolling positions the answer without competing smooth animations', () => {
  const calls = [];
  const list = {
    scrollTop: 300,
    getBoundingClientRect: () => ({ top: 100 }),
    scrollTo: (options) => calls.push(['inner', options]),
    scrollIntoView: (options) => calls.push(['outer', options]),
  };
  const turn = {
    closest: () => list,
    getBoundingClientRect: () => ({ top: 500 }),
  };
  scrollTutorTurnIntoView(turn, false);
  assert.deepEqual(calls, [
    ['inner', { top: 684, behavior: 'instant' }],
    ['outer', { block: 'nearest', behavior: 'smooth' }],
  ]);
  calls.length = 0;
  scrollTutorTurnIntoView(turn, true);
  assert.equal(calls[1][1].behavior, 'instant');
});

const reactURL = import.meta.resolve('react');
const cardStubs = {
  './drawing-submissions': url(
    'export function DrawingSubmissions(){return null;}',
  ),
  './answer-visuals': url('export function ModelAnswerVisuals(){return null;}'),
  './learning-media': url(
    `import {createElement as h} from ${JSON.stringify(reactURL)}; export function Equation({value}){return h('code',null,value);} export function LearningImage({src,description}){return h('img',{src,alt:description});}`,
  ),
  './tutor-chat-elements': url(source),
};
let answerSource = ts.transpileModule(readFileSync(new URL('../features/deterministic-answer-input.tsx', import.meta.url), 'utf8'), {
  compilerOptions: {target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022, jsx: ts.JsxEmit.ReactJSX},
}).outputText;
const controls = url(`import {createElement as h} from ${JSON.stringify(reactURL)}; export const Input=p=>h('input',p); export const Textarea=p=>h('textarea',p); export const Button=p=>h('button',p);`);
for (const [name,target] of Object.entries({'react':reactURL,'react/jsx-runtime':import.meta.resolve('react/jsx-runtime'),'@/components/ui/input':controls,'@/components/ui/textarea':controls})) {
  answerSource=answerSource.replaceAll(JSON.stringify(name),JSON.stringify(target)).replaceAll(`'${name}'`,JSON.stringify(target));
}
cardStubs['react']=reactURL;
cardStubs['@/components/ui/button']=controls;
cardStubs['./deterministic-answer-input']=url(answerSource);
const questionFormatURL = url(ts.transpileModule(
    readFileSync(new URL('../lib/tutor-question-format.ts', import.meta.url), 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.ES2022 } },
  ).outputText);
cardStubs['@/lib/tutor-question-format'] = questionFormatURL;
let questionContentSource = ts.transpileModule(
  readFileSync(new URL('../features/tutor-question-content.tsx', import.meta.url), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.ES2022, jsx: ts.JsxEmit.ReactJSX } },
).outputText;
for (const [name, target] of [
  ['@/lib/tutor-question-format', questionFormatURL],
  ['react/jsx-runtime', import.meta.resolve('react/jsx-runtime')],
]) {
  questionContentSource = questionContentSource.replaceAll(`'${name}'`, JSON.stringify(target)).replaceAll(JSON.stringify(name), JSON.stringify(target));
}
const questionContentURL = url(questionContentSource);
cardStubs['./tutor-question-content'] = questionContentURL;
let cardSource = ts.transpileModule(
  readFileSync(
    new URL('../features/tutor-past-paper-card.tsx', import.meta.url),
    'utf8',
  ),
  {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
    },
  },
).outputText;
for (const [name, target] of Object.entries({
  ...cardStubs,
  'react/jsx-runtime': import.meta.resolve('react/jsx-runtime'),
})) {
  cardSource = cardSource
    .replaceAll(JSON.stringify(name), JSON.stringify(target))
    .replaceAll(`'${name}'`, JSON.stringify(target));
}
const { TutorPastPaperCard } = await import(url(cardSource));
const practiceCard = {
  paperTitle: 'Chemistry 1C',
  questionLabel: '3(a)',
  state: 'awaiting_answer',
  answerRevealed: false,
  markingGuidance: [{ text: 'Secret scheme guidance' }],
  alternatives: [],
  examinerAdvice: [],
  sources: [
    {
      label: 'Paper · Page 6',
      url: '/api/v1/tutoring/sessions/test/past-paper/assets/source',
    },
  ],
  practice: {
    assessmentId: 'assessment-test',
    practiceRef: 'practice-test',
    topicTitle: 'Mixtures',
    assetUrls: ['/api/v1/private-diagram'],
    question: {
      id: 'question-test',
      marks: 2,
      prompt: 'Explain the start line.',
      sharedStem: 'The chromatogram shows the inks.',
      equations: ['H₂O'],
      assetIds: ['diagram'],
      assetDescriptions: { diagram: 'Start line and solvent front' },
      drawingParts: [],
      drawingFiles: {},
    },
  },
};
test('past-paper card shows exact shared context and accessible visuals without pre-answer guidance', () => {
  const html = render(TutorPastPaperCard, {
    value: practiceCard,
    busy: false,
    refresh: () => {},
  });
  assert.match(html, /Explain the start line/);
  assert.match(html, /The chromatogram shows the inks/);
  assert.match(html, /alt="Start line and solvent front"/);
  assert.match(html, /H₂O/);
  assert.doesNotMatch(html, /Secret scheme guidance|Approved marking guidance/);
  assert.match(html, /Paper · Page 6/);
  assert.match(html, /My answer:/);
});
test('past-paper feedback is labelled, folded and safely escaped after reveal', () => {
  const value = {
    ...practiceCard,
    state: 'revealed',
    answerRevealed: true,
    markingGuidance: [
      { text: 'Pencil is insoluble. <script>alert(1)</script>' },
    ],
  };
  const html = render(TutorPastPaperCard, {
    value,
    busy: false,
    refresh: () => {},
  });
  assert.match(html, /<summary>Approved marking guidance<\/summary>/);
  assert.doesNotMatch(html, /<script>|<details[^>]*\bopen/);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /no independent mastery credit/);
});

test('teaching basis labels distinguish supplementary material and preserve legacy transcripts', () => {
  assert.equal(render(TutorAnswerBasis, {}), '');
  assert.equal(render(TutorAnswerBasis, { basis: 'unknown' }), '');
  assert.match(
    render(TutorAnswerBasis, { basis: 'supplementary' }),
    /Additional explanation/,
  );
  assert.match(
    render(TutorAnswerBasis, { basis: 'mixed' }),
    /Textbook.*additional/i,
  );
  assert.equal(render(TutorAnswerBasis, { basis: 'grounded' }), '');
  const legacy = render(TutorMessageContent, {
    content: '**Textbook-supported explanation**\n\nGrounded reply.\n\n**Additional explanation**\n\nExtra context.',
  });
  assert.doesNotMatch(legacy, /Textbook-supported/);
  assert.match(legacy, /Grounded reply/);
  assert.match(legacy, /Additional explanation/);
});


test('topic discovery renders safe evidence and uses current session state after a topic switch', () => {
  const props = {
    matches: [{ topicRef: 'topic2', topicCode: '2', topicTitle: 'Organisms', groupCode: '1',
      groupTitle: 'Life', textbookTitle: 'Biology', pageReference: 'Page 30', contentVersion: 1,
      excerpt: 'Viruses <script>unsafe</script>', active: false }],
    activeTopicRef: 'topic1', busy: false, onOpen() {},
  };
  const html = render(TutorTopicMatches, props);
  assert.match(html, /Open this topic/);
  assert.match(html, /Page 30/);
  assert.doesNotMatch(html, /<script/);
  assert.match(html, /&lt;script&gt;/);
  const current = render(TutorTopicMatches, {...props, activeTopicRef: 'topic2'});
  assert.match(current, /disabled=""/);
  assert.match(current, /Current topic/);
  assert.match(render(TutorTopicMatches, {...props, busy: true}), /disabled=""/);
  assert.equal(render(TutorTopicMatches, {...props, matches: []}), '');
});

test('deterministic practice offers labelled answer controls without rubric leakage', () => {
  const value=structuredClone(practiceCard);
  value.practice.question.answerFormat={engine:'deterministic-v1',fields:['W','X','Y'],allowWorking:false};
  const html=render(TutorPastPaperCard,{value,busy:false,refresh:()=>{},submitAnswer:async()=>{}});
  assert.equal((html.match(/<input/g)||[]).length,3);
  assert.match(html,/Submit final answer/);
  assert.doesNotMatch(html,/Secret scheme guidance|acceptedAliases|correctAnswer/);
});

test('reviewed graph sits between the setup and instruction and legacy ticks stay in the visual', async () => {
  const { tutorQuestionLayout, formatTutorQuestionLabel } = await import(questionFormatURL);
  const intro = 'Urease acts on urine to produce ammonia.\nThe graph shows how pH affects the activity of urease.';
  const prompt = `${intro}\n6\n5\n4\nUrease activity in\n3\narbitrary units\n2\n1\n0\npH\nExplain the activity of urease at pH 8.5`;
  const alt = 'Graph. Visible source labels/text: 6 5 4 3 2 1 0 Urease activity in arbitrary units pH.';
  assert.deepEqual(tutorQuestionLayout(prompt, [alt]), {
    beforeVisuals: intro,
    afterVisuals: 'Explain the activity of urease at pH 8.5',
  });
  assert.equal(tutorQuestionLayout(prompt, []).beforeVisuals, prompt);
  assert.match(tutorQuestionLayout(prompt, ['Graph with no verified labels']).beforeVisuals, /arbitrary units/);
  assert.equal(formatTutorQuestionLabel('5(b(ii))'), '5(b)(ii)');
  assert.equal(formatTutorQuestionLabel('5(b)(ii)'), '5(b)(ii)');
});

test('the chromosome question displays a labelled answer table and preserves all choices', async () => {
  const { TutorQuestionContent } = await import(questionContentURL);
  const html = render(TutorQuestionContent, {
    content: 'Which row shows the correct values?\n\nRow | Pollen grain nucleus | Root cell nucleus\nA | 6 | 6\nB | 6 | 12\nC | 12 | 6\nD | 12 | 12',
  });
  assert.match(html, /<table[^>]*aria-label="Answer options"/);
  assert.match(html, /<th scope="col">Pollen grain nucleus<\/th>/);
  assert.match(html, /<th scope="row">B<\/th><td>6<\/td><td>12<\/td>/);
  assert.equal((html.match(/scope="row"/g) || []).length, 4);
});

test('karyotype formatting keeps the instruction and leaves chromosome labels inside the visual', async () => {
  const { tutorQuestionLayout } = await import(questionFormatURL);
  const cue = 'The diagram shows the karyotype of a fetus cell.';
  const instruction = 'Give two conclusions you can make from this karyotype.';
  const prompt = [cue, ...Array.from({ length: 22 }, (_, i) => String(i + 1)), 'XX', instruction].join('\n');
  assert.deepEqual(tutorQuestionLayout(prompt, ['Complete fetal karyotype with numbered chromosome pairs.']), {
    beforeVisuals: cue,
    afterVisuals: instruction,
  });
  assert.equal(tutorQuestionLayout(prompt, []).beforeVisuals, prompt);
});

test('structured exam table appears once with intentional blanks and surrounding prose', async () => {
  const { TutorQuestionContent } = await import(questionContentURL);
  const html = render(TutorQuestionContent, {
    content: 'Water is one example.\n| Role | Substance |\n| Example | Water |\n| Digests fat |  |\nGive another example.',
  });
  assert.equal((html.match(/<table/g) || []).length, 1);
  assert.match(html, /<td>Digests fat<\/td><td><\/td>/);
  assert.ok(html.indexOf('Water is one example.') < html.indexOf('<table'));
  assert.ok(html.indexOf('Give another example.') > html.indexOf('</table>'));
});
