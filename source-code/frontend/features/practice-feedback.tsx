import Image from 'next/image';
import { useId, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, request, errorMessage } from '@/api';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { TutorMessageContent } from './tutor-chat-elements';

const faces = ['😞', '🙁', '😐', '🙂', '😄'];
const ratings = ['Very dissatisfied', 'Dissatisfied', 'Neutral', 'Satisfied', 'Very satisfied'];
const areas = {
  question: 'Question wording or layout', visual: 'Visual or table', hint: 'AI hint', method: 'Method explanation',
  answer: 'Answer shown or marking guidance', scoring: 'AI scoring and feedback', tutor: 'Practice Tutor explanation', other: 'Something else',
};
type Submission = { rating: number; areas: string[]; comment: string; responseRef?: string | null };
const accessPath = 'practice/feedback/access';
export function usePracticeFeedbackAccess(actorRef: string) {
  return useQuery({
    queryKey: ['practice-feedback-access', actorRef],
    queryFn: () => api<{ enabled: boolean }>(accessPath),
  }).data?.enabled ?? false;
}

export function PracticeFeedbackControl({ setRef, saved }: { setRef: string; saved: (xp: number) => void }) {
  const [open, setOpen] = useState(false);
  return <div className="practice-feedback-control">
    <Button type="button" variant="outline" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? 'Hide feedback form' : 'Give feedback'}
    </Button>
    {open && <FeedbackForm setRef={setRef} saved={xp => { setOpen(false); saved(xp); }} />}
  </div>;
}

function FeedbackForm({ setRef, saved }: { setRef: string; saved: (xp: number) => void }) {
  const result = useQuery({
    queryKey: ['practice-feedback-submission', setRef],
    queryFn: () => api<{ saved: Submission | null; responses: { ref: string; text: string }[] }>(`practice/feedback/${setRef}`),
  });
  if (result.error) return <p role="alert">{errorMessage(result.error)}</p>;
  if (!result.data) return <output>Loading feedback…</output>;
  return <FeedbackFields setRef={setRef} initial={result.data.saved} responses={result.data.responses} saved={saved} />;
}

function FeedbackFields({ setRef, initial, responses, saved }: {
  setRef: string; initial: Submission | null; responses: { ref: string; text: string }[]; saved: (xp: number) => void;
}) {
  const id = useId();
  const client = useQueryClient();
  const [value, setValue] = useState<Submission>(initial ?? { rating: 0, areas: [], comment: '', responseRef: null });
  const submit = useMutation({
    mutationFn: () => api<{ xpAwarded: number }>('practice/feedback', { setRef, ...value }),
    onSuccess: async result => {
      await client.invalidateQueries({ queryKey: ['practice-feedback-submission', setRef] });
      saved(result.xpAwarded);
    },
  });
  return <form onSubmit={event => { event.preventDefault(); if (value.rating && !submit.isPending) submit.mutate(); }}>
    <fieldset disabled={submit.isPending}>
      <legend>How was this question experience?</legend>
      <div className="practice-feedback-faces">{ratings.map((label, index) => <label key={label}>
        <input type="radio" name={id} value={index + 1} required checked={value.rating === index + 1}
          onChange={() => setValue({ ...value, rating: index + 1 })} />
        <span aria-hidden="true">{faces[index]}</span><small>{label}</small>
      </label>)}</div>
      <details open={initial?.comment || initial?.areas.length ? true : undefined}>
        <summary>Add details</summary>
        <div className="practice-feedback-areas">{Object.entries(areas).map(([key, title]) => <label key={key}>
          <input type="checkbox" checked={value.areas.includes(key)} onChange={event => setValue({
            ...value, areas: event.target.checked ? [...value.areas, key] : value.areas.filter(area => area !== key),
          })} />{title}
        </label>)}</div>
        {responses.length > 0 && <label>Response you’re referring to
          <select value={value.responseRef ?? ''} onChange={event => setValue({ ...value, responseRef: event.target.value || null })}>
            <option value="">Whole question experience</option>
            {responses.map(({ ref, text }, index) => <option key={ref} value={ref}>
              {index + 1}. {text.replaceAll('**', '').slice(0, 100)}
            </option>)}
          </select>
        </label>}
        <label>Comment (optional)
          <textarea maxLength={2000} rows={3} value={value.comment}
            onChange={event => setValue({ ...value, comment: event.target.value })} />
        </label>
      </details>
      <Button type="submit" disabled={!value.rating || submit.isPending}>{initial ? 'Update feedback' : 'Submit feedback'}</Button>
    </fieldset>
    {submit.error && <p role="alert">{errorMessage(submit.error)}</p>}
  </form>;
}

export function PilotFeedbackToggle({ accountRef }: { accountRef: string }) {
  const client = useQueryClient();
  const path = `admin/practice/feedback/access/${accountRef}`;
  const queryKey = ['admin-practice-feedback-access', accountRef];
  const current = useQuery({ queryKey, queryFn: () => api<{ enabled: boolean; premier: boolean }>(path) });
  const change = useMutation({
    mutationFn: (enabled: boolean) => api<{ enabled: boolean; premier: boolean }>(path, { enabled }),
    onSuccess: result => client.setQueryData(queryKey, result),
  });
  return <div className="past-paper-access-switch">
    <div><label htmlFor="pilot-feedback-toggle">Practice feedback</label>
      <small>Allow this Premier Student to rate Guided Practice questions. Changes save immediately.</small>
      {(change.error || current.error) && <p role="alert">{errorMessage(change.error || current.error)}</p>}
    </div>
    <Switch id="pilot-feedback-toggle" checked={current.data?.enabled ?? false}
      disabled={!current.data?.premier || change.isPending} onCheckedChange={enabled => change.mutate(enabled)} />
  </div>;
}

type Report = { id: string; paper: string; student: string; questionLabel: string; rating: number; status: string;
  areas: string[]; createdAt: string; revision: number; subjectId: string; distribution: Record<string, number> };
type Visual = { url: string; alt: string };
type Detail = Report & {
  comment: string; note: string; responseRef?: string; reviewUrl?: string;
  context: { question: { sharedStem?: string; prompt: string; assets?: Visual[]; answerAssets?: Visual[];
    markingGuidance?: { code?: string; text?: string }[]; alternatives?: string[];
    suggestedAnswer?: string; choices?: {value: string; label: string}[]; responseType?: string };
    answer?: string; feedback?: Record<string, unknown>; working?: { name: string; url?: string };
    answerRevealed: boolean; topics: string[]; exchanges: { ref: string; text: string; kind?: string; studentMessage?: string }[] };
};

const statuses = { new: 'New', in_review: 'In review', resolved: 'Resolved' };
export function AdminPracticeFeedback() {
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState('');
  const search = new URLSearchParams({ ...Object.fromEntries(Object.entries(filters).filter(([, value]) => value)), page: String(page) });
  const list = useQuery({
    queryKey: ['admin-practice-feedback', search.toString()],
    queryFn: () => api<{ total: number; pageSize: number; items: Report[] }>(`admin/practice/feedback?${search}`),
  });
  const detail = useQuery({
    queryKey: ['admin-practice-feedback-detail', selected], enabled: Boolean(selected),
    queryFn: () => api<Detail>(`admin/practice/feedback/${selected}`),
  });
  const filter = (key: string, value: string) => { setPage(1); setFilters(old => ({ ...old, [key]: value })); };
  return <section className="panel">
    <h1>Practice feedback</h1>
    <div className="practice-feedback-areas">
      {Object.entries({ search: 'Find paper, question or student', subject: 'Subject ID', topic: 'Topic reference', part: 'Subpart' }).map(([key, label]) =>
        <label key={key}>{label}<input value={filters[key] ?? ''} onChange={event => filter(key, event.target.value)} /></label>)}
      <label>Rating<select value={filters.rating ?? ''} onChange={event => filter('rating', event.target.value)}>
        <option value="">All ratings</option>{ratings.map((label, index) => <option key={label} value={index + 1}>{label}</option>)}
      </select></label>
      <label>Area<select value={filters.area ?? ''} onChange={event => filter('area', event.target.value)}>
        <option value="">All areas</option>{Object.entries(areas).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>Status<select value={filters.status ?? ''} onChange={event => filter('status', event.target.value)}>
        <option value="">All statuses</option>{Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      {(['since', 'until'] as const).map(key => <label key={key}>{key === 'since' ? 'From' : 'Through'}
        <input type="date" onChange={event => filter(key, event.target.value ? new Date(`${event.target.value}T${key === 'since' ? '00:00:00.000' : '23:59:59.999'}`).toISOString() : '')} />
      </label>)}
    </div>
    {list.error && <p role="alert">{errorMessage(list.error)}</p>}
    {list.isPending && <output>Loading reports…</output>}
    {list.data && <>
      <p>{list.data.total} reports</p>
      <div className="practice-question-table-wrap"><table className="admin-table">
        <thead><tr><th>Question</th><th>Rating</th><th>Ratings for this question</th><th>Student</th><th>Date</th><th>Status</th></tr></thead>
        <tbody>{list.data.items.map(row => <tr key={row.id}>
          <th scope="row"><Button variant="outline" onClick={() => setSelected(row.id)}>{row.paper} · {row.questionLabel}</Button></th>
          <td>{faces[row.rating - 1]} {ratings[row.rating - 1]}</td>
          <td>{ratings.map((label, index) => <span key={label} title={label} aria-label={label}> {faces[index]} {row.distribution[index + 1]} </span>)}</td>
          <td>{row.student}</td><td>{new Date(row.createdAt).toLocaleDateString()}</td>
          <td>{statuses[row.status as keyof typeof statuses]}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="button-row">
        <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous page</Button>
        <span>Page {page}</span>
        <Button disabled={page * list.data.pageSize >= list.data.total} onClick={() => setPage(page + 1)}>Next page</Button>
      </div>
    </>}
    {detail.error && <p role="alert">{errorMessage(detail.error)}</p>}
    {detail.data && <ReportDetail key={detail.data.id} report={detail.data} close={() => setSelected('')} />}
  </section>;
}

function ReportDetail({ report, close }: { report: Detail; close: () => void }) {
  const [status, setStatus] = useState(report.status);
  const [note, setNote] = useState(report.note);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () => request(`admin/practice/feedback/${report.id}`, { method: 'PATCH', body: { status, note } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['admin-practice-feedback'] }),
  });
  const context = report.context;
  return <section className="panel" aria-label="Feedback report">
    <div className="button-row"><h2>{report.paper} · {report.questionLabel}</h2>
      <Button variant="outline" onClick={close}>Close report</Button></div>
    <p>{report.student} · Version {report.revision} · {ratings[report.rating - 1]}</p>
    <p>{report.areas.map(area => areas[area as keyof typeof areas]).join(' · ')}</p>
    {report.comment && <p>{report.comment}</p>}
    {report.reviewUrl && <a href={report.reviewUrl}>Open question review</a>}
    <h3>Question shown</h3>
    <TutorMessageContent content={[context.question.sharedStem, context.question.prompt].filter(Boolean).join('\n\n')} />
    {context.question.choices?.length ? <ul>{context.question.choices.map(choice =>
      <li key={choice.value}>{choice.value}. {choice.label}</li>)}</ul> : null}
    {context.answerRevealed && <p>Answer was revealed during Practice.</p>}
    {context.question.suggestedAnswer && <><h3>Example answer shown</h3>
      <TutorMessageContent content={context.question.suggestedAnswer} /></>}
    {[...(context.question.assets ?? []), ...(context.question.answerAssets ?? [])].map(asset =>
      <Image key={asset.url} src={asset.url} alt={asset.alt} width={544} height={360} unoptimized className="practice-feedback-visual" />)}
    {context.answer != null && <><h3>Submitted answer</h3><p>{context.answer}</p></>}
    {context.working?.url && <a href={context.working.url}>{context.working.name}</a>}
    {context.question.markingGuidance?.length ? <><h3>Marking guidance</h3>
      <ul>{context.question.markingGuidance.map((point, index) => <li key={index}>{point.code} {point.text}</li>)}</ul></> : null}
    {context.feedback && <><h3>Scoring and feedback</h3><dl>{Object.entries(context.feedback)
      .filter(([, value]) => typeof value === 'string' || typeof value === 'number' || Array.isArray(value) && value.every(item => typeof item === 'string'))
      .map(([key, value]) => <div key={key}><dt>{key.replace(/([A-Z])/g, ' $1')}</dt>
        <dd>{Array.isArray(value) ? value.join(' · ') : String(value)}</dd></div>)}</dl></>}
    {context.exchanges.map(({ ref, text, kind, studentMessage }) => <details key={ref} open={ref === report.responseRef}>
      <summary>{ref === report.responseRef ? 'Reported response' : kind === 'practice_tutor' ? 'Practice Tutor reply' : 'Practice response'}</summary>
      {studentMessage && <p><strong>Student asked</strong> {studentMessage}</p>}
      <TutorMessageContent content={text} />
    </details>)}
    <form onSubmit={event => { event.preventDefault(); save.mutate(); }}>
      <label>Status<select value={status} onChange={event => setStatus(event.target.value)}>
        {Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>Internal note<textarea value={note} maxLength={4000} onChange={event => setNote(event.target.value)} /></label>
      <Button type="submit" disabled={save.isPending}>Save review</Button>
      {save.error && <p role="alert">{errorMessage(save.error)}</p>}
      {save.isSuccess && <output>Review saved.</output>}
    </form>
  </section>;
}
