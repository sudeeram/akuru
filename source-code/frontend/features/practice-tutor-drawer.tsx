'use client';
import { TutorVisualAid } from './tutor-visual-aid';

import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, errorMessage, type TutorAgentReply } from '@/api';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet';
import { refreshStudentWallet } from '@/lib/query-client';
import { TutorAnswerBasis, TutorChatAvatar, TutorMessageContent, TutorTextbookEvidence } from './tutor-chat-elements';

type Turn = { ref: string; role: 'student' | 'assistant'; content: string; reply: TutorAgentReply | null };
const starters = ['How does this question connect to what I’ve learned?', 'Can you explain the concepts behind this question?'];

export function PracticeTutorDrawer({ setRef, busy, onOpen }: { setRef: string; busy: boolean; onOpen: () => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const feed = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const followLatest = useRef(true);
  const pending = useRef<{ message: string; requestKey: string } | null>(null);
  const client = useQueryClient();
  const key = ['practice-tutor', setRef];
  const path = `practice/tutor/${encodeURIComponent(setRef)}`;
  const history = useQuery({ queryKey: key, enabled: open, queryFn: () => api<{ turns: Turn[] }>(path) });
  const send = useMutation({
    mutationFn: (message: string) => {
      if (pending.current?.message !== message) pending.current = { message, requestKey: crypto.randomUUID() };
      return api<TutorAgentReply>(`${path}/turns`, pending.current);
    },
    onSuccess: async () => {
      pending.current = null;
      setDraft('');
      refreshStudentWallet();
      await client.invalidateQueries({ queryKey: key });
    },
    onError: () => {
      refreshStudentWallet();
      void client.invalidateQueries({ queryKey: key });
    },
  });
  useEffect(() => {
    const list = feed.current;
    if (open && list && followLatest.current) list.scrollTop = list.scrollHeight;
  }, [open, history.data, send.isPending]);
  return <Sheet open={open} onOpenChange={next => {
    if (next) { followLatest.current = true; onOpen(); }
    setOpen(next);
  }}>
    <SheetTrigger render={<Button type="button" variant="outline" size="icon" disabled={busy}
      aria-label="Ask Tutor about this question" title="Ask Tutor about this question" />}>
      <TutorChatAvatar name="AKURU Tutor" size={26} />
    </SheetTrigger>
    <SheetContent initialFocus={composer} className="data-[side=right]:w-full data-[side=right]:sm:max-w-none data-[side=right]:md:w-1/2 data-[side=right]:xl:w-1/3">
      <SheetHeader>
        <SheetTitle>AKURU Tutor</SheetTitle>
        <SheetDescription>How can I help you with this question?</SheetDescription>
      </SheetHeader>
      <div ref={feed} className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4" role="log"
        aria-label="Practice Tutor conversation" onScroll={event => {
          const list = event.currentTarget;
          followLatest.current = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
        }}>
        {history.isPending && <output>Loading conversation…</output>}
        {history.error && <p role="alert">{errorMessage(history.error)}</p>}
        {history.data?.turns.map(turn => <article key={turn.ref} className="panel">
          <strong>{turn.role === 'student' ? 'You' : 'AKURU Tutor'}</strong>
          <TutorAnswerBasis basis={turn.reply?.answerBasis} />
          {turn.role === 'student' ? <p className="whitespace-pre-wrap">{turn.content}</p>
            : <TutorMessageContent content={turn.content} />}
          {turn.reply && <TutorTextbookEvidence sourceCount={turn.reply.citations?.length ?? 0}
            visualCount={turn.reply.visuals?.length ?? 0}>
            {turn.reply.citations?.map(citation => <div key={citation.citationRef}>
              <strong>{citation.textbookTitle} · {citation.pageReference}</strong>
              <blockquote>{citation.passage}</blockquote>
            </div>)}
            {turn.reply.visuals?.map(visual => <TutorVisualAid key={visual.contentUrl || visual.title} visual={visual} />)}
          </TutorTextbookEvidence>}
        </article>)}
        {send.isPending && <output>AKURU Tutor is preparing a reply…</output>}
      </div>
      <form className="grid gap-2 p-4" onSubmit={event => {
        event.preventDefault();
        if (draft.trim() && !send.isPending && history.data) send.mutate(draft.trim());
      }}>
        {!history.data?.turns.length && <div className="flex flex-wrap gap-2">
          {starters.map(prompt => <Button type="button" key={prompt} variant="outline" disabled={send.isPending}
            className="h-auto whitespace-normal text-left" onClick={() => { setDraft(prompt); composer.current?.focus(); }}>
            {prompt}
          </Button>)}
        </div>}
        <label htmlFor="practice-tutor-message">Your question</label>
        <textarea id="practice-tutor-message" ref={composer} rows={3} maxLength={8000} value={draft} disabled={send.isPending}
          onChange={event => setDraft(event.target.value)} />
        {send.error && <p role="alert">{errorMessage(send.error)}</p>}
        <Button type="submit" disabled={!draft.trim() || send.isPending || !history.data}>Send</Button>
      </form>
    </SheetContent>
  </Sheet>;
}
