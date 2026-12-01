'use client';

import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, errorMessage, request } from '@/api';
import { Button } from '@/components/ui/button';
import { TutorMessageContent } from './tutor-chat-elements';

type CostRow = {
  coins: number; directUsd: string; sharedUsd: string; combinedUsd: string;
  directRate: string | null; sharedRate: string | null; combinedRate: string | null;
};
type CostReport = {
  months: string[]; provisional: boolean; providerUsd: string; providerRate: string | null;
  unallocatedSharedUsd: string; unknownCosts: number; overall: CostRow;
  students: (CostRow & { studentRef: string; name: string })[];
};
const usd = (amount: string | null) => amount === null ? 'Unavailable'
  : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 6 }).format(Number(amount));

export function MonthlyAiCosts() {
  const [period, setPeriod] = useState('current');
  const report = useQuery({
    queryKey: ['admin-monthly-ai-costs', period],
    queryFn: () => api<CostReport>(`admin/ai-coins/monthly-costs?period=${period}`),
    placeholderData: previous => previous,
  });
  const data = report.data;
  return <section className="panel coin-workspace coin-cost-report">
    <h3>Monthly AI costs</h3>
    <label>Period <select value={period} onChange={event => setPeriod(event.target.value)}>
      <option value="current">This month</option><option value="all">All time</option>
      {data?.months.slice(1).map(month => <option key={month} value={month}>{month}</option>)}
    </select></label>
    {report.error && <p role="alert">{errorMessage(report.error)}</p>}
    {report.isFetching && <output>Loading cost report…</output>}
    {data && !report.isPlaceholderData && <>
      {data.provisional && <p>Includes provisional shared cost allocations.</p>}
      {data.unknownCosts > 0 && <p>Partial estimate · {data.unknownCosts} provider calls have no recorded price.</p>}
      <p>Provider spend {usd(data.providerUsd)} · Unallocated shared spend {usd(data.unallocatedSharedUsd)}
        {' · '}Provider spend per 10,000 AI Coins {usd(data.providerRate)}</p>
      <div className="admin-table-wrap"><table className="admin-table">
        <caption>Direct, shared and combined API cost per 10,000 AI Coins</caption>
        <thead><tr><th scope="col">Student</th><th scope="col">Coins spent</th><th scope="col">Direct cost</th>
          <th scope="col">Shared cost</th><th scope="col">Combined cost</th><th scope="col">Direct rate</th>
          <th scope="col">Shared rate</th><th scope="col">Combined rate</th></tr></thead>
        <tbody>{[{ ...data.overall, studentRef: 'overall', name: 'Overall' }, ...data.students].map(row =>
          <tr key={row.studentRef}><th scope="row">{row.name}</th><td>{row.coins.toLocaleString()}</td>
            <td>{usd(row.directUsd)}</td><td>{usd(row.sharedUsd)}</td><td>{usd(row.combinedUsd)}</td>
            <td>{usd(row.directRate)}</td><td>{usd(row.sharedRate)}</td><td>{usd(row.combinedRate)}</td></tr>)}</tbody>
      </table></div>
    </>}
  </section>;
}

type Help = { id: string; action: string; response: string | null; status: string; active: boolean;
  model: string | null; revision: number | null; partLabel: string | null; policy: string; createdAt: string; deliveries: number };
const actions: Record<string, string> = { hint: 'Hint', method: 'Method explanation', reveal: 'Example answer' };

export function SavedPracticeHelp({ paperId, number }: { paperId: string; number: string }) {
  const questionId = `${paperId}/${number}`;
  const [page, setPage] = useState(1);
  const entries = useQuery({
    queryKey: ['saved-practice-help', questionId, page],
    queryFn: () => api<Help[]>(`admin/practice-help?paper=${encodeURIComponent(paperId)}&number=${encodeURIComponent(number)}&page=${page}`),
  });
  return <section className="panel stack">
    <h3>Saved Practice help</h3>
    {entries.isPending && <output>Loading saved help…</output>}
    {entries.error && <p role="alert">{errorMessage(entries.error)}</p>}
    {entries.data?.length === 0 && <p>No saved help on this page.</p>}
    {entries.data?.map(entry => <HelpEntry key={entry.id} entry={entry} questionId={questionId} />)}
    {(page > 1 || entries.data?.length === 25) && <div className="button-row">
      <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
      <Button variant="outline" disabled={entries.data?.length !== 25} onClick={() => setPage(page + 1)}>Next</Button>
    </div>}
  </section>;
}

function HelpEntry({ entry, questionId }: { entry: Help; questionId: string }) {
  const client = useQueryClient();
  const [response, setResponse] = useState(entry.response ?? '');
  const [reason, setReason] = useState('');
  const review = useMutation({
    mutationFn: (action: 'retire' | 'replace') => request(`admin/practice-help/${entry.id}`, {
      method: 'PATCH', body: { action, reason, ...(action === 'replace' ? { response } : {}) },
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['saved-practice-help', questionId] }),
  });
  return <details>
    <summary>{actions[entry.action]} · {entry.active ? entry.status : 'Retired'} · {entry.deliveries} deliveries</summary>
    <p>{entry.partLabel ? `Part ${entry.partLabel} · ` : ''}Revision {entry.revision ?? 'unknown'} · {entry.model ?? (entry.status === 'edited' ? 'Admin edited' : 'Model pending')} · {entry.policy} · {new Date(entry.createdAt).toLocaleString()}</p>
    {entry.status === 'interrupted' && <p>The provider outcome could not be confirmed. Check provider usage before retiring this entry.</p>}
    {entry.response && <TutorMessageContent content={entry.response} />}
    {entry.active && entry.status !== 'generating' && <div className="stack">
      <label>Replacement text<textarea value={response} maxLength={2400} onChange={event => setResponse(event.target.value)} /></label>
      <label>Reason<input value={reason} maxLength={1000} onChange={event => setReason(event.target.value)} /></label>
      <div className="button-row">
        <Button type="button" disabled={!reason.trim() || !response.trim() || review.isPending} onClick={() => review.mutate('replace')}>Save replacement</Button>
        <Button type="button" variant="outline" disabled={!reason.trim() || review.isPending} onClick={() => review.mutate('retire')}>Retire and regenerate on next request</Button>
      </div>
    </div>}
    {review.error && <p role="alert">{errorMessage(review.error)}</p>}
  </details>;
}
