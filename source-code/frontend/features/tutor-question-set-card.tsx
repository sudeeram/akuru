'use client';
import { formatTutorQuestionLabel, tutorQuestionLayout } from '@/lib/tutor-question-format';
import { useRef, useState } from 'react';
import type { TutorQuestionSet } from '@/api/tutoring/tutor.types';
import { Button } from '@/components/ui/button';
import { LearningImage } from './learning-media';
import { TutorQuestionContent } from './tutor-question-content';
import { TutorMessageContent } from './tutor-chat-elements';
import { DeterministicAnswerInput } from './deterministic-answer-input';

export function TutorQuestionSetCard({value, busy, send, nextLabel, allowWorkingUpload, workingUrl}: {
  value: TutorQuestionSet; busy: boolean; send: (text: string, file?: File) => Promise<boolean | void>; nextLabel?: string;
  allowWorkingUpload?: boolean; workingUrl?: string;
}) {
  const [draft, setDraft] = useState('');
  const [working, setWorking] = useState<File>();
  const [workingError, setWorkingError] = useState('');
  const workingInput = useRef<HTMLInputElement>(null);
  const q = value.question;
  const sharedAssets = q?.assets?.filter((asset) => asset.placement === 'shared') ?? [];
  const partAssets = q?.assets?.filter((asset) => asset.placement !== 'shared') ?? [];
  const shared = tutorQuestionLayout(q?.sharedStem ?? '', sharedAssets.map((asset) => asset.alt));
  const layout = tutorQuestionLayout(q?.prompt ?? '', partAssets.map((asset) => asset.alt));
  const f = value.feedback;
  const waiting = value.itemStatus === 'awaiting_answer';
  return <section className="panel stack" aria-label="Topic practice set">
    <header>
      <small>{value.sourceKind === 'generated' ? 'AKURU-GENERATED EXAM-STYLE PRACTICE' : 'ORIGINAL PAST-PAPER PRACTICE'}</small>
      <h3>{value.topicTitles.join(' · ')}</h3>
      {!value.guidedPractice && <><p>Question {Math.min(value.position, value.availableCount)} of {value.availableCount} · {value.completedCount} completed · {value.status}</p>
      <progress aria-label="Practice set progress" value={value.completedCount} max={value.availableCount} style={{width: '100%'}} /></>}
      {value.message && <output>{value.message}</output>}
    </header>
    {value.status === 'active' && q && <>
      <p><strong>{q.sourceLabel} · {formatTutorQuestionLabel(q.label)}</strong> · {q.marks} {q.marks === 1 ? 'mark' : 'marks'}</p>
      <TutorQuestionContent content={shared.beforeVisuals} />
      {sharedAssets.map((asset) => <LearningImage key={asset.url} src={asset.url} description={asset.alt} />)}
      <TutorQuestionContent content={shared.afterVisuals} />
      <TutorQuestionContent content={layout.beforeVisuals} />
      {partAssets.map((asset) => <LearningImage key={asset.url} src={asset.url} description={asset.alt} />)}
      <TutorQuestionContent content={layout.afterVisuals} />
      {value.working && <p>Submitted working{' '}
        {workingUrl ? <a href={workingUrl}>{value.working.name}</a> : value.working.name}
      </p>}
      {value.answer && <details><summary>Your saved response</summary><p style={{whiteSpace: 'pre-wrap'}}>{value.answer}</p></details>}
      {waiting && <form className="stack" onSubmit={async event => {
        event.preventDefault();
        if ((draft.trim() || working) && !busy && !workingError &&
            await send(`My answer: ${draft.trim()}`, working) !== false) {
          setDraft('');
          setWorking(undefined);
        }
      }}>
        {q.choices?.length ? <fieldset className="stack" disabled={busy || value.processing}>
          <legend>Your answer</legend>
          {q.choices.map(choice => <label key={choice.value} className="row">
            <input type="radio" name="practice-set-choice" value={choice.value}
              checked={draft === choice.value} onChange={() => setDraft(choice.value)} />
            <span>{choice.label ? `${choice.value}. ${choice.label}` : `Option ${choice.value}`}</span>
          </label>)}
        </fieldset> : q.answerFormat ? <DeterministicAnswerInput format={q.answerFormat} value={draft}
          onChange={setDraft} disabled={busy || value.processing} /> : <>
          <label htmlFor="practice-set-answer">{q.responseType === 'drawing' ? 'Notes about your drawing (optional)' : 'Your answer'}</label>
          <textarea id="practice-set-answer" rows={4} maxLength={7500} value={draft} disabled={busy || value.processing}
            onChange={event => setDraft(event.target.value)} />
        </>}
        {allowWorkingUpload && <div className="stack">
          <label htmlFor="guided-practice-working">{q.responseType === 'drawing' ? 'Upload your drawing' : 'Attach handwritten working or a drawing'}</label>
          <input ref={workingInput} id="guided-practice-working" type="file" accept=".png,.jpg,.jpeg,.pdf"
            aria-describedby="guided-practice-working-help"
            disabled={busy || value.processing} onChange={event => {
              const file = event.target.files?.[0];
              setWorking(undefined);
              setWorkingError('');
              if (!file) return;
              if (!['image/png', 'image/jpeg', 'application/pdf'].includes(file.type)) {
                setWorkingError('Choose a PNG, JPEG or PDF file.');
              } else if (file.size > 5 * 1024 * 1024) {
                setWorkingError('Choose a file of 5 MB or less.');
              } else {
                setWorking(file);
                return;
              }
              event.target.value = '';
            }} />
          <small id="guided-practice-working-help">One PNG, JPEG or PDF up to 5 MB. PDFs can contain up to three pages. AKURU uses the attachment to give feedback when you submit.</small>
          {(working || workingError) && <Button type="button" variant="outline" disabled={busy} onClick={() => {
            if (workingInput.current) workingInput.current.value = '';
            setWorking(undefined);
            setWorkingError('');
          }}>Remove attachment</Button>}
          {workingError && <p className="error" role="alert">{workingError}</p>}
        </div>}
        <Button type="submit" disabled={busy || value.processing || !!workingError ||
          (allowWorkingUpload && q.responseType === 'drawing' ? !working : !draft.trim() && !working)}>Submit for feedback</Button>
      </form>}
      {value.reward && <p aria-live="polite">
        <strong>+{value.reward.xp} XP</strong>
        {value.reward.stars != null && <> · <span aria-hidden="true">★</span> {value.reward.stars} / 5 stars</>}
      </p>}
      {f && <div className="stack" aria-live="polite">
        <h4>{f.score === null ? 'Guidance without a score' : `Indicative AI score: ${f.score}/${f.maximum}`}</h4>
        <p>Learning feedback, not a certified exam result.</p>
        {([['Correct points', f.correctPoints], ['Mistakes', f.mistakes], ['Missing points', f.omissions]] as const).map(([label, items]) => items.length > 0 && <div key={label}>
          <strong>{label}</strong><ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
        </div>)}
        <div className="panel"><h4>AKURU suggested better answer</h4><TutorMessageContent content={f.improvedAnswer} /></div>
        <details><summary>Why this answer is better</summary><TutorMessageContent content={f.explanation} /></details>
        {f.uncertainty && <p><strong>Uncertainty:</strong> {f.uncertainty}</p>}
      </div>}
      {q.markingGuidance && <details><summary>{value.sourceKind === 'generated' ? 'Generated suggested marking guidance' : 'Approved marking guidance'}</summary>
        {q.suggestedAnswer && <TutorMessageContent content={q.suggestedAnswer} />}
        <ul>{q.markingGuidance.map(point => <li key={point.code}>{point.text}</li>)}</ul>
        {q.answerAssets?.map(asset => <figure key={asset.url} style={{margin: 0, maxWidth: 560}}>
          <LearningImage src={asset.url} description={asset.alt} />
          <figcaption>{asset.origin === 'ai_generated' ? 'AI-generated worked answer · reviewed' : 'Approved mark-scheme answer visual'}{asset.caption ? ` · ${asset.caption}` : ''}</figcaption>
        </figure>)}
        {q.alternatives?.map((text, i) => <p key={i}>{text}</p>)}
        {q.examinerAdvice && q.examinerAdvice.length > 0 && <details><summary>Reviewed examiner guidance</summary>{q.examinerAdvice.map((text, i) => <p key={i}>{text}</p>)}</details>}
      </details>}
    </>}
    {value.status === 'active' && <div className="row" style={{flexWrap: 'wrap'}}>
      {!q && <Button disabled={busy} onClick={() => void send('Retry generation')}>Retry generation</Button>}
      {value.itemStatus === 'feedback_unavailable' && <Button disabled={busy} onClick={() => void send('Retry feedback')}>Retry feedback</Button>}
      {waiting && <>
        <Button disabled={busy} variant="outline" onClick={() => void send('Give me a hint')}>{value.guidedPractice ? 'Show a hint' : 'Hint'}</Button>
        {value.guidedPractice && <Button disabled={busy} variant="outline" onClick={() => void send('Explain the method')}>Explain the method</Button>}
        <Button disabled={busy} variant="outline" onClick={() => void send('Show answer')}>Show answer</Button>
        <Button disabled={busy} variant="outline" onClick={() => void send('Skip question')}>Skip</Button>
      </>}
      {['feedback', 'revealed', 'skipped'].includes(value.itemStatus) && <Button disabled={busy} onClick={() => { setDraft(''); void send('Next question'); }}>
        {nextLabel ?? (value.position >= value.availableCount ? (value.guidedPractice ? 'Complete practice' : 'Complete set') : 'Next question')}
      </Button>}
      <Button disabled={busy} variant="outline" onClick={() => {
        const message = value.guidedPractice
          ? 'Exit practice early? Your submitted answers and feedback will stay in Tutor room. Any answer you’re still typing will be discarded.'
          : 'Stop this set? Your saved answers and feedback will remain in your history.';
        if (window.confirm(message)) void send('Stop practice');
      }}>{value.guidedPractice ? 'Exit practice early' : 'Stop set'}</Button>
    </div>}
    {value.status !== 'active' && <div><p>
      Indicative total for unassisted scored answers: {value.summary.indicativeMarks || 0}/{value.summary.maximumMarks || 0}.
      {' '}{value.summary.assistedOrSkipped || 0} assisted or skipped. These results are not certified mastery measurements.
    </p>
      {!!value.summary.strengths?.length && <div><h4>Strengths from this set</h4><ul>{value.summary.strengths.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
      {!!value.summary.revisionSuggestions?.length && <div><h4>What to revise next</h4><p>Revisit {value.topicTitles.join(' and ')} with these points in mind:</p><ul>{value.summary.revisionSuggestions.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
    </div>}
  </section>;
}
