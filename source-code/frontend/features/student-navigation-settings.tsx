import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, errorMessage } from '@/api';
import { Switch } from '@/components/ui/switch';

const groups = [
  { label: 'Overview', links: { progress: 'My progress', plan: 'Study plan' } },
  { label: 'Learning', links: { subjects: 'My subjects', textbooks: 'Textbooks', flashcards: 'Flashcards', exams: 'Mock exams' } },
  { label: 'Account', links: { community: 'Community' } },
];

export function StudentNavigationSettings({ actor }: { actor: string }) {
  const client = useQueryClient();
  const [category, setCategory] = useState('student');
  const queryKey = ['admin-student-navigation', actor, category];
  const settings = useQuery({
    queryKey,
    queryFn: () => api<Record<string, boolean>>(`admin/student-navigation?category=${category}`),
  });
  const save = useMutation({
    mutationFn: ({ link, visible }: { link: string; visible: boolean }) =>
      api<{ visible: boolean }>(`admin/student-navigation/${link}?category=${category}`, { visible }),
    onSuccess: (result, { link }) => {
      client.setQueryData<Record<string, boolean>>(queryKey, current => ({ ...current, [link]: result.visible }));
      return client.invalidateQueries({ queryKey });
    },
  });

  return <section className="panel student-navigation-settings" aria-labelledby="student-navigation-heading">
    <header>
      <h2 id="student-navigation-heading">Student navigation</h2>
      <p>Choose which links each student category sees in its menu. Saved links continue to work.</p>
    </header>
    <label>Student category
      <select value={category} disabled={save.isPending} onChange={event => setCategory(event.target.value)}>
        <option value="student">Students</option><option value="premier">Premier Students</option>
      </select>
    </label>
    {settings.isPending && <output>Loading navigation settings…</output>}
    {settings.error && <p className="error" role="alert">{errorMessage(settings.error)}</p>}
    {settings.data && <div className="student-navigation-groups">
      {groups.map(({ label, links }) => <fieldset key={label} disabled={save.isPending}>
        <legend>{label}</legend>
        {Object.entries(links).map(([link, title]) => {
          const id = `student-navigation-${link}`;
          return <div key={link} className="student-navigation-setting">
            <label htmlFor={id}>{title}</label>
            <Switch id={id}
              checked={settings.data[link] !== false}
              disabled={save.isPending}
              onCheckedChange={visible => save.mutate({ link, visible })}
            />
          </div>;
        })}
      </fieldset>)}
    </div>}
    {save.isError && <p className="error" role="alert">{errorMessage(save.error)}</p>}
    {save.isPending && <output>Saving navigation setting…</output>}
    {save.isSuccess && <output>Navigation setting saved.</output>}
  </section>;
}
