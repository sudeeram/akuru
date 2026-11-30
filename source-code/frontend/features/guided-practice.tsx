import { useEffect, useRef, useState } from 'react';
import { Check, Star } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@/lib/query-keys';
import { fitPracticeDuration, practiceDurationBands } from '@/lib/practice-duration';
import {
  getGuidedQuestions, getGuidedQuestionSet, getGuidedSession, getTutorSessionOptions,
  guidedSessionPath, sendGuidedAction, startGuidedQuestion, startGuidedSession, submitGuidedWorking,
  type GuidedPracticeSession, type GuidedQuestion,
} from '@/api/tutoring/tutor.api';
import type { TutorQuestionSet, TutorSessionOptions } from '@/api/tutoring/tutor.types';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { TutorMessageContent } from './tutor-chat-elements';
import { Picker } from './shared';
import { TutorQuestionSetCard } from './tutor-question-set-card';

type Order = 'listed' | 'random' | 'marks-ascending' | 'marks-descending';
const compareLabels = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });
const romanSubparts = ['i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x'];
function compareQuestions(a: GuidedQuestion, b: GuidedQuestion) {
  const paper = compareLabels(a.paperTitle, b.paperTitle);
  if (paper) return paper;
  const parse = (label: string) => /^(\d+)(?:\(([a-z]+)\))?(?:\(([ivx]+)\))?$/i.exec(label);
  const first = parse(a.questionLabel);
  const second = parse(b.questionLabel);
  if (!first || !second) return compareLabels(a.questionLabel, b.questionLabel);
  return Number(first[1]) - Number(second[1]) || compareLabels(first[2] ?? '', second[2] ?? '') ||
    romanSubparts.indexOf(first[3]) - romanSubparts.indexOf(second[3]);
}
const message = (error: unknown) => error instanceof Error ? error.message : 'Guided practice could not complete that request.';

function orderQuestions(rows: GuidedQuestion[], order: Order) {
  const ordered = [...rows];
  if (order === 'random') {
    for (let index = ordered.length - 1; index > 0; index--) {
      const other = Math.floor(Math.random() * (index + 1));
      [ordered[index], ordered[other]] = [ordered[other], ordered[index]];
    }
  } else if (order !== 'listed') {
    const direction = order === 'marks-ascending' ? 1 : -1;
    ordered.sort((a, b) => direction * (a.marks - b.marks));
  }
  return ordered;
}

function PracticeStars({ average }: { average: number | null }) {
  const rating = Math.max(0, Math.min(5, Math.round((average ?? 0) * 2) / 2));
  const label = average == null ? 'Unrated' : `${rating} out of 5 stars`;
  return (
    <span className="practice-stars" role="img" aria-label={label} title={label}>
      {Array.from({ length: 5 }, (_, index) => {
        const fill = Math.max(0, Math.min(1, rating - index));
        return (
          <span className="practice-star" key={index} aria-hidden="true">
            <Star size={16} fill="currentColor" />
            {fill > 0 && <Star size={16} fill="currentColor" className="practice-star-fill"
              style={{ clipPath: `inset(0 ${(1 - fill) * 100}% 0 0)` }} />}
          </span>
        );
      })}
    </span>
  );
}

type QueuedQuestion = Pick<GuidedQuestion, 'releaseId' | 'marks'>;
type PracticeResult = { label: string; paper: string; marks: number; score: number | null; xp: number; stars: number | null; status: string };
type PracticeRun = { setRef: string; queue: QueuedQuestion[]; position: number; deadline: number; results?: PracticeResult[]; topics?: string[] };

function savePracticeRun(sessionRef: string, run: PracticeRun) {
  try {
    sessionStorage.setItem(`akuru-practice-run:${sessionRef}`, JSON.stringify(run));
  } catch {
    // The live countdown still works when browser storage is unavailable.
  }
}

function restorePracticeRun(sessionRef: string, setRef: string): PracticeRun | undefined {
  try {
    const run = JSON.parse(sessionStorage.getItem(`akuru-practice-run:${sessionRef}`) ?? 'null');
    if (run?.setRef === setRef && Number.isFinite(run.deadline) && Array.isArray(run.queue)
      && Number.isInteger(run.position) && run.position >= 0 && run.position < run.queue.length
      && run.queue.every((item: QueuedQuestion) =>
        typeof item?.releaseId === 'string' && Number.isInteger(item?.marks) && item.marks > 0)) return run;
  } catch {
    // An unavailable or invalid browser snapshot does not prevent resuming the question.
  }
}

function PracticeCountdown({ deadline }: { deadline: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const interval = window.setInterval(tick, 1000);
    return () => window.clearInterval(interval);
  }, []);
  const seconds = Math.max(0, Math.ceil((deadline - now) / 1000));
  const time = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;

  return (
    <div className="practice-countdown" data-low={seconds <= 60}>
      <span>Time left</span>
      <strong role="timer" aria-label="Practice time remaining">{time}</strong>
      {seconds === 0 && <span role="status">Time’s up. Answer submission is closed.</span>}
    </div>
  );
}

export function GuidedPractice({ requestedSubject, notify }: { requestedSubject?: string; notify: (message: string) => void }) {
  const queryClient = useQueryClient();
  const [options, setOptions] = useState<TutorSessionOptions>();
  const [session, setSession] = useState<GuidedPracticeSession>();
  const [subjectId, setSubjectId] = useState('');
  const [mode, setMode] = useState<'topic' | 'paper'>('topic');
  const [source, setSource] = useState('');
  const [topicRefs, setTopicRefs] = useState<string[]>([]);
  const [order, setOrder] = useState<Order>('listed');
  const [duration, setDuration] = useState('');
  const [attemptFilter, setAttemptFilter] = useState('all');
  const [ratingFilter, setRatingFilter] = useState('any');
  const [stars, setStars] = useState('3');
  const [catalog, setCatalog] = useState<{ subjectId: string; rows: GuidedQuestion[] }>();
  const [catalogError, setCatalogError] = useState('');
  const [catalogRetry, setCatalogRetry] = useState(0);
  const [value, setValue] = useState<TutorQuestionSet>();
  const [queue, setQueue] = useState<QueuedQuestion[]>([]);
  const [deadline, setDeadline] = useState<number>();
  const [position, setPosition] = useState(0);
  const [guidance, setGuidance] = useState<Record<string, string>>({});
  const [results, setResults] = useState<PracticeResult[]>([]);
  const [runTopics, setRunTopics] = useState<string[]>([]);
  const [finished, setFinished] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const actionLock = useRef(false);
  const progressRef = useRef<HTMLDivElement>(null);
  const activeQuestionRef = value?.status === 'active' ? value.setRef : undefined;
  useEffect(() => {
    if (activeQuestionRef) progressRef.current?.scrollIntoView({ block: 'nearest' });
  }, [activeQuestionRef]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [choices, active] = await Promise.all([getTutorSessionOptions(), getGuidedSession()]);
        if (cancelled) return;
        setOptions(choices);
        setSession(active ?? undefined);
        const requested = choices.subjects.find(item => item.id === requestedSubject)?.id;
        setSubjectId(requested ?? (choices.subjects.length === 1 ? choices.subjects[0].id : ''));
        if (active) {
          const current = await getGuidedQuestionSet(active.sessionRef);
          if (!cancelled && current?.guidedPractice && current.status === 'active') {
            const run = restorePracticeRun(active.sessionRef, current.setRef);
            setDeadline(run?.deadline);
            setQueue(run?.queue ?? []);
            setPosition(run?.position ?? 0);
            setResults(run?.results ?? []);
            setRunTopics(run?.topics ?? current.topicTitles);
            setSubjectId(active.subjectId);
            setValue(current);
          }
        }
      } catch (cause) {
        if (!cancelled) setError(message(cause));
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [requestedSubject]);

  useEffect(() => {
    if (!subjectId) return;
    let cancelled = false;
    getGuidedQuestions(subjectId).then(rows => {
      if (!cancelled) setCatalog({ subjectId, rows });
    }).catch(cause => {
      if (!cancelled) setCatalogError(message(cause));
    });
    return () => { cancelled = true; };
  }, [subjectId, catalogRetry]);

  const subjects = options?.subjects ?? [];
  const subject = subjects.find(item => item.id === subjectId);
  const rows = catalog?.subjectId === subjectId ? catalog.rows : [];
  const papers = [...new Map(rows.map(row => [row.paperId, row.paperTitle]))]
    .sort((a, b) => compareLabels(a[1], b[1]));
  const topics = subject?.topics ?? [];
  const selectedTopics = topics.filter(topic => topicRefs.includes(topic.topicRef));
  const selectedPaper = papers.some(([id]) => id === source) ? source : papers[0]?.[0] ?? '';
  const hasSelection = mode === 'topic' ? selectedTopics.length > 0 : Boolean(selectedPaper);
  const sourceQuestions = rows.filter(row => mode === 'topic'
    ? selectedTopics.some(topic => row.topicRefs.includes(topic.topicRef))
    : row.paperId === selectedPaper);
  const threshold = Number(stars);
  const questions = sourceQuestions.filter(row => {
    if (attemptFilter === 'attempted' && !row.attemptCount) return false;
    if (attemptFilter === 'not-attempted' && row.attemptCount) return false;
    if (ratingFilter === 'any') return true;
    if (row.averageStars == null) return false;
    return ratingFilter === 'below' ? row.averageStars < threshold : row.averageStars > threshold;
  }).sort(compareQuestions);
  const availableMarks = questions.reduce((total, question) => total + question.marks, 0);
  const bands = practiceDurationBands(subjectId, availableMarks);
  const durationChoice = bands.find(band => String(band.maximum) === duration) ?? bands[0];
  const queueMarks = queue.reduce((total, question) => total + question.marks, 0);
  const active = value?.status === 'active';

  async function run(operation: () => Promise<void>) {
    if (actionLock.current) return false;
    actionLock.current = true;
    setBusy(true);
    setError('');
    try {
      await operation();
      return true;
    } catch (cause) {
      setError(message(cause));
      return false;
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }

  function begin(ordered: QueuedQuestion[], index = 0, minutes?: number) {
    return run(async () => {
      if (!ordered[index]) return;
      const current = await startGuidedSession(subjectId, crypto.randomUUID());
      setSession(current);
      const started = await startGuidedQuestion(current.sessionRef, ordered[index].releaseId, crypto.randomUUID());
      const runQueue = ordered.map(({ releaseId, marks }) => ({ releaseId, marks }));
      const runDeadline = index > 0 && deadline !== undefined ? deadline
        : Date.now() + (minutes ?? runQueue.reduce((total, item) => total + item.marks, 0)) * 60_000;
      const topics = index > 0 ? runTopics : mode === 'topic' ? selectedTopics.map(topic => topic.title) : [];
      const priorResults = index > 0 ? results : [];
      savePracticeRun(current.sessionRef, { setRef: started.setRef, queue: runQueue, position: index, deadline: runDeadline, topics, results: priorResults });
      setRunTopics(topics);
      setResults(priorResults);
      setFinished(false);
      setDeadline(runDeadline);
      setQueue(runQueue);
      setPosition(index);
      setGuidance({});
      setValue(started);
    });
  }

  function startSelection() {
    const ordered = orderQuestions(questions, mode === 'topic' ? order : 'listed');
    const selected = durationChoice ? fitPracticeDuration(ordered, durationChoice.maximum) : ordered;
    if (!selected.length) {
      setError('No whole question fits this duration. Choose a longer range or open an individual question.');
      return;
    }
    void begin(selected, 0, durationChoice?.maximum);
  }

  function send(text: string, file?: File) {
    return run(async () => {
      if (!session || !value) return;
      if ((file || text.startsWith('My answer:')) && deadline !== undefined && Date.now() >= deadline) {
        throw new Error('Time’s up. Answer submission is closed.');
      }
      const advance = text === 'Next question' || text === 'Skip question';
      const nextItem = queue[position + 1];
      const response = file
        ? await submitGuidedWorking(session.sessionRef, value.setRef, text.replace(/^My answer:\s*/i, ''), file)
        : await sendGuidedAction(session.sessionRef, value.setRef, text, text === 'Next question' && !nextItem);
      let updated = response.practiceSet;
      if (text.startsWith('My answer:') && updated?.answer == null) {
        throw new Error(response.content || 'Your answer could not be saved. Try again.');
      }
      const feedback = updated?.feedback;
      if (value.feedback?.score == null && feedback?.score != null && feedback.score === feedback.maximum) {
        notify('Well done! You earned full marks');
      }
      if (updated?.reward) {
        setCatalogRetry(count => count + 1);
        void queryClient.invalidateQueries({ queryKey: queryKeys.auth.state });
      }
      if (text === 'Give me a hint' || text === 'Explain the method') {
        const label = text === 'Give me a hint' ? 'Hint' : 'Method';
        setGuidance(previous => ({ ...previous, [label]: response.content }));
      }
      if (text === 'Skip question' && updated?.itemStatus === 'skipped') {
        setValue(updated);
        updated = (await sendGuidedAction(session.sessionRef, value.setRef, 'Next question', !nextItem)).practiceSet;
      }
      if (advance && updated?.status === 'completed') {
        const question = value.question;
        const collected = [...results];
        if (question) collected[position] = {
          label: question.label, paper: question.sourceLabel, marks: question.marks,
          score: value.feedback?.score ?? null, xp: value.reward?.xp ?? 0, stars: value.reward?.stars ?? null,
          status: text === 'Skip question' || value.itemStatus === 'skipped' ? 'Skipped'
            : value.itemStatus === 'revealed' ? 'Answer revealed' : 'Answered',
        };
        setResults(collected);
        if (nextItem) {
          try {
            const next = await startGuidedQuestion(session.sessionRef, nextItem.releaseId, crypto.randomUUID());
            if (deadline !== undefined) savePracticeRun(session.sessionRef, {
              setRef: next.setRef, queue, position: position + 1, deadline, results: collected, topics: runTopics,
            });
            setPosition(position + 1);
            setGuidance({});
            setValue(next);
          } catch (cause) {
            setValue(updated);
            throw cause;
          }
        } else {
          setValue(updated);
          setFinished(true);
        }
      } else if (updated) {
        setValue(updated);
      } else if (response.content && text !== 'Give me a hint' && text !== 'Explain the method') {
        setError(response.content);
      }

    });
  }

  return <div className="guided-practice-workspace">
    {active && <details className="panel guided-active-context">
      <summary>Guided Tutor · {subject?.name ?? subjectId}</summary>
      <dl>
        <div><dt>Practice by</dt><dd>{runTopics.length ? 'Topics' : 'Past paper'}</dd></div>
        {runTopics.length > 0 && <div><dt>Selected topics</dt><dd>{runTopics.join(' · ')}</dd></div>}
        {value?.question && <div><dt>Source</dt><dd>{value.question.sourceLabel}</dd></div>}
      </dl>
    </details>}
    {!active && !finished && <section className="panel guided-practice-card" aria-labelledby="guided-practice-title">
      <header>
        <h2 id="guided-practice-title">Guided Tutor</h2>
        <p>Work through released past-paper questions with AI hints, methods and feedback on your answers.</p>
      </header>
      {options && subjects.length === 0 && <p>No subjects are currently available for Tutor practice.</p>}
      {subjects.length > 0 && <div className="practice-selectors">
        <Picker label="Subject" value={subjectId} placeholder="Choose a subject" disabled={busy || active}
          options={subjects.map(item => ({ value: item.id, label: item.name }))}
          onChange={id => { setSubjectId(id); setSource(''); setTopicRefs([]); setDuration(''); setCatalogError(''); }} />
        <Picker label="Practise by" value={mode} disabled={busy || active}
          options={[{ value: 'topic', label: 'Topic' }, { value: 'paper', label: 'Past paper' }]}
          onChange={next => { setMode(next === 'paper' ? 'paper' : 'topic'); setSource(''); setDuration(''); }} />
        {mode === 'topic' ? (
          <div className="picker">
            <label htmlFor="practice-topics">Topics</label>
            <Select multiple value={selectedTopics.map(topic => topic.topicRef)}
              disabled={busy || active || !topics.length}
              onValueChange={(refs) => setTopicRefs(refs)}>
              <SelectTrigger id="practice-topics">
                <SelectValue>
                  {selectedTopics.length === 1 ? selectedTopics[0].title
                    : selectedTopics.length > 1 ? `${selectedTopics.length} topics selected`
                    : subjectId ? 'Choose topics' : 'Choose a subject first'}
                </SelectValue>
              </SelectTrigger>
              <SelectContent alignItemWithTrigger={false}>
                {topics.map(topic => <SelectItem key={topic.topicRef} value={topic.topicRef} showIndicator={false}>
                  <span className="practice-topic-checkbox" aria-hidden="true">
                    {topicRefs.includes(topic.topicRef) && <Check className="size-3" />}
                  </span>
                  {topic.title}
                </SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        ) : (
          <Picker label="Past paper" value={selectedPaper}
            disabled={busy || active || !papers.length}
            placeholder={!subjectId ? 'Choose a subject first' : catalog?.subjectId === subjectId ? 'No options available' : 'Loading…'}
            options={papers.map(([id, title]) => ({ value: id, label: title }))}
            onChange={setSource} />
        )}
      </div>}
      {error && <div role="alert" className="error">{error}</div>}
    </section>}

    {active && value && <>
      <div className="practice-session-progress" ref={progressRef}>
        {queue.length > 0 && <output className="practice-result-count">Question {position + 1} of {queue.length} · {queueMarks} marks</output>}
        {deadline !== undefined && <PracticeCountdown key={deadline} deadline={deadline} />}
      </div>
      <TutorQuestionSetCard key={value.setRef} value={value} busy={busy} send={send}
        nextLabel={queue[position + 1] ? 'Next question' : 'Complete practice'}
        help={Object.keys(guidance).length > 0 && <div className="guided-help-output" aria-live="polite">
          {Object.entries(guidance).map(([label, content]) => <details key={label} open className="guided-feedback-detail">
            <summary>{label}</summary><TutorMessageContent content={content.replace(/^\*\*[^*]+\*\*\s*/, '')} />
          </details>)}
        </div>}
        answerDeadline={deadline}
        allowWorkingUpload
        workingUrl={session && `/api/v1/${guidedSessionPath(session.sessionRef)}/question-set/${value.setRef}/working`} />
    </>}

    {error && (active || finished) && <div role="alert" className="error">{error}</div>}
    {finished && <section className="panel guided-practice-card" aria-labelledby="guided-summary-title">
      <div className="practice-question-heading">
        <h2 id="guided-summary-title">Practice summary</h2>
        <Button variant="outline" onClick={() => { setFinished(false); setValue(undefined); setQueue([]); }}>
          Choose more questions
        </Button>
      </div>
      <p>{results.length} questions · {results.reduce((sum, item) => sum + (item.score ?? 0), 0)} / {results.reduce((sum, item) => sum + item.marks, 0)} marks earned · {results.reduce((sum, item) => sum + item.xp, 0)} XP</p>
      <div className="practice-question-table-wrap">
        <table className="admin-table practice-question-table" aria-label="Practice results">
          <thead><tr><th>Question</th><th>Result</th><th>AI score</th><th>XP</th><th>Stars</th></tr></thead>
          <tbody>{results.map((item, index) => <tr key={index}>
            <th scope="row">{item.paper} · {item.label}</th><td>{item.status}</td>
            <td>{item.score == null ? `— / ${item.marks}` : `${item.score} / ${item.marks}`}</td>
            <td>{item.xp}</td><td><PracticeStars average={item.stars} /></td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>}
    {!active && !finished && Boolean(subjectId || value?.status === 'completed') && (
      <section className="panel guided-practice-card" aria-labelledby="guided-practice-questions">
        <header className="practice-question-heading">
          <h3 id="guided-practice-questions">Released questions</h3>
          {hasSelection && catalog?.subjectId === subjectId && (
            <output className="practice-result-count">
              {questions.length} of {sourceQuestions.length} questions and subparts · {availableMarks} marks
            </output>
          )}
        </header>
      {value?.status === 'completed' && queue.length > 0 && position + 1 === queue.length &&
        <output>You’ve reached the end of this selection.</output>}
      {value?.status === 'completed' && queue[position + 1] &&
        <Button disabled={busy} onClick={() => void begin(queue, position + 1)}>Retry opening next question</Button>}
      {catalogError ? <div role="alert" className="error">{catalogError}{' '}
        <Button variant="outline" onClick={() => { setCatalogError(''); setCatalogRetry(count => count + 1); }}>Retry</Button>
      </div> : subjectId && catalog?.subjectId !== subjectId && <output>Loading released questions…</output>}
      {!catalogError && catalog?.subjectId === subjectId && !hasSelection && (
        <p>{(mode === 'topic' ? topics.length : papers.length) ? (mode === 'topic' ? 'Choose one or more topics to see their questions.' : 'Choose a past paper to see its questions.') : 'No released questions are available for this selection.'}</p>
      )}
      {sourceQuestions.length > 0 && <div className="practice-selectors practice-question-filters">
        <Picker label="Attempt status" value={attemptFilter} onChange={setAttemptFilter}
          options={[{ value: 'all', label: 'All questions' }, { value: 'attempted', label: 'Attempted' },
            { value: 'not-attempted', label: 'Not attempted' }]} />
        <Picker label="Average rating" value={ratingFilter} onChange={setRatingFilter}
          options={[{ value: 'any', label: 'Any rating' }, { value: 'below', label: 'Below' }, { value: 'above', label: 'Above' }]} />
        {ratingFilter !== 'any' && <Picker label="Star threshold" value={stars} onChange={setStars}
          options={Array.from({ length: 11 }, (_, i) => ({ value: String(i / 2), label: `${i / 2} stars` }))} />}
      </div>}
      {sourceQuestions.length > 0 && !questions.length && <p>No questions match your filters.</p>}
      {questions.length > 0 && <>
        <div className="practice-start-controls">
          {mode === 'topic' && <Picker label="Question order" value={order} disabled={busy}
            options={[
              { value: 'listed', label: 'Listed order' },
              { value: 'random', label: 'Random' },
              { value: 'marks-ascending', label: 'Marks, lowest first' },
              { value: 'marks-descending', label: 'Marks, highest first' },
            ]}
            onChange={next => setOrder(next as Order)} />}
          {durationChoice && <Picker label="Practice duration" value={String(durationChoice.maximum)}
            disabled={busy}
            options={bands.map(({ minimum, maximum }) => ({
              value: String(maximum), label: `${minimum}–${maximum} minutes`,
            }))}
            onChange={setDuration} />}
          <Button disabled={busy} onClick={startSelection}>
            {mode === 'paper' ? 'Start past paper' : 'Start topic practice'}
          </Button>
        </div>
        {durationChoice && <p className="source-note">
          AKURU estimates one minute per mark and keeps the set within the selected upper limit.
        </p>}
        <div className="practice-question-table-wrap">
          <table className="admin-table practice-question-table" aria-label="Released practice questions">
            <thead><tr><th scope="col">Question</th>{mode === 'topic' && <th scope="col">Past paper</th>}<th scope="col">Marks</th><th scope="col">Attempts</th><th scope="col">Average stars</th><th scope="col">Practise</th></tr></thead>
            <tbody>{questions.map((item) => <tr key={item.releaseId}>
              <th scope="row">{item.questionLabel}</th>
              {mode === 'topic' && <td>{item.paperTitle}</td>}
              <td>{item.marks}</td>
              <td>{item.attemptCount || 0}</td>
              <td><PracticeStars average={item.averageStars} /></td>
              <td><Button size="sm" variant="outline" disabled={busy} aria-label={`Open ${item.paperTitle} ${item.questionLabel}`}
                onClick={() => void begin([item])}>Open question</Button></td>
            </tr>)}</tbody>
          </table>
        </div>
      </>}
      </section>
    )}
  </div>;
}
