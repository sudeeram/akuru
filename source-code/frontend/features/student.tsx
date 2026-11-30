'use client';
import { useQuery } from '@tanstack/react-query';
import { learnerLevel } from '@/lib/course-enrolment';
import { DeterministicAnswerInput } from './deterministic-answer-input';
import { DrawingSubmissions } from './drawing-submissions';
import { ModelAnswerVisuals } from './answer-visuals';
import { subjectAccent } from '@/lib/subject-accent';
import { MetadataBadge } from '@/components/portal/badges';
/* React Compiler is not enabled here. Effects intentionally synchronise local form drafts and hash navigation. */
/* eslint-disable react/react-compiler */
import { Equation, LearningImage } from './learning-media';
import { useFocusMode, FilterToolbar } from '@/components/portal/workspace';
import { MetricCard } from '@/components/portal/dashboard-widgets';
import { useWorkspaceSearch } from '@/lib/use-workspace-search';
import { MediaGallery } from './media-gallery';
import { useEffect, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Clock3,
  Download,
  Upload,
  CalendarDays,
  Check,
  ChevronRight,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { GuidedPractice } from './guided-practice';
import { TutorQuestionContent } from './tutor-question-content';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog';
import {
  api,
  errorMessage,
  uploadWorking,
  type Question,
  type Attempt,
  type Lesson,
  type AssessmentApiResponse,
} from '@/api';
import {
  Heading,
  SubjectIcon,
  Picker,
  Empty,
  Status,
  Evidence,
  type FeatureProps,
} from './shared';
import { Diagram } from './diagram';

export function Subjects(p: FeatureProps) {
  const [filters, setFilters] = useWorkspaceSearch({ q: '' });
  const enrolled = p.data.subjects.filter((s) =>
    p.child.subjects.includes(s.id),
  );
  const active = enrolled.find((s) => s.id === p.subject) || enrolled[0];
  const [lesson, setLesson] = useState<Question | null>(null);
  const [explain, setExplain] = useState<Lesson | null>(null);
  const [error, setError] = useState('');
  async function open(q: Question) {
    setError('');
    try {
      const content = await api<Lesson>(`lesson?question=${q.id}`);
      setLesson(q);
      setExplain(content);
    } catch (e: unknown) {
      setError(errorMessage(e));
    }
  }
  if (!active)
    return (
      <Empty title="Your subjects will appear here">
        Your Administrator can add your course enrolments. You can still open
        your profile and account settings.
      </Empty>
    );
  return (
    <>
      <Heading
        eyebrow={`${learnerLevel(p.child, p.data.catalog.courseOnlyEnrolment)} · MY SUBJECTS`}
        title="Follow your curiosity."
      >
        Build understanding, one topic at a time.
      </Heading>
      <FilterToolbar
        search={filters.q}
        onSearch={(q) => setFilters({ q })}
        placeholder="Find a topic or lesson…"
      />
      <div className="subject-tabs">
        {enrolled.map((s) => (
          <button
            key={s.id}
            onClick={() => {
              p.setSubject(s.id);
              setLesson(null);
            }}
            data-accent={subjectAccent(s.id)}
            aria-pressed={s.id === active.id}
            className={s.id === active.id ? 'selected' : ''}
          >
            <SubjectIcon subject={s} />
            {s.name}
          </button>
        ))}
      </div>
      <div className="course-strip" data-accent={subjectAccent(active.id)}>
        <div>
          <strong>{active.name}</strong>
          <span>
            {p.child.courses[active.id]?.level}
          </span>
        </div>
        <MetadataBadge>Demo learning collection</MetadataBadge>
      </div>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {lesson ? (
        <>
          <Button variant="ghost" onClick={() => setLesson(null)}>
            <ArrowLeft size={16} />
            Back to topics
          </Button>
          <div className="workspace-grid">
            <section className="panel">
              <div className="eyebrow">{lesson.topic}</div>
              <h2>{lesson.title}</h2>
              <Diagram kind={lesson.diagram} interactive />
              <p className="lesson-prompt">{lesson.prompt}</p>
            </section>
            <section className="panel">
              <MetadataBadge>
                <BookOpen size={14} /> Guided explanation
              </MetadataBadge>
              <h2 className="spaced">Let’s make sense of it.</h2>
              <p className="lesson-explanation">{explain?.explanation}</p>
              <h3 className="spaced">What to include</h3>
              <ol className="steps">
                {explain?.points.map((point: string, i: number) => (
                  <li key={point}>
                    <span>{i + 1}</span>
                    {point}
                  </li>
                ))}
              </ol>
              <div className="source-note">
                {lesson.source}
                <br />
                Curated demo explanation, not a live AI response.
              </div>
              <Button
                className="primary"
                onClick={() => p.go('practice', active.id)}
              >
                Try it yourself
                <ArrowRight size={16} />
              </Button>
            </section>
          </div>
        </>
      ) : (
        <div className="topic-list">
          {p.data.questions
            .filter(
              (q) =>
                q.subject === active.id &&
                (!filters.q ||
                  `${q.topic} ${q.title}`
                    .toLowerCase()
                    .includes(filters.q.toLowerCase())),
            )
            .map((q, i) => (
              <button
                className="panel topic-row"
                data-accent={subjectAccent(active.id)}
                key={q.id}
                onClick={() => open(q)}
              >
                <span className="topic-number">0{i + 1}</span>
                <div>
                  <span className="eyebrow">{q.topic}</span>
                  <h3>{q.title}</h3>
                  <p>Visual explanation · Guided example · Practice</p>
                </div>
                <ArrowRight size={20} />
              </button>
            ))}
        </div>
      )}
      <div className="source-note">
        Questions are approved by your Admin and limited to units covered for
        your enrolment. If no questions appear, ask your Admin to check published topics and paper review.
      </div>
      <section className="panel spaced">
        <h3>Approved family resources</h3>
        {p.data.documents.filter(
          (d) => d.subject === active.id && d.status === 'approved',
        ).length ? (
          p.data.documents
            .filter((d) => d.subject === active.id && d.status === 'approved')
            .map((d) => (
              <a
                className="resource-row"
                key={d.id}
                href={'/api/files/' + d.id}
                target="_blank"
                rel="noreferrer"
              >
                <BookOpen size={18} />
                {d.name}
                <ArrowRight size={15} />
              </a>
            ))
        ) : (
          <p className="muted small spaced">
            Your Admin can add approved textbooks and reference material to this
            subject.
          </p>
        )}
      </section>
      <MediaGallery studentId={p.child.id} subjectId={active.id} />
    </>
  );
}

function useAssessmentTopics(p: FeatureProps) {
  const [selection, setSelection] = useState({ subject: '', topic: '' });
  const query = useQuery({
    queryKey: ['assessment-course-topics', p.child.id, p.child.courseId, p.subject],
    queryFn: () => api<{ coveredTopics: { topicRef: string; title: string; groupTitle: string }[] }>(
      `student/course-topics?subjectId=${encodeURIComponent(p.subject)}`,
    ),
    enabled: Boolean(p.data.catalog.courseOnlyEnrolment && p.subject),
  });
  const topic = selection.subject === p.subject &&
    query.data?.coveredTopics.some((item) => item.topicRef === selection.topic) ? selection.topic : '';
  return {
    refs: topic ? [topic] : [],
    picker: query.data?.coveredTopics.length ? (
      <label>Focus topic (optional)
        <select value={topic} onChange={(event) => setSelection({ subject: p.subject, topic: event.target.value })}>
          <option value="">All available topics</option>
          {query.data.coveredTopics.map((item) => <option key={item.topicRef} value={item.topicRef}>
            {item.groupTitle} · {item.title}
          </option>)}
        </select>
      </label>
    ) : null,
  };
}

type PracticeProps = FeatureProps & { assignmentId?: string; requestedSubject?: string };

export function Practice(p: PracticeProps) {
  return (
    <>
      {p.assignmentId && (
        <p className="source-note" role="status">
          This assignment link is unavailable. You can still choose released questions in Guided Tutor.
        </p>
      )}
      <GuidedPractice key={p.child.id} requestedSubject={p.requestedSubject} actorRef={p.child.id} notify={p.notify} />
    </>
  );
}

export function Exams(p: FeatureProps) {
  const focus = useAssessmentTopics(p);
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [confirm, setConfirm] = useState(false),
    [time, setTime] = useState(() => Date.now()),
    [index, setIndex] = useState(0),
    [draft, setDraft] = useState(''),
    [dirty, setDirty] = useState(false);
  const exam = p.data.exams.find(
    (e) => e.status === 'active' && e.mode !== 'practice',
  );
  useFocusMode(Boolean(exam));
  const qs = exam
    ? exam.questionIds.map((id) => p.data.questions.find((q) => q.id === id)!)
    : [];
  const q = qs[index] || qs[0];
  useEffect(() => {
    const t = setInterval(() => setTime(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const savedAnswer = exam?.answers[q?.id] || '';
  useEffect(() => {
    setDraft(savedAnswer);
    setDirty(false);
  }, [exam?.id, q?.id, savedAnswer]);
  const remaining = exam
    ? Math.max(0, Math.ceil((Date.parse(exam.endsAt) - time) / 1000))
    : 0;
  useEffect(() => {
    if (!exam || !q || !dirty || !remaining) return;
    const timer = window.setTimeout(async () => {
      try {
        await api(`assessments/${exam.id}/answers`, {
          questionId: q.id,
          answer: draft,
          idempotencyKey: crypto.randomUUID(),
        });
        setDirty(false);
        await p.refresh();
      } catch (cause: unknown) {
        setError(errorMessage(cause));
      }
    }, 1200);
    return () => window.clearTimeout(timer);
  }, [dirty, draft, exam, q, remaining, p]);
  async function save() {
    if (!exam) return;
    setBusy(true);
    try {
      await api(`assessments/${exam.id}/answers`, {
        questionId: q.id,
        answer: draft,
        idempotencyKey: crypto.randomUUID(),
      });
      setDirty(false);
      await p.refresh();
      p.notify('Answer saved.');
    } catch (e: unknown) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function finish() {
    if (!exam) return;
    setBusy(true);
    setError('');
    try {
      if (dirty && remaining > 0)
        await api(`assessments/${exam.id}/answers`, {
          questionId: q.id,
          answer: draft,
          idempotencyKey: crypto.randomUUID(),
        });
      const storageKey = `akuru-submit-${exam.id}`;
      const idempotencyKey =
        sessionStorage.getItem(storageKey) || crypto.randomUUID();
      sessionStorage.setItem(storageKey, idempotencyKey);
      await api(`assessments/${exam.id}/submit`, { idempotencyKey });
      await api(`assessments/${exam.id}/evaluate`, {
        idempotencyKey: crypto.randomUUID(),
      });
      sessionStorage.removeItem(storageKey);
      setConfirm(false);
      setIndex(0);
      setDirty(false);
      await p.refresh();
      p.notify('Exam submitted and assessed. Your feedback is in My progress.');
    } catch (e: unknown) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Heading
        eyebrow="MAKE ROOM FOR FOCUSED THINKING"
        title={
          exam ? 'Your quiet space to focus.' : 'Practise the exam experience.'
        }
      >
        {exam
          ? 'Work at your own pace within the time. Hints are off.'
          : 'Original demo papers with a timer, saved answers and a review afterwards.'}
      </Heading>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {exam ? (
        <>
          <div className="exam-bar">
            <span>
              <Clock3 size={18} />
              {remaining
                ? `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, '0')} remaining`
                : 'Time is up — submit your saved work'}
            </span>
            <span>
              Question {index + 1} of {qs.length}
            </span>
            <Button
              className="primary"
              onClick={() => setConfirm(true)}
              disabled={busy}
            >
              Submit exam
            </Button>
          </div>
          <div className="workspace-grid">
            <section className="panel">
              <div className="spread">
                <h2>{q.title}</h2>
                <MetadataBadge>{q.marks} marks</MetadataBadge>
              </div>
              <div className="question-text"><TutorQuestionContent content={q.prompt} /></div>
              {!!q.equations?.length && (
                <div
                  className="equations"
                  aria-label="Equations supplied with this question"
                >
                  {q.equations.map((equation) => (
                    <Equation key={equation} value={equation} />
                  ))}
                </div>
              )}
              <Diagram kind={q.diagram} />
              {q.assetIds?.map((assetId) => (
                <div key={assetId} className="stack">
                  <strong>
                    {Object.entries(q.visualPlacements || {})
                      .filter(([, ids]) => ids.includes(assetId))
                      .map(([part]) =>
                        part === 'shared'
                          ? 'Shared question visual'
                          : `Part (${part})`,
                      )
                      .join(', ') || 'Question visual'}
                  </strong>
                  <LearningImage
                    src={`/api/v1/assessments/${exam.id}/assets/${assetId}`}
                    description={
                      q.assetDescriptions?.[assetId] ||
                      `Source visual for ${q.title}: ${q.prompt}`
                    }
                  />
                </div>
              ))}
            </section>
            <section className="panel">
              <DrawingSubmissions key={q.id} assessmentId={exam.id} questionId={q.id} parts={q.drawingParts} files={q.drawingFiles} disabled={!remaining || busy} onSaved={p.refresh} />
              <label htmlFor="exam-answer">Your answer and working</label>
{q.answerFormat ? <DeterministicAnswerInput format={q.answerFormat} value={draft} onChange={(value) => { setDraft(value); setDirty(true); }} disabled={!remaining || busy}/> : (
              <Textarea
                id="exam-answer"
                value={draft}
                disabled={!remaining || busy}
                onChange={(e) => {
                  setDraft(e.target.value);
                  setDirty(true);
                }}
              />
)}
              <p className="source-note">
                {dirty
                  ? 'Unsaved changes — save before moving to another question.'
                  : 'Saved answers are restored if you reopen the portal.'}
              </p>
              <Button
                variant="outline"
                disabled={!remaining || busy || !dirty}
                onClick={save}
              >
                Save answer
              </Button>
              <label className="upload-button spaced">
                <Upload size={16} />
                Upload working
                <input
                  type="file"
                  accept="image/png,image/jpeg,application/pdf"
                  disabled={!remaining || busy}
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    setBusy(true);
                    try {
                      const uploaded = await uploadWorking(f, exam.id, q.id);
                      await api(`assessments/${exam.id}/answers`, {
                        questionId: q.id,
                        answer: draft,
                        fileId: uploaded.id,
                        idempotencyKey: crypto.randomUUID(),
                      });
                      setDirty(false);
                      await p.refresh();
                      p.notify('Working attached to this question.');
                    } catch (e: unknown) {
                      setError(errorMessage(e));
                    } finally {
                      setBusy(false);
                    }
                  }}
                />
              </label>
              {exam.files?.[q.id] && (
                <p className="small spaced">Working attached ✓</p>
              )}
              <div className="button-row spaced">
                <Button
                  variant="outline"
                  disabled={index === 0 || dirty || busy}
                  onClick={() => setIndex(index - 1)}
                >
                  <ArrowLeft size={15} />
                  Previous
                </Button>
                <Button
                  variant="outline"
                  disabled={index === qs.length - 1 || dirty || busy}
                  onClick={() => setIndex(index + 1)}
                >
                  Next
                  <ArrowRight size={15} />
                </Button>
              </div>
            </section>
          </div>
        </>
      ) : (
        <>
          <div className="toolbar">
            <Picker
              label="Subject"
              value={p.subject}
              onChange={(v) => {
                p.setSubject(v);
                setIndex(0);
              }}
              options={p.data.subjects
                .filter((s) => p.child.subjects.includes(s.id))
                .map((s) => ({ value: s.id, label: s.name }))}
            />
          </div>
          <section className="panel exam-intro">
            <span className="subject-icon blue">
              <Clock3 />
            </span>
            <div>
              <span className="eyebrow">ORIGINAL PRACTICE PAPER</span>
              <h2>
                {p.data.subjects.find((s) => s.id === p.subject)?.name} · Mini
                mock
              </h2>
              <p>
                {p.data.assessmentBlueprints.find(
                  (b) => b.subjectId === p.subject,
                )?.questionCount || 'Configured'}{' '}
                questions ·{' '}
                {p.data.assessmentBlueprints.find(
                  (b) => b.subjectId === p.subject,
                )?.targetMarks || 'configured'}{' '}
                marks
              </p>
              <p className="small spaced">
                Choose a quiet spot. You can upload working or type answers.
                Your timer continues if you leave this page.
              </p>
            </div>
            <div className="stack">
              {focus.picker}
              <Button
                className="primary"
                disabled={
                  busy ||
                  !p.data.assessmentBlueprints.some(
                    (b) => b.subjectId === p.subject,
                  )
                }
                onClick={async () => {
                  setBusy(true);
                  try {
                    await api('assessments/start', {
                      mode: 'mock',
                      subjectId: p.subject,
                      topicRefs: focus.refs,
                    });
                    setIndex(0);
                    await p.refresh();
                  } catch (e: unknown) {
                    setError(errorMessage(e));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Start mock exam
                <ArrowRight size={16} />
              </Button>
              {p.data.officialPapers
                .filter((paper) => paper.subjectId === p.subject)
                .map((paper) => (
                  <Button
                    key={paper.id}
                    variant="outline"
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      setError('');
                      try {
                        await api('assessments/start', {
                          mode: 'official_paper',
                          subjectId: p.subject,
                          paperId: paper.id,
                        });
                        setIndex(0);
                        await p.refresh();
                      } catch (e: unknown) {
                        setError(errorMessage(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    Take {paper.title}
                  </Button>
                ))}
              <Button variant="outline" onClick={() => window.print()}>
                <Download size={16} />
                Print practice paper
              </Button>
            </div>
          </section>
          <div className="print-paper">
            <h1>
              AKURU — {p.data.subjects.find((s) => s.id === p.subject)?.name}
            </h1>
            <p>
              Original demo practice paper · 15 minutes · Name:
              __________________
            </p>
            {qs.map((q, i) => (
              <section key={q.id}>
                <h3>
                  {i + 1}. {q.title} ({q.marks} marks)
                </h3>
                <TutorQuestionContent content={q.prompt} />
                {!!q.equations?.length && (
                  <div
                    className="equations"
                    aria-label="Equations supplied with this question"
                  >
                    {q.equations.map((equation) => (
                      <Equation key={equation} value={equation} />
                    ))}
                  </div>
                )}
                <Diagram kind={q.diagram} />
                <div className="writing-lines" />
              </section>
            ))}
          </div>
          <div className="section-heading">
            <h2>Previous mock exams</h2>
          </div>
          {p.data.exams.filter(
            (e) =>
              ['submitted', 'expired'].includes(e.status) &&
              e.mode !== 'practice',
          ).length ? (
            <div className="panel">
              {p.data.exams
                .filter(
                  (e) =>
                    ['submitted', 'expired'].includes(e.status) &&
                    e.mode !== 'practice',
                )
                .map((e) => (
                  <button
                    className="resource-row"
                    key={e.id}
                    onClick={() => p.go('progress', e.subject)}
                  >
                    <ClipboardIcon />
                    <span>
                      {p.data.subjects.find((s) => s.id === e.subject)?.name}
                      <small>
                        {new Date(e.startedAt).toLocaleDateString()}
                      </small>
                    </span>
                    <Status status={e.status} />
                    <ChevronRight size={16} />
                  </button>
                ))}
            </div>
          ) : (
            <div className="panel">
              <Empty title="Your first mock starts here.">
                Completed papers and feedback will appear here.
              </Empty>
            </div>
          )}
        </>
      )}
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ready to submit?</DialogTitle>
            <DialogDescription>
              {remaining
                ? 'Your current answer will be saved and the paper will be submitted.'
                : 'Only answers saved before the timer ended will be included.'}{' '}
              You can review feedback afterwards.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>
              Keep working
            </Button>
            <Button className="primary" onClick={finish} disabled={busy}>
              {busy ? 'Submitting…' : 'Submit paper'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
function ClipboardIcon() {
  return <BookOpen size={18} />;
}

export function ProgressView(p: FeatureProps) {
  const [filters, setFilters] = useWorkspaceSearch({ q: '', subject: 'all' });
  const [chosen, setChosen] = useState<Attempt | null>(null);
  const own = p.data.attempts.filter((a) => a.studentId === p.child.id);
  const topicMastery = p.data.mastery?.[p.child.id] || [];
  const masteryGroups = p.data.masteryGroups?.[p.child.id] || [];
  const nextSteps = (p.data.recommendations?.[p.child.id] || []).filter(
    (item) => item.reviewStatus === 'approved',
  );
  return (
    <>
      <Heading
        eyebrow="PROGRESS IS PERSONAL"
        title={`${p.child.name}’s learning journey.`}
      >
        A view of the work, feedback and understanding built over time.
      </Heading>
      {p.data.user.role === 'parent' && (
        <div className="toolbar">
          <Picker
            label="Student"
            value={p.child.id}
            onChange={p.setSelected}
            options={p.data.students.map((s) => ({
              value: s.id,
              label: `${s.name} · ${learnerLevel(s, p.data.catalog.courseOnlyEnrolment)}`,
            }))}
          />
        </div>
      )}
      <div className="metric-grid">
        {[
          ['Questions attempted', own.length],
          ['Assessed attempts', own.filter((a) => a.mark !== null).length],
          [
            'Awaiting review',
            own.filter((a) => a.status === 'needs-review').length,
          ],
          ['Hints used', own.reduce((n, a) => n + a.hints, 0)],
        ].map(([label, value]) => (
          <MetricCard
            key={label}
            label={String(label)}
            value={value}
            detail="Selected learner's authorized work"
            icon={BookOpen}
          />
        ))}
      </div>
      <FilterToolbar
        search={filters.q}
        onSearch={(q) => setFilters({ q })}
        placeholder="Find a subject or topic…"
        onClear={() => setFilters({ q: '', subject: 'all' })}
      />
      <div className="section-heading">
        <h2>Subject by subject</h2>
      </div>
      <div className="subject-grid">
        {p.data.subjects
          .filter(
            (s) =>
              p.child.subjects.includes(s.id) &&
              (filters.subject === 'all' || s.id === filters.subject) &&
              (!filters.q ||
                `${s.name} ${topicMastery
                  .filter((item) => item.subjectId === s.id)
                  .map((item) => item.topicTitle)
                  .join(' ')}`
                  .toLowerCase()
                  .includes(filters.q.toLowerCase())),
          )
          .map((s) => (
            <div className="panel" key={s.id}>
              <div className="subject-progress-heading">
                <SubjectIcon subject={s} />
                <div>
                  <h3>{s.name}</h3>
                  <p className="small">{p.child.courses[s.id]?.level}</p>
                </div>
              </div>
              <Evidence attempts={own.filter((a) => a.subject === s.id)} />
              <div className="stack spaced">
                {masteryGroups
                  .filter((group) => group.subjectId === s.id)
                  .map((group) => (
                    <details
                      className="source-note"
                      key={`${group.subjectId}:${group.groupCode}`}
                    >
                      <summary>
                        <strong>
                          {group.groupLabel} {group.groupCode} ·{' '}
                          {group.groupTitle}
                        </strong>{' '}
                        · {group.score.toFixed(1)}/10
                      </summary>
                      <p className="small">{group.explanation}</p>
                      {group.topics.map((topic) => (
                        <div className="source-note" key={topic.topicRef}>
                          <div className="spread">
                            <strong>
                              Topic {topic.topicCode} · {topic.topicTitle}
                            </strong>
                            <strong>{topic.score.toFixed(1)}/10</strong>
                          </div>
                          <p className="small">
                            {topic.confidence} confidence ·{' '}
                            {topic.evidenceCount} assessed evidence item
                            {topic.evidenceCount === 1 ? '' : 's'}
                          </p>
                        </div>
                      ))}
                    </details>
                  ))}
                {topicMastery
                  .filter((topic) => topic.subjectId === s.id)
                  .map((topic) => (
                    <div className="source-note" key={topic.topicRef}>
                      <div className="spread">
                        <strong>
                          {topic.groupCode} · {topic.topicCode} ·{' '}
                          {topic.topicTitle}
                        </strong>
                        <strong>{topic.score.toFixed(1)}/10</strong>
                      </div>
                      <div className="spread small">
                        <span>
                          {topic.provisional ? 'Provisional' : topic.confidence}{' '}
                          · {topic.confidence} confidence
                        </span>
                        <span>
                          {topic.trend > 0 ? '↑' : topic.trend < 0 ? '↓' : '→'}{' '}
                          {Math.abs(topic.trend).toFixed(1)} recent trend
                        </span>
                      </div>
                      <p className="small">
                        {topic.evidenceCount} assessed evidence item
                        {topic.evidenceCount === 1 ? '' : 's'}
                      </p>
                      <div
                        className="mastery-dimensions"
                        aria-label={`${topic.topicTitle} skill dimensions`}
                      >
                        {topic.dimensions.map((dimension) => (
                          <div key={dimension.dimension}>
                            <div className="spread small">
                              <span>
                                {dimension.dimension.replaceAll('_', ' ')}
                              </span>
                              <span>{dimension.score.toFixed(1)}/10</span>
                            </div>
                            <progress max="10" value={dimension.score}>
                              {dimension.score} out of 10
                            </progress>
                          </div>
                        ))}
                      </div>
                      {!!topic.recentEvents.length && (
                        <details>
                          <summary>Latest 10 score changes</summary>
                          <ol>
                            {topic.recentEvents.map((event) => (
                              <li key={event.id}>
                                {new Date(event.createdAt).toLocaleDateString()}
                                :{' '}
                                {event.previousScore == null
                                  ? 'Started'
                                  : `${event.previousScore.toFixed(1)} →`}{' '}
                                {event.newScore.toFixed(1)}/10.{' '}
                                {event.explanation}
                              </li>
                            ))}
                          </ol>
                        </details>
                      )}
                      {(p.data.recommendations?.[p.child.id] || [])
                        .filter(
                          (item) =>
                            item.topicRef === topic.topicRef &&
                            item.reviewStatus !== 'rejected',
                        )
                        .filter(
                          (item, index, items) =>
                            items.findIndex(
                              (other) => other.diagnosisId === item.diagnosisId,
                            ) === index,
                        )
                        .map((item) => (
                          <div className="small" key={item.id}>
                            <strong>Mistake pattern:</strong>{' '}
                            {item.category.replaceAll('_', ' ')} (
                            {item.occurrenceCount} observation
                            {item.occurrenceCount === 1 ? '' : 's'})
                            <ul>
                              {item.observedEvidence.map((evidence) => (
                                <li key={evidence}>{evidence}</li>
                              ))}
                            </ul>
                          </div>
                        ))}
                    </div>
                  ))}
                {!topicMastery.some((topic) => topic.subjectId === s.id) && (
                  <p className="muted small">
                    Complete assessed work to build topic mastery.
                  </p>
                )}
              </div>
            </div>
          ))}
      </div>
      <p className="source-note">
        Topic scores use assessed evidence and are not predicted exam grades.
        Provisional scores need more varied evidence; pending reviews are
        excluded.
      </p>
      <div className="section-heading">
        <h2>AKURU next steps</h2>
      </div>
      <div className="subject-grid">
        {nextSteps.map((item) => (
          <article className="panel" key={item.id}>
            <span className="eyebrow">
              {item.groupCode} · {item.topicCode} ·{' '}
              {item.category.replaceAll('_', ' ')}
            </span>
            <h3>{item.title}</h3>
            <p>{item.reason}</p>
            <p className="small spaced">
              <strong>Try this:</strong> {item.action}
            </p>
            <p className="small">
              <strong>Success:</strong> {item.successCondition}
            </p>
            <a href={item.sourceUrl} target="_blank" rel="noreferrer">
              {item.sourceTitle} · page {item.sourcePage} ↗
            </a>
          </article>
        ))}
        {!nextSteps.length && (
          <div className="panel">
            <Empty title="No approved next steps yet.">
              AKURU will add source-linked activities when assessed work shows a
              specific improvement area.
            </Empty>
          </div>
        )}
      </div>
      <div className="section-heading">
        <h2>Recent work & feedback</h2>
      </div>
      <div className="panel">
        {own.length ? (
          [...own].reverse().map((a) => (
            <button
              className="attempt-row"
              key={a.id}
              onClick={() => setChosen(a)}
            >
              <div>
                <h3>{a.title}</h3>
                <p>
                  {p.data.subjects.find((s) => s.id === a.subject)?.name} ·{' '}
                  {new Date(a.createdAt).toLocaleDateString()}{' '}
                  {a.examId ? '· Mock exam' : ''}
                </p>
              </div>
              <Status status={a.status} />
              <strong>
                {a.mark === null ? '—' : `${a.mark}/${a.maxMarks}`}
              </strong>
              <ChevronRight size={16} />
            </button>
          ))
        ) : (
          <Empty title="Every journey begins with a question.">
            Complete a practice activity to start your learning record.
          </Empty>
        )}
      </div>
      <Dialog open={!!chosen} onOpenChange={(v) => !v && setChosen(null)}>
        <DialogContent className="review-dialog">
          <DialogHeader>
            <DialogTitle>{chosen?.title}</DialogTitle>
            <DialogDescription>
              Saved answer and individual feedback
            </DialogDescription>
          </DialogHeader>
          {chosen && (
            <>
              <Status status={chosen.status} />
              <div className="source-note">
                <strong>
                  {chosen.mark === null
                    ? 'Awaiting human review'
                    : `${chosen.mark}/${chosen.maxMarks} marks`}
                </strong>
                {chosen.confidence != null && (
                  <>
                    {' '}
                    · {Math.round(chosen.confidence * 100)}% confidence · result
                    version {chosen.resultVersion}
                  </>
                )}
              </div>
              {!!chosen.reviewReasons?.length && (
                <output className="error">
                  This result needs review: {chosen.reviewReasons.join(' ')}
                </output>
              )}
              <h3>Your answer</h3>
              <p className="preserve">
                {chosen.answer || 'Working uploaded without typed text.'}
              </p>
              {Object.entries(chosen.drawingFiles || {}).map(([part, fileId]) => <p key={part}><a target="_blank" rel="noreferrer" href={`/api/v1/assessments/${chosen.assessmentId}/working/${fileId}`}>View your drawing for ({part})</a></p>)}
              {chosen.fileId && (
                <a target="_blank" rel="noreferrer" href={chosen.workingUrl}>
                  Open submitted working ↗
                </a>
              )}
              <h3>Feedback</h3>
              <p>{chosen.feedback}</p>
              {!!chosen.strengths?.length && (
                <>
                  <h3>What you did well</h3>
                  <ul>
                    {chosen.strengths.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
              {!!chosen.smallMistakes?.length && (
                <>
                  <h3>Small mistakes to fix</h3>
                  <ul>
                    {chosen.smallMistakes.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
              {!!chosen.conceptualMistakes?.length && (
                <>
                  <h3>Ideas to revisit</h3>
                  <ul>
                    {chosen.conceptualMistakes.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
              <h3>Worked explanation</h3>
              <p>{chosen.explanation}</p>
              <ModelAnswerVisuals assessmentId={chosen.assessmentId} questionId={chosen.questionId} visuals={chosen.answerVisuals} />
              {chosen.improvedAnswer && (
                <>
                  <h3>An exam-ready answer</h3>
                  <p className="preserve">{chosen.improvedAnswer}</p>
                </>
              )}
              <h3>How each mark was decided</h3>
              {(chosen.markingDecisions || []).map((point) => (
                <article className="source-note" key={point.pointId}>
                  <div className="spread">
                    <strong>
                      {point.pointId} · {point.criterion}
                    </strong>
                    <strong>
                      {point.creditState === 'matched_capped' ? 'Correct · mark limit reached' : point.creditState === 'not_required' ? 'Optional · not required' : `${point.marksAwarded}/${point.maxMarks}`}
                    </strong>
                  </div>
                  <p>
                    <strong>Evidence in your answer:</strong>{' '}
                    {point.studentEvidence}
                  </p>
                  <p>{point.rationale}</p>
                </article>
              ))}
              {!!chosen.recommendations?.length && (
                <>
                  <h3>What to do next</h3>
                  <ul>
                    {chosen.recommendations.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

export function Plan(p: FeatureProps) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const plan = p.data.plans[p.child.id];
  const assignments = p.data.assignments
    .filter((a) => a.studentId === p.child.id)
    .sort(
      (a, b) =>
        Number(a.completed) - Number(b.completed) || a.due.localeCompare(b.due),
    );
  return (
    <>
      <Heading
        eyebrow="A LITTLE STRUCTURE. ROOM TO GROW."
        title="Your next small steps."
        action={
          <Button
            className="primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api('plans', { studentId: p.child.id });
                await p.refresh();
                p.notify('Your study plan is ready.');
              } catch (e: unknown) {
                setError(errorMessage(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy
              ? 'Preparing…'
              : plan?.items.length
                ? 'Refresh my plan'
                : 'Create my plan'}
            <ArrowRight size={16} />
          </Button>
        }
      >
        Short sessions shaped by your own practice history.
      </Heading>
      {error && <div className="error">{error}</div>}
      <div className="two-cols">
        <section className="panel">
          <h2>Suggested revision</h2>
          {plan?.items.length ? (
            <>
              <p className="source-note">
                Updated {new Date(plan.updatedAt).toLocaleDateString()} ·
                Rule-based local suggestions
              </p>
              {[...plan.items]
                .sort(
                  (a, b) =>
                    Number(a.status === 'completed') -
                      Number(b.status === 'completed') ||
                    a.scheduledFor.localeCompare(b.scheduledFor),
                )
                .map((item) => (
                  <div className="plan-item" key={item.subject}>
                    <span className="mini-icon">
                      <BookOpen size={17} />
                    </span>
                    <div>
                      <h3>{item.topic}</h3>
                      <Status
                        status={
                          item.status === 'completed'
                            ? 'Completed'
                            : 'Suggested revision'
                        }
                      />
                      <p>{item.reason}</p>
                      <span className="small muted">
                        {
                          p.data.subjects.find((s) => s.id === item.subject)
                            ?.name
                        }{' '}
                        · {item.minutes} min
                      </span>
                      <p className="small spaced">
                        <strong>Source:</strong>{' '}
                        <a
                          href={item.sourceUrl}
                          target="_blank"
                          rel="noreferrer"
                        >
                          {item.source} ↗
                        </a>
                      </p>
                      <p className="small">
                        <strong>Success:</strong> {item.successCondition}
                      </p>
                      <p className="small">
                        Scheduled{' '}
                        {new Date(item.scheduledFor).toLocaleDateString()}
                      </p>
                      <button
                        className="text-button spaced"
                        onClick={async () => {
                          if (item.status === 'completed')
                            return p.go('practice', item.subject);
                          try {
                            await api(`plans/items/${item.id}/complete`, {});
                            await p.refresh();
                            p.notify('Study activity completed.');
                          } catch (e: unknown) {
                            setError(errorMessage(e));
                          }
                        }}
                      >
                        {item.status === 'completed'
                          ? 'Practise again'
                          : 'Mark complete'}
                        <ArrowRight size={14} />
                      </button>
                    </div>
                  </div>
                ))}
            </>
          ) : (
            <Empty title="Make a little time for learning.">
              Create a starting plan, then refresh it as you practise.
            </Empty>
          )}
        </section>
        <section className="panel">
          <h2>Assigned by your parent</h2>
          {assignments.length ? (
            assignments.map((a) => (
              <div key={a.id} className="plan-item">
                <span className="mini-icon">
                  {a.completed ? (
                    <Check size={17} />
                  ) : (
                    <CalendarDays size={17} />
                  )}
                </span>
                <div>
                  <h3>{a.title}</h3>
                  <p>
                    Due {a.due} · {a.completed ? 'Completed' : 'Ready to start'}
                  </p>
                  <button
                    className="text-button spaced"
                    onClick={() => {
                      p.go('practice', a.subject, a.id);
                    }}
                  >
                    {a.completed ? 'Practise again' : 'Open activity'}
                    <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            ))
          ) : (
            <Empty title="No assignments right now.">
              Choose a suggested activity or explore a subject.
            </Empty>
          )}
        </section>
      </div>
    </>
  );
}
