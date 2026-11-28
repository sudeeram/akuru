'use client';
import { formatTutorQuestionLabel, tutorQuestionLayout } from '@/lib/tutor-question-format';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { DeterministicAnswerInput } from './deterministic-answer-input';
import type { PastPaperChatState } from '@/api/tutoring/tutor.types';
import { DrawingSubmissions } from './drawing-submissions';
import { ModelAnswerVisuals } from './answer-visuals';
import { Equation, LearningImage } from './learning-media';
import { TutorQuestionContent } from './tutor-question-content';
import { TutorMessageContent } from './tutor-chat-elements';

export function TutorPastPaperCard({
  value,
  busy,
  refresh,
  submitAnswer,
}: {
  value: PastPaperChatState;
  busy: boolean;
  refresh: () => void;
  submitAnswer: (answer: string) => Promise<void>;
}) {
  const [answer, setAnswer] = useState('');
  const p = value.practice;
  const q = p.question;
  const sharedIds = new Set(q.visualPlacements?.shared ?? []);
  const visuals = p.assetUrls.map((src, index) => ({
    src,
    shared: sharedIds.has(q.assetIds[index]),
    description: q.assetDescriptions?.[q.assetIds[index]] || 'Reviewed question diagram',
  }));
  const sharedVisuals = visuals.filter((asset) => asset.shared);
  const partVisuals = visuals.filter((asset) => !asset.shared);
  const shared = tutorQuestionLayout(q.sharedStem ?? '', sharedVisuals.map((asset) => asset.description));
  const layout = tutorQuestionLayout(q.prompt, partVisuals.map((asset) => asset.description));
  return (
    <section
      className="panel stack tutor-past-paper-card"
      aria-label="Past-paper practice question"
    >
      <div>
        <small>
          REVIEWED PAST-PAPER PRACTICE · {value.state.replaceAll('_', ' ')}
        </small>
        <h3>
          {value.paperTitle} · Q{formatTutorQuestionLabel(value.questionLabel)}
        </h3>
        <p>
          {q.marks} {q.marks === 1 ? 'mark' : 'marks'} · {p.topicTitle}
        </p>
      </div>
      <TutorQuestionContent content={shared.beforeVisuals} />
      {sharedVisuals.map(({ src, description }) => <LearningImage key={src} src={src} description={description} />)}
      <TutorQuestionContent content={shared.afterVisuals} />
      <TutorQuestionContent content={layout.beforeVisuals} />
      {q.equations.map((equation, i) => (
        <Equation key={i} value={equation} />
      ))}
      {partVisuals.map(({ src, description }) => <LearningImage key={src} src={src} description={description} />)}
      <TutorQuestionContent content={layout.afterVisuals} />
      {value.state === 'awaiting_answer' && (
        <>
          <p>
            Type your response in the chat. Start with “My answer:” to submit
            it. Hints and answer reveals count as assisted practice.
          </p>
          {q.answerFormat && <form className="stack" onSubmit={async event => {
            event.preventDefault();
            if (!busy && answer.trim()) await submitAnswer(answer);
          }}>
            <DeterministicAnswerInput format={q.answerFormat} value={answer} onChange={setAnswer} disabled={busy} />
            <Button type="submit" disabled={busy || !answer.trim()}>Submit final answer</Button>
          </form>}
          <DrawingSubmissions
            assessmentId={p.assessmentId}
            questionId={q.id}
            parts={q.drawingParts}
            files={q.drawingFiles}
            disabled={busy}
            onSaved={async () => refresh()}
          />
        </>
      )}
      {(value.answerRevealed || value.state === 'answered') && (
        <>
          <details>
            <summary>Approved marking guidance</summary>
            <div className="stack">
              {value.markingGuidance.map((point, i) => (
                <p key={i}>{point.text}</p>
              ))}
              {value.alternatives.map((text, i) => (
                <p key={i}>{text}</p>
              ))}
            </div>
          </details>
          {!!value.examinerAdvice.length && (
            <details>
              <summary>Reviewed examiner guidance</summary>
              {value.examinerAdvice.map((text, i) => (
                <TutorMessageContent key={i} content={text} formatted={false} />
              ))}
            </details>
          )}
          <ModelAnswerVisuals
            assessmentId={p.assessmentId}
            questionId={q.id}
            visuals={q.rubric?.answerVisuals}
          />
        </>
      )}
      {!!value.sources.length && (
        <details>
          <summary>Exam source evidence ({value.sources.length})</summary>
          <div className="stack">
            {value.sources.map((source) => (
              <a
                key={source.url}
                href={source.url}
                target="_blank"
                rel="noreferrer"
              >
                {source.label}
              </a>
            ))}
          </div>
        </details>
      )}
      {value.answerRevealed && (
        <p className="muted">
          Answer revealed · assisted practice · no independent mastery credit.
        </p>
      )}
    </section>
  );
}
