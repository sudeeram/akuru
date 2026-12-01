'use client';
import { formatTutorQuestionLabel, tutorQuestionLayout } from '@/lib/tutor-question-format';
import { type ReactNode, useEffect, useRef, useState } from 'react';
import type { TutorQuestionSet } from '@/api/tutoring/tutor.types';
import { Button } from '@/components/ui/button';
import { LearningImage } from './learning-media';
import { TutorQuestionContent } from './tutor-question-content';
import { TutorMessageContent } from './tutor-chat-elements';
import { DeterministicAnswerInput } from './deterministic-answer-input';

export function TutorQuestionSetCard({value, busy, send, nextLabel, allowWorkingUpload, workingUrl, help, answerDeadline, paused = false, onAnswerChange, reviewing = false}: {
  value: TutorQuestionSet; busy: boolean; send: (text: string, file?: File) => Promise<boolean | void>; nextLabel?: string;
  allowWorkingUpload?: boolean; workingUrl?: string; help?: ReactNode; answerDeadline?: number; paused?: boolean; onAnswerChange?: () => void; reviewing?: boolean;
}) {
  const [draft, setDraft] = useState('');
  const [working, setWorking] = useState<File>();
  const [workingError, setWorkingError] = useState('');
  const workingInput = useRef<HTMLInputElement>(null);
  const [expiredDeadline, setExpiredDeadline] = useState<number>();
  useEffect(() => {
    if (answerDeadline === undefined) return;
    const timeout = window.setTimeout(() => setExpiredDeadline(answerDeadline), Math.max(0, answerDeadline - Date.now()));
    return () => window.clearTimeout(timeout);
  }, [answerDeadline]);
  const practiceActionDisabled = busy || value.processing || paused;
  const expired = answerDeadline !== undefined && expiredDeadline === answerDeadline;
  const answerDisabled = practiceActionDisabled || expired;
  const q = value.question;
  const sharedAssets = q?.assets?.filter((asset) => asset.placement === 'shared') ?? [];
  const partAssets = q?.assets?.filter((asset) => asset.placement !== 'shared') ?? [];
  const shared = tutorQuestionLayout(q?.sharedStem ?? '', sharedAssets.map((asset) => asset.alt));
  const layout = tutorQuestionLayout(q?.prompt ?? '', partAssets.map((asset) => asset.alt));
  const f = value.feedback;
  const waiting = value.itemStatus === 'awaiting_answer';
  const status = value.answer != null ? 'Answered' : value.itemStatus === 'skipped' ? 'Skipped'
    : value.itemStatus === 'revealed' ? 'Answer revealed' : 'Unanswered';
  return <section className={value.guidedPractice ? "panel stack guided-item-card" : "panel stack"} aria-label="Topic practice set">
    <header className={value.guidedPractice ? "guided-item-heading" : undefined}>
      <small>{value.sourceKind === 'generated' ? 'AKURU-GENERATED EXAM-STYLE PRACTICE' : 'ORIGINAL PAST-PAPER PRACTICE'}</small>
      <h3>{value.topicTitles.join(' · ')}</h3>
      {value.guidedPractice && q && <div className="guided-item-source">
        <strong>{q.sourceLabel} · {formatTutorQuestionLabel(q.label)}</strong>
        <span className="guided-marks-label">{q.marks} {q.marks === 1 ? 'mark' : 'marks'}</span>
        <span className={`rounded-full px-2 py-1 text-xs font-semibold ${status === 'Answered' ? 'bg-emerald-100 text-emerald-900' : 'bg-amber-100 text-amber-950'}`}>{status}</span>
      </div>}
      {!value.guidedPractice && <><p>Question {Math.min(value.position, value.availableCount)} of {value.availableCount} · {value.completedCount} completed · {value.status}</p>
      <progress aria-label="Practice set progress" value={value.completedCount} max={value.availableCount} style={{width: '100%'}} /></>}
      {value.message && <output>{value.message}</output>}
    </header>
    {(value.status === 'active' || reviewing) && q && <>
      {!value.guidedPractice && <p><strong>{q.sourceLabel} · {formatTutorQuestionLabel(q.label)}</strong> · {q.marks} {q.marks === 1 ? 'mark' : 'marks'}</p>}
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
      {waiting && !reviewing && <form className="stack" onChangeCapture={onAnswerChange} onSubmit={async event => {
        event.preventDefault();
        if ((draft.trim() || working) && !answerDisabled && !workingError &&
            await send(`My answer: ${draft.trim()}`, working) !== false) {
          setDraft('');
          setWorking(undefined);
        }
      }}>
        {q.choices?.length ? <fieldset className="stack" disabled={answerDisabled}>
          <legend>Your answer</legend>
          {q.choices.map(choice => <label key={choice.value} className="row">
            <input type="radio" name="practice-set-choice" value={choice.value}
              checked={draft === choice.value} onChange={() => setDraft(choice.value)} />
            <span>{choice.label ? `${choice.value}. ${choice.label}` : `Option ${choice.value}`}</span>
          </label>)}
        </fieldset> : q.answerFormat ? <DeterministicAnswerInput format={q.answerFormat} value={draft}
          onChange={setDraft} disabled={answerDisabled} /> : <>
          <label htmlFor="practice-set-answer">{q.responseType === 'drawing' ? 'Notes about your drawing (optional)' : 'Your answer'}</label>
          <textarea id="practice-set-answer" rows={4} maxLength={7500} value={draft} disabled={answerDisabled}
            onChange={event => setDraft(event.target.value)} />
        </>}
        {allowWorkingUpload && <div className="guided-working-row">
          <label htmlFor="guided-practice-working">{q.responseType === 'drawing' ? 'Upload your drawing' : 'Attach handwritten working or a drawing'}</label>
          <input ref={workingInput} id="guided-practice-working" type="file" accept=".png,.jpg,.jpeg,.pdf"
            aria-describedby="guided-practice-working-help"
            disabled={answerDisabled} onChange={event => {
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
          <small id="guided-practice-working-help">PNG, JPEG or PDF · 5 MB max · PDFs up to 3 pages</small>
          {(working || workingError) && <Button type="button" variant="outline" disabled={practiceActionDisabled} onClick={() => {
            if (workingInput.current) workingInput.current.value = '';
            setWorking(undefined);
            setWorkingError('');
          }}>Remove attachment</Button>}
          {workingError && <p className="error" role="alert">{workingError}</p>}
        </div>}
        <Button type="submit" disabled={answerDisabled || !!workingError ||
          (allowWorkingUpload && q.responseType === 'drawing' ? !working : !draft.trim() && !working)}>{value.guidedPractice ? 'Check my answer' : 'Submit for feedback'}</Button>
      </form>}
      {value.reward && <p className="guided-reward" aria-live="polite">
        <strong>+{value.reward.xp} XP</strong>
        {value.reward.stars != null && <span className="guided-earned-stars"><span aria-hidden="true">★</span> {value.reward.stars} / 5 stars</span>}
      </p>}
      {f && <div className="guided-feedback" aria-live="polite">
        <h4>{f.score === null ? 'Guidance without a score' : `AI score: ${f.score}/${f.maximum}`}</h4>
        <p>Learning feedback, not a certified exam result.</p>
        {([['Correct points', f.correctPoints], ['Mistakes', f.mistakes], ['Missing points', f.omissions]] as const).map(([label, items]) => items.length > 0 && <div className="guided-feedback-points" data-kind={label} key={label}>
          <strong>{label}</strong><ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
        </div>)}
        <div className="panel"><h4>A better answer</h4><TutorMessageContent content={f.improvedAnswer} /></div>
        <details className="guided-feedback-detail"><summary>Why this answer is better</summary><TutorMessageContent content={f.explanation} /></details>
        {f.uncertainty && <p><strong>Uncertainty:</strong> {f.uncertainty}</p>}
      </div>}
    </>}
    {!reviewing && value.status === 'active' && <div className="guided-item-actions"><div className="guided-help-actions">
      {!q && <Button disabled={practiceActionDisabled} onClick={() => void send('Retry generation')}>Retry generation</Button>}
      {value.itemStatus === 'feedback_unavailable' && <Button disabled={practiceActionDisabled} onClick={() => void send('Retry feedback')}>Retry feedback</Button>}
      {waiting && <>
        <Button disabled={practiceActionDisabled} variant="outline" onClick={() => void send('Give me a hint')}>{value.guidedPractice ? 'Show a hint' : 'Hint'}</Button>
        {value.guidedPractice && <Button disabled={practiceActionDisabled} variant="outline" onClick={() => void send('Explain the method')}>Explain the method</Button>}
        <Button disabled={practiceActionDisabled} variant="outline" onClick={() => void send('Show answer')}>Show answer</Button>

      </>}
      {['feedback', 'revealed', 'skipped'].includes(value.itemStatus) && <Button disabled={practiceActionDisabled} onClick={() => { setDraft(''); void send('Next question'); }}>
        {nextLabel ?? (value.position >= value.availableCount ? (value.guidedPractice ? 'Complete practice' : 'Complete set') : 'Next question')}
      </Button>}
      </div>
      <div className="guided-exit-actions">
      {waiting && <Button disabled={practiceActionDisabled} variant="outline" className={value.guidedPractice ? "guided-skip-button" : undefined} onClick={() => void send('Skip question')}>Skip</Button>}
      <Button disabled={busy} variant="outline" className={value.guidedPractice ? "guided-exit-button" : undefined} onClick={() => {
        const message = value.guidedPractice
          ? 'Exit practice early? Any answer you’re still typing will be discarded.'
          : 'Stop this set? Your saved answers and feedback will remain in your history.';
        if (window.confirm(message)) void send('Stop practice');
      }}>{value.guidedPractice ? 'Exit practice early' : 'Stop set'}</Button>
      </div>
    </div>}
    {help}
    {q && (value.status === "active" || reviewing) && <>
      {value.guidedPractice && value.itemStatus === 'revealed' && q.suggestedAnswer && (
        <section className="panel guided-feedback-detail">
          <h4>Example answer</h4><TutorMessageContent content={q.suggestedAnswer} />
        </section>
      )}
      {q.markingGuidance && <details className="guided-feedback-detail" open={value.guidedPractice && value.itemStatus === "revealed" ? true : undefined}><summary>{value.sourceKind === 'generated' ? 'Generated suggested marking guidance' : 'Approved marking guidance'}</summary>
        {!value.guidedPractice && q.suggestedAnswer && <TutorMessageContent content={q.suggestedAnswer} />}
        <ul>{q.markingGuidance.map(point => <li key={point.code}>{point.text}</li>)}</ul>
        {q.answerAssets?.map(asset => <figure key={asset.url} style={{margin: 0, maxWidth: 560}}>
          <LearningImage src={asset.url} description={asset.alt} />
          <figcaption>{asset.origin === 'ai_generated' ? 'AI-generated worked answer · reviewed' : 'Approved mark-scheme answer visual'}{asset.caption ? ` · ${asset.caption}` : ''}</figcaption>
        </figure>)}
        {q.alternatives?.map((text, i) => <p key={i}>{text}</p>)}
        {q.examinerAdvice && q.examinerAdvice.length > 0 && <details><summary>Reviewed examiner guidance</summary>{q.examinerAdvice.map((text, i) => <p key={i}>{text}</p>)}</details>}
      </details>}
    </>}
    {!reviewing && value.status !== 'active' && <div><p>
      Indicative total for unassisted scored answers: {value.summary.indicativeMarks || 0}/{value.summary.maximumMarks || 0}.
      {' '}{value.summary.assistedOrSkipped || 0} assisted or skipped. These results are not certified mastery measurements.
    </p>
      {!!value.summary.strengths?.length && <div><h4>Strengths from this set</h4><ul>{value.summary.strengths.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
      {!!value.summary.revisionSuggestions?.length && <div><h4>What to revise next</h4><p>Revisit {value.topicTitles.join(' and ')} with these points in mind:</p><ul>{value.summary.revisionSuggestions.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
    </div>}
  </section>;
}
