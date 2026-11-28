import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, errorMessage } from '@/api';

const groups = [
  { label: 'Overview', links: { progress: 'My progress', plan: 'Study plan' } },
  { label: 'Learning', links: { subjects: 'My subjects', textbooks: 'Textbooks', flashcards: 'Flashcards', exams: 'Mock exams' } },
  { label: 'Account', links: { community: 'Community' } },
];

export function StudentNavigationSettings({ actor }: { actor: string }) {
  const client = useQueryClient();
  const queryKey = ['admin-student-navigation', actor];
  const settings = useQuery({
    queryKey,
    queryFn: () => api<Record<string, boolean>>('admin/student-navigation'),
  });
  const save = useMutation({
    mutationFn: ({ link, visible }: { link: string; visible: boolean }) =>
      api<{ visible: boolean }>(`admin/student-navigation/${link}`, { visible }),
    onSuccess: (result, { link }) => {
      client.setQueryData<Record<string, boolean>>(queryKey, current => ({ ...current, [link]: result.visible }));
      return client.invalidateQueries({ queryKey });
    },
  });

  return <section className="panel coin-workspace stack" aria-labelledby="student-navigation-heading">
    <header>
      <h2 id="student-navigation-heading">Student navigation</h2>
      <p>Choose which links regular Students see in their menu. Premier Students see every link, and saved links continue to work.</p>
    </header>
    {settings.isPending && <output>Loading navigation settings…</output>}
    {settings.error && <p className="error" role="alert">{errorMessage(settings.error)}</p>}
    {settings.data && <div className="coin-audience-grid">
      {groups.map(({ label, links }) => <fieldset key={label} className="stack" disabled={save.isPending}>
        <legend>{label}</legend>
        {Object.entries(links).map(([link, title]) => <label key={link} className="row">
          <input type="checkbox" checked={settings.data[link] !== false}
            onChange={event => save.mutate({ link, visible: event.target.checked })} />
          {title}
        </label>)}
      </fieldset>)}
    </div>}
    {save.isError && <p className="error" role="alert">{errorMessage(save.error)}</p>}
    {save.isPending && <output>Saving navigation setting…</output>}
    {save.isSuccess && <output>Navigation setting saved.</output>}
  </section>;
}
