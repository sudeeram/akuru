import { useEffect, useRef, useState } from 'react';
import { Link } from '@tanstack/react-router';
import {
  addTutorAgentTurn, getGuidedQuestions, getTutorQuestionSet, getTutorSessionOptions,
  getTutorSessions, startGuidedQuestion, startTutorSession, submitGuidedWorking, type GuidedQuestion,
} from '@/api/tutoring/tutor.api';
import type { TutorQuestionSet, TutorSession, TutorSessionOptions } from '@/api/tutoring/tutor.types';
import { Button } from '@/components/ui/button';
import { TutorMessageContent } from './tutor-chat-elements';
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

export function GuidedPractice() {
  const [options, setOptions] = useState<TutorSessionOptions>();
  const [session, setSession] = useState<TutorSession>();
  const [subjectId, setSubjectId] = useState('');
  const [mode, setMode] = useState<'topic' | 'paper'>('topic');
  const [source, setSource] = useState('');
  const [order, setOrder] = useState<Order>('listed');
  const [catalog, setCatalog] = useState<{ subjectId: string; rows: GuidedQuestion[] }>();
  const [catalogError, setCatalogError] = useState('');
  const [catalogRetry, setCatalogRetry] = useState(0);
  const [value, setValue] = useState<TutorQuestionSet>();
  const [queue, setQueue] = useState<GuidedQuestion[]>([]);
  const [position, setPosition] = useState(0);
  const [guidance, setGuidance] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const actionLock = useRef(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [choices, history] = await Promise.all([getTutorSessionOptions(), getTutorSessions()]);
        const active = history.sessions.find(item => item.status === 'active');
        if (cancelled) return;
        setOptions(choices);
        setSession(active);
        setSubjectId(choices.subjects.find(item => item.id === active?.subjectId)?.id ?? choices.subjects[0]?.id ?? '');
        if (active?.chatScope === 'subject') {
          const current = await getTutorQuestionSet(active.sessionRef);
          if (!cancelled && current?.guidedPractice && current.status === 'active') setValue(current);
        }
      } catch (cause) {
        if (!cancelled) setError(message(cause));
      }
    }
    void load();
    return () => { cancelled = true; };
  }, []);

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
  const choices = mode === 'topic'
    ? (subject?.topics ?? []).map(item => [item.topicRef, item.title])
    : papers;
  const selected = choices.some(([id]) => id === source) ? source : choices[0]?.[0] ?? '';
  const questions = rows.filter(row => mode === 'topic' ? row.topicRefs.includes(selected) : row.paperId === selected)
    .sort(compareQuestions);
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

  function begin(ordered: GuidedQuestion[], index = 0) {
    return run(async () => {
      if (!ordered[index]) return;
      const { sessions } = await getTutorSessions();
      let current = sessions.find(item => item.status === 'active');
      if (current && (current.subjectId !== subjectId || current.chatScope !== 'subject')) {
        throw new Error('End your current chat in the Tutor room before starting practice for this subject.');
      }
      if (!current) {
        const profile = options?.profiles[0];
        if (!profile) throw new Error('Create a tutor profile in the Tutor room to start Guided Tutor.');
        current = await startTutorSession(subjectId, profile.profileRef, crypto.randomUUID());
      }
      setSession(current);
      const started = await startGuidedQuestion(current.sessionRef, ordered[index].releaseId, crypto.randomUUID());
      setQueue(ordered);
      setPosition(index);
      setGuidance('');
      setValue(started);
    });
  }

  function send(text: string, file?: File) {
    return run(async () => {
      if (!session || !value) return;
      const response = file
        ? await submitGuidedWorking(session.sessionRef, value.setRef, text.replace(/^My answer:\s*/i, ''), file)
        : await addTutorAgentTurn(session.sessionRef, text, 'guided_practice', crypto.randomUUID(), value.setRef);
      if (response.practiceSet) setValue(response.practiceSet);
      setGuidance(response.content);
      if (text.startsWith('My answer:') && response.practiceSet?.answer == null) {
        throw new Error(response.content || 'Your answer could not be saved. Try again.');
      }
      if (response.practiceSet?.status === 'completed' && text === 'Next question' && queue[position + 1]) {
        const next = await startGuidedQuestion(session.sessionRef, queue[position + 1].releaseId, crypto.randomUUID());
        setPosition(position + 1);
        setGuidance('');
        setValue(next);
      }
    });
  }

  return <div className="stack">
    <section className="panel stack" aria-labelledby="guided-practice-title">
      <header>
        <h2 id="guided-practice-title">Guided Tutor</h2>
        <p>Work through released past-paper questions with AI hints, methods and feedback on your answers.</p>
      </header>
      {options && subjects.length === 0 && <p>No subjects are currently available for Tutor practice.</p>}
      {subjects.length > 0 && <div className="row" style={{ flexWrap: 'wrap' }}>
        <label>Subject <select value={subjectId} disabled={busy || active} onChange={event => {
          setSubjectId(event.target.value);
          setSource('');
          setCatalogError('');
        }}>
          {subjects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Practise by <select value={mode} disabled={busy || active} onChange={event => {
          setMode(event.target.value === 'paper' ? 'paper' : 'topic');
          setSource('');
        }}>
          <option value="topic">Topic</option>
          <option value="paper">Past paper</option>
        </select></label>
        <label>{mode === 'topic' ? 'Topic' : 'Past paper'} <select value={selected}
          disabled={busy || active || !choices.length} onChange={event => setSource(event.target.value)}>
          {choices.length === 0 && <option value="">No options available</option>}
          {choices.map(([id, title]) => <option key={id} value={id}>{title}</option>)}
        </select></label>
      </div>}
      {error && <div role="alert" className="error">{error} <Link to="/student/tutor-room">Open Tutor room</Link></div>}
    </section>

    {active && value && <>
      {queue.length > 0 && <output>Question {position + 1} of {queue.length} selected items</output>}
      {guidance && <section className="panel" aria-live="polite"><TutorMessageContent content={guidance} /></section>}
      <TutorQuestionSetCard key={value.setRef} value={value} busy={busy} send={send}
        nextLabel={queue[position + 1] ? 'Next question' : 'Finish practice'}
        allowWorkingUpload
        workingUrl={session && `/api/v1/tutoring/sessions/${session.sessionRef}/guided-practice/${value.setRef}/working`} />
    </>}

    {!active && <section className="panel stack" aria-label="Released practice questions">
      {value?.status === 'completed' && queue.length > 0 && position + 1 === queue.length &&
        <output>You’ve reached the end of this selection.</output>}
      {value?.status === 'completed' && queue[position + 1] &&
        <Button disabled={busy} onClick={() => void begin(queue, position + 1)}>Retry opening next question</Button>}
      {catalogError ? <div role="alert" className="error">{catalogError}{' '}
        <Button variant="outline" onClick={() => { setCatalogError(''); setCatalogRetry(count => count + 1); }}>Retry</Button>
      </div> : subjectId && catalog?.subjectId !== subjectId && <output>Loading released questions…</output>}
      {catalog?.subjectId === subjectId && <p>{questions.length} released {questions.length === 1 ? 'item' : 'items'}. Questions with subparts are listed separately.</p>}
      {questions.length > 0 && <>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          {mode === 'topic' && <label>Question order <select value={order} disabled={busy} onChange={event => setOrder(event.target.value as Order)}>
            <option value="listed">Listed order</option>
            <option value="random">Random</option>
            <option value="marks-ascending">Marks, lowest first</option>
            <option value="marks-descending">Marks, highest first</option>
          </select></label>}
          <Button disabled={busy} onClick={() => void begin(orderQuestions(questions, mode === 'topic' ? order : 'listed'))}>
            {mode === 'paper' ? 'Start past paper' : 'Start topic practice'}
          </Button>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead><tr><th scope="col">Question</th>{mode === 'topic' && <th scope="col">Past paper</th>}<th scope="col">Marks</th><th scope="col">Practise</th></tr></thead>
            <tbody>{questions.map((item, index) => <tr key={item.releaseId}>
              <th scope="row">{item.questionLabel}</th>
              {mode === 'topic' && <td>{item.paperTitle}</td>}
              <td>{item.marks}</td>
              <td><Button variant="outline" disabled={busy} aria-label={`Open ${item.paperTitle} ${item.questionLabel}`}
                onClick={() => void begin(questions, index)}>Open question</Button></td>
            </tr>)}</tbody>
          </table>
        </div>
      </>}
    </section>}
  </div>;
}
