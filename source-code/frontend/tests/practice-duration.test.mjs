import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import ts from 'typescript';

const { outputText } = ts.transpileModule(
  readFileSync(new URL('../lib/practice-duration.ts', import.meta.url), 'utf8'),
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } },
);
const { practiceDurationBands, fitPracticeDuration } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`
);

test('duration bands start above 20 marks and stop at the subject limit', () => {
  assert.deepEqual(practiceDurationBands('biology', 20), []);
  assert.deepEqual(practiceDurationBands('biology', 21), [{ minimum: 20, maximum: 30 }]);
  assert.deepEqual(practiceDurationBands('biology', 110).at(-1), { minimum: 100, maximum: 110 });
  assert.deepEqual(practiceDurationBands('biology', 180).at(-1), { minimum: 110, maximum: 120 });
  assert.deepEqual(practiceDurationBands('english', 180).at(-1), { minimum: 50, maximum: 60 });
});

test('practice stays within its marks budget and preserves question order', () => {
  const ordered = [18, 16, 12, 2].map((marks, index) => ({ marks, index }));
  assert.deepEqual(fitPracticeDuration(ordered, 30).map(item => item.index), [0, 2]);
  assert.deepEqual(fitPracticeDuration(ordered, 10).map(item => item.index), [3]);
  assert.deepEqual(fitPracticeDuration(ordered, 1), []);
});
