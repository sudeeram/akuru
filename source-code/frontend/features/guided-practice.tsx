import { api } from '@/api';
import { useEffect, useRef, useState } from 'react';
import { Check, Star } from 'lucide-react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@/lib/query-keys';
import { practiceDurationBands } from '@/lib/practice-duration';
import {
  getGuidedPapers, getGuidedQuestionPage, getGuidedQueue, getGuidedQuestionSet, getGuidedSession, getTutorSessionOptions,
  guidedSessionPath, sendGuidedAction, startGuidedQuestion, startGuidedSession, submitGuidedWorking,
  type GuidedPracticeSession, type GuidedQuestion,
} from '@/api/tutoring/tutor.api';
import type { TutorQuestionSet, TutorSessionOptions } from '@/api/tutoring/tutor.types';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { TutorMessageContent } from './tutor-chat-elements';
import { Picker } from './shared';
import { PracticeTutorDrawer } from './practice-tutor-drawer';
import { PracticeFeedbackControl, usePracticeFeedbackAccess } from './practice-feedback';
import { TutorQuestionSetCard } from './tutor-question-set-card';

const allTopicsOption = '__all_practice_topics__';

type Order = 'listed' | 'random' | 'marks-ascending' | 'marks-descending';
const message = (error: unknown) => error instanceof Error ? error.message : 'Guided practice could not complete that request.';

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
type PracticeResult = { setRef?: string; label: string; paper: string; marks: number; score: number | null; xp: number; stars: number | null; status: string };
type PracticeRun = { setRef: string; queue: QueuedQuestion[]; position: number; deadline: number; pausedRemaining?: number; resumeOnAction?: boolean; results?: PracticeResult[]; topics?: string[] };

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
    if (run?.setRef === setRef && Number.isFinite(run.deadline)
      && (run.pausedRemaining === undefined || Number.isFinite(run.pausedRemaining) && run.pausedRemaining > 0)
      && Array.isArray(run.queue)
      && Number.isInteger(run.position) && run.position >= 0 && run.position < run.queue.length
      && run.queue.every((item: QueuedQuestion) =>
        typeof item?.releaseId === 'string' && Number.isInteger(item?.marks) && item.marks > 0)) return run;
  } catch {
    // An unavailable or invalid browser snapshot does not prevent resuming the question.
  }
}

function PracticeCountdown({ deadline, pausedRemaining, busy, toggle }: {
  deadline: number; pausedRemaining?: number; busy: boolean; toggle: () => void;
}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (pausedRemaining !== undefined) return;
    const tick = () => setNow(Date.now());
    const interval = window.setInterval(tick, 1000);
    return () => window.clearInterval(interval);
  }, [pausedRemaining]);
  const seconds = Math.max(0, Math.ceil((pausedRemaining ?? deadline - now) / 1000));
  const time = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;

  return (
    <div className="practice-countdown" data-low={seconds <= 60}>
      <span>{pausedRemaining === undefined ? 'Time left' : 'Timer paused'}</span>
      <strong role="timer" aria-label="Practice time remaining">{time}</strong>
      {seconds > 0 && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={toggle}>
        {pausedRemaining === undefined ? 'Pause timer' : 'Resume timer'}
      </Button>}
      {seconds === 0 && <span role="status">Time’s up. Answer submission is closed.</span>}
    </div>
  );
}

export function GuidedPractice({ actorRef, requestedSubject, notify }: { actorRef: string; requestedSubject?: string; notify: (message: string) => void }) {
  const queryClient = useQueryClient();
  const canReport = usePracticeFeedbackAccess(actorRef);
  const [options, setOptions] = useState<TutorSessionOptions>();
  const [session, setSession] = useState<GuidedPracticeSession>();
  const [subjectId, setSubjectId] = useState('');
  const [mode, setMode] = useState<'topic' | 'paper'>('topic');
  const [source, setSource] = useState('');
  const [topicRefs, setTopicRefs] = useState<string[]>([]);
  const [order, setOrder] = useState<Order>('random');
  const [duration, setDuration] = useState('');
  const [attemptFilter, setAttemptFilter] = useState('all');
  const [ratingFilter, setRatingFilter] = useState('any');
  const [stars, setStars] = useState('3');
  const [pagePosition, setPagePosition] = useState({ selection: '', page: 1 });
  const [starting, setStarting] = useState(false);
  const [value, setValue] = useState<TutorQuestionSet>();
  const [queue, setQueue] = useState<QueuedQuestion[]>([]);
  const [deadline, setDeadline] = useState<number>();
  const [pausedRemaining, setPausedRemaining] = useState<number>();
  const [resumeOnAction, setResumeOnAction] = useState(false);
  const [position, setPosition] = useState(0);
  const [reviewIndex, setReviewIndex] = useState<number>();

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
            setPausedRemaining(run?.pausedRemaining);
            setResumeOnAction(run?.resumeOnAction === true);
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

  const subjects = options?.subjects ?? [];
  const subject = subjects.find(item => item.id === subjectId);
  const topics = subject?.topics ?? [];
  const selectedTopics = topics.filter(topic => topicRefs.includes(topic.topicRef));
  const active = value?.status === 'active';
  const papersQuery = useQuery({
    queryKey: ['guided-practice-papers', subjectId],
    queryFn: () => getGuidedPapers(subjectId),
    enabled: Boolean(subjectId && mode === 'paper' && !active && !finished),
    staleTime: 60_000,
  });
  const papers = papersQuery.data ?? [];
  const selectedPaper = papers.some(paper => paper.id === source) ? source : '';
  const hasSelection = mode === 'topic' ? selectedTopics.length > 0 : Boolean(selectedPaper);
  const params = new URLSearchParams({ subjectId, attempt: attemptFilter, rating: ratingFilter, stars,
    order: mode === 'topic' && order !== 'random' ? order : 'listed' });
  if (mode === 'topic') for (const topic of selectedTopics) params.append('topicRef', topic.topicRef);
  else if (selectedPaper) params.set('paperId', selectedPaper);
  const selectionKey = params.toString();
  const page = pagePosition.selection === selectionKey ? pagePosition.page : 1;
  params.set('page', String(page));
  const catalog = useQuery({
    queryKey: ['guided-practice-selection', selectionKey, page],
    queryFn: () => getGuidedQuestionPage(params),
    enabled: Boolean(subjectId && hasSelection && !active && !finished && !starting),
  });
  const questions = catalog.data?.rows ?? [];
  const matchingCount = catalog.data?.matchingCount ?? 0;
  const availableMarks = catalog.data?.matchingMarks ?? 0;
  const pageCount = Math.max(1, Math.ceil(matchingCount / (catalog.data?.pageSize ?? 25)));
  const bands = practiceDurationBands(subjectId, availableMarks);
  const durationChoice = bands.find(band => String(band.maximum) === duration) ?? bands[0];
  const queueMarks = queue.reduce((total, question) => total + question.marks, 0);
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

  async function openQueue(ordered: QueuedQuestion[], index = 0, minutes?: number) {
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
      setPausedRemaining(undefined);
      setResumeOnAction(false);
      setQueue(runQueue);
      setPosition(index);
      setReviewIndex(undefined);
      setGuidance({});
      setValue(started);
  }

  function startWith(operation: () => Promise<void>) {
    return run(async () => {
      setStarting(true);
      try {
        await operation();
      } finally {
        setStarting(false);
      }
    });
  }

  function begin(ordered: QueuedQuestion[], index = 0, minutes?: number) {
    return startWith(() => openQueue(ordered, index, minutes));
  }

  function startSelection() {
    void startWith(async () => {
      const { queue } = await getGuidedQueue(params, durationChoice?.maximum ?? availableMarks,
        mode === 'topic' ? order : 'listed');
      if (!queue.length) throw new Error('No whole question fits this duration. Choose a longer range or open an individual question.');
      await openQueue(queue, 0, durationChoice?.maximum);
    });
  }

  const reviewing = reviewIndex !== undefined && reviewIndex < position;
  const displayedPosition = reviewing ? reviewIndex : position;
  const previousRef = reviewing ? results[reviewIndex]?.setRef : undefined;
  const previous = useQuery({
    queryKey: ['guided-question-review', session?.sessionRef, previousRef],
    enabled: Boolean(session?.sessionRef && previousRef),
    queryFn: () => api<TutorQuestionSet>(`${guidedSessionPath(session!.sessionRef)}/question-set/${previousRef}/review`),
  });

  function feedbackSaved(xp: number) {
    if (xp) void queryClient.invalidateQueries({ queryKey: ['student-wallet'] });
    notify(xp ? `Thanks for your feedback! +${xp} XP` : 'Thanks for your feedback!');
  }

  function updateTimer(pause: boolean, automatic = false) {
    if (!session || !value || deadline === undefined) return deadline;
    const now = Date.now();
    const remaining = pausedRemaining ?? deadline - now;
    if (remaining <= 0 || pause && pausedRemaining !== undefined) return deadline;
    const nextPaused = pause ? remaining : undefined;
    const nextDeadline = pause ? deadline : now + remaining;
    savePracticeRun(session.sessionRef, {
      setRef: value.setRef, queue, position, deadline: nextDeadline,
      pausedRemaining: nextPaused, resumeOnAction: pause && automatic, results, topics: runTopics,
    });
    setPausedRemaining(nextPaused);
    setResumeOnAction(pause && automatic);
    setDeadline(nextDeadline);
    return nextDeadline;
  }

  function resumeFromInput() {
    if (pausedRemaining !== undefined && resumeOnAction && !actionLock.current) updateTimer(false);
  }

  function send(text: string, file?: File) {
    return run(async () => {
      if (!session || !value) return;
      let currentDeadline = deadline;
      if (pausedRemaining !== undefined && text !== 'Stop practice') {
        if (!resumeOnAction) throw new Error('Resume the timer to continue Practice.');
        currentDeadline = updateTimer(false);
      }
      if ((file || text.startsWith('My answer:')) && currentDeadline !== undefined && Date.now() >= currentDeadline) {
        throw new Error('Time’s up. Answer submission is closed.');
      }
      const advance = text === 'Next question' || text === 'Skip question';
      const nextItem = queue[position + 1];
      const response = file
        ? await submitGuidedWorking(session.sessionRef, value.setRef, text.replace(/^My answer:\s*/i, ''), file)
        : await sendGuidedAction(session.sessionRef, value.setRef, text, text === 'Next question' && !nextItem);
      let updated = response.practiceSet;
      if (text === 'Show answer' && updated?.itemStatus !== 'revealed') {
        throw new Error(response.content || 'The answer is being prepared. Try again shortly.');
      }
      if (text.startsWith('My answer:') && updated?.answer == null) {
        throw new Error(response.content || 'Your answer could not be saved. Try again.');
      }
      const feedback = updated?.feedback;
      if (value.feedback?.score == null && feedback?.score != null && feedback.score === feedback.maximum) {
        notify('Well done! You earned full marks');
      }
      if (updated?.reward) {
        void queryClient.invalidateQueries({ queryKey: ['guided-practice-selection'], refetchType: 'none' });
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
          setRef: value.setRef, label: question.label, paper: question.sourceLabel, marks: question.marks,
          score: value.feedback?.score ?? null, xp: value.reward?.xp ?? 0, stars: value.reward?.stars ?? null,
          status: text === 'Skip question' || value.itemStatus === 'skipped' ? 'Skipped'
            : value.itemStatus === 'revealed' ? 'Answer revealed' : 'Answered',
        };
        setResults(collected);
        if (nextItem) {
          try {
            const next = await startGuidedQuestion(session.sessionRef, nextItem.releaseId, crypto.randomUUID());
            if (currentDeadline !== undefined) savePracticeRun(session.sessionRef, {
              setRef: next.setRef, queue, position: position + 1, deadline: currentDeadline, results: collected, topics: runTopics,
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
    {!active && !finished && !starting && <section className="panel guided-practice-card" aria-labelledby="guided-practice-title">
      <header>
        <h2 id="guided-practice-title">Guided Tutor</h2>
        <p>Work through released past-paper questions with AI hints, methods and feedback on your answers.</p>
      </header>
      {options && subjects.length === 0 && <p>No subjects are currently available for Tutor practice.</p>}
      {subjects.length > 0 && <div className="practice-selectors">
        <Picker label="Subject" value={subjectId} placeholder="Choose a subject" disabled={busy || active}
          options={subjects.map(item => ({ value: item.id, label: item.name }))}
          onChange={id => { setSubjectId(id); setSource(''); setTopicRefs([]); setDuration(''); }} />
        <Picker label="Practise by" value={mode} disabled={busy || active}
          options={[{ value: 'topic', label: 'Topic' }, { value: 'paper', label: 'Past paper' }]}
          onChange={next => { setMode(next === 'paper' ? 'paper' : 'topic'); setSource(''); setDuration(''); }} />
        {mode === 'topic' ? (
          <div className="picker">
            <label htmlFor="practice-topics">Topics</label>
            <Select multiple value={[
              ...(topics.length > 0 && selectedTopics.length === topics.length ? [allTopicsOption] : []),
              ...selectedTopics.map(topic => topic.topicRef),
            ]}
              disabled={busy || active || !topics.length}
              onValueChange={refs => {
                const allSelected = topics.length > 0 && selectedTopics.length === topics.length;
                if (refs.includes(allTopicsOption) !== allSelected) {
                  setTopicRefs(allSelected ? [] : topics.map(topic => topic.topicRef));
                } else {
                  setTopicRefs(refs.filter(ref => ref !== allTopicsOption));
                }
              }}>
              <SelectTrigger id="practice-topics">
                <SelectValue>
                  {selectedTopics.length === 1 ? selectedTopics[0].title
                    : selectedTopics.length > 1 ? `${selectedTopics.length} topics selected`
                    : subjectId ? 'Choose topics' : 'Choose a subject first'}
                </SelectValue>
              </SelectTrigger>
              <SelectContent alignItemWithTrigger={false}>
                <SelectItem value={allTopicsOption} showIndicator={false} className="border-b border-border font-semibold">
                  <span className="practice-topic-checkbox" aria-hidden="true">
                    {topics.length > 0 && selectedTopics.length === topics.length && <Check className="size-3" />}
                  </span>
                  Select All Topics
                </SelectItem>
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
            placeholder={!subjectId ? 'Choose a subject first' : papersQuery.isPending ? 'Loading papers…' : papers.length ? 'Choose a past paper' : 'No papers available'}
            options={papers.map(({ id, title }) => ({ value: id, label: title }))}
            onChange={setSource} />
        )}
      </div>}
      {error && <div role="alert" className="error">{error}</div>}
    </section>}

    {starting && (
      <section className="grid min-h-[55svh] place-items-center px-4" aria-busy="true">
        <div role="status" className="grid w-full max-w-sm justify-items-center gap-3 rounded-xl border border-border bg-card px-6 py-5 text-center shadow-sm">
          <strong id="practice-starting-label" className="text-base font-semibold text-foreground">
            Loading your Practice session…
          </strong>
          <div role="progressbar" aria-labelledby="practice-starting-label"
            className="relative h-2 w-full overflow-hidden rounded-full bg-primary/15">
            <span aria-hidden="true"
              className="absolute inset-y-0 left-0 w-1/3 rounded-full bg-primary motion-safe:animate-[practice-loading_1.15s_ease-in-out_infinite_alternate]" />
          </div>
        </div>
      </section>
    )}
    {active && value && <>
      <div className="practice-session-progress" ref={progressRef}>
        {queue.length > 0 && <output className="practice-result-count">Question {displayedPosition + 1} of {queue.length} · {queueMarks} marks</output>}
        {deadline !== undefined && <PracticeCountdown key={deadline} deadline={deadline} pausedRemaining={pausedRemaining} busy={busy} toggle={() => updateTimer(pausedRemaining === undefined)} />}
        {!reviewing && value.question && <PracticeTutorDrawer key={value.setRef} setRef={value.setRef} busy={busy}
          onOpen={() => updateTimer(true, true)} />}
      </div>
      {queue.length > 1 && <nav aria-label="Practice question navigation" className="my-2 flex flex-wrap items-center justify-between gap-2">
        <Button type="button" variant="outline" disabled={busy || displayedPosition === 0 || !results[displayedPosition - 1]?.setRef}
          onClick={() => setReviewIndex(displayedPosition - 1)}>Previous Question</Button>
        <Button type="button" variant="outline" disabled={busy || (!reviewing &&
          (!queue[position + 1] || !['feedback', 'revealed', 'skipped'].includes(value.itemStatus)))}
          onClick={() => {
            if (reviewing) {
              const next = displayedPosition + 1;
              setReviewIndex(next < position ? next : undefined);
            } else void send('Next question');
          }}>Next Question</Button>
      </nav>}
      {reviewing && <>
        {previous.isPending && <output>Loading previous question…</output>}
        {previous.error && <p role="alert">{message(previous.error)}</p>}
        {previous.data && <TutorQuestionSetCard key={previous.data.setRef} value={previous.data}
          busy={false} send={send} reviewing
          workingUrl={session && `/api/v1/${guidedSessionPath(session.sessionRef)}/question-set/${previous.data.setRef}/working`} />}
        {canReport && previousRef && <PracticeFeedbackControl key={previousRef} setRef={previousRef} saved={feedbackSaved} />}
      </>}
      <div hidden={reviewing}>
      <TutorQuestionSetCard key={value.setRef} value={value} busy={busy} send={send}
        nextLabel={queue[position + 1] ? 'Next question' : 'Complete practice'}
        help={Object.keys(guidance).length > 0 && <div className="guided-help-output" aria-live="polite">
          {Object.entries(guidance).map(([label, content]) => <details key={label} open className="guided-feedback-detail">
            <summary>{label}</summary><TutorMessageContent content={content.replace(/^\*\*[^*]+\*\*\s*/, '')} />
          </details>)}
        </div>}
        paused={pausedRemaining !== undefined && !resumeOnAction}
        onAnswerChange={resumeFromInput}
        answerDeadline={pausedRemaining === undefined ? deadline : undefined}
        allowWorkingUpload
        workingUrl={session && `/api/v1/${guidedSessionPath(session.sessionRef)}/question-set/${value.setRef}/working`} />
      {canReport && value.question && <PracticeFeedbackControl key={value.setRef} setRef={value.setRef} saved={feedbackSaved} />}
      </div>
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
          <thead><tr><th>Question</th><th>Result</th><th>AI score</th><th>XP</th><th>Stars</th>{canReport && <th>Feedback</th>}</tr></thead>
          <tbody>{results.map((item, index) => <tr key={index}>
            <th scope="row">{item.paper} · {item.label}</th><td>{item.status}</td>
            <td>{item.score == null ? `— / ${item.marks}` : `${item.score} / ${item.marks}`}</td>
            <td>{item.xp}</td><td><PracticeStars average={item.stars} /></td>
            {canReport && <td>{item.setRef && <PracticeFeedbackControl setRef={item.setRef} saved={feedbackSaved} />}</td>}
          </tr>)}</tbody>
        </table>
      </div>
    </section>}
    {!active && !finished && !starting && Boolean(subjectId || value?.status === 'completed') && (
      <section className="panel guided-practice-card" aria-labelledby="guided-practice-questions">
        <header className="practice-question-heading">
          <h3 id="guided-practice-questions">Released questions</h3>
          {hasSelection && catalog.data && (
            <output className="practice-result-count">
              {matchingCount} of {catalog.data.availableCount} questions and subparts · {availableMarks} marks
            </output>
          )}
        </header>
      {value?.status === 'completed' && queue.length > 0 && position + 1 === queue.length &&
        <output>You’ve reached the end of this selection.</output>}
      {value?.status === 'completed' && queue[position + 1] &&
        <Button disabled={busy} onClick={() => void begin(queue, position + 1)}>Retry opening next question</Button>}
      {catalog.isError ? <div role="alert" className="error">{message(catalog.error)}{' '}
        <Button variant="outline" onClick={() => void catalog.refetch()}>Retry</Button>
      </div> : hasSelection && catalog.isPending && <output>Loading released questions…</output>}
      {mode === 'paper' && papersQuery.isError && <div role="alert" className="error">{message(papersQuery.error)}{' '}
        <Button variant="outline" onClick={() => void papersQuery.refetch()}>Retry papers</Button>
      </div>}
      {!hasSelection && <p>{mode === 'topic' ? 'Choose one or more topics to see their questions.' : 'Choose a past paper to see its questions.'}</p>}
      {hasSelection && <div className="practice-selectors practice-question-filters">
        <Picker label="Attempt status" value={attemptFilter} onChange={setAttemptFilter}
          options={[{ value: 'all', label: 'All questions' }, { value: 'attempted', label: 'Attempted' },
            { value: 'not-attempted', label: 'Not attempted' }]} />
        <Picker label="Average rating" value={ratingFilter} onChange={setRatingFilter}
          options={[{ value: 'any', label: 'Any rating' }, { value: 'below', label: 'Below' }, { value: 'above', label: 'Above' }]} />
        {ratingFilter !== 'any' && <Picker label="Star threshold" value={stars} onChange={setStars}
          options={Array.from({ length: 11 }, (_, i) => ({ value: String(i / 2), label: `${i / 2} stars` }))} />}
      </div>}
      {catalog.data && matchingCount === 0 && <p>No released questions match your selection and filters.</p>}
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
        {pageCount > 1 && <nav className="table-pagination" aria-label="Practice question pages">
          <Button variant="outline" disabled={busy || page <= 1}
            onClick={() => setPagePosition({ selection: selectionKey, page: page - 1 })}>Previous</Button>
          <span>Page {page} of {pageCount}</span>
          <Button variant="outline" disabled={busy || page >= pageCount}
            onClick={() => setPagePosition({ selection: selectionKey, page: page + 1 })}>Next</Button>
        </nav>}
      </>}
      </section>
    )}
  </div>;
}
