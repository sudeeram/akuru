import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { api, errorMessage, type State } from '@/api';
import { courseOptions } from '@/lib/course-enrolment';
import { Button } from '@/components/ui/button';

type Readiness = {
  topics: {
    topicRef: string; code: string; title: string; group: string;
    flashcardsReleased: boolean; retrievalChecked: boolean; publishedQuestionMapped: boolean;
  }[];
};

export function CourseReadiness({ data, refresh }: { data: State; refresh: () => Promise<void> }) {
  const [course, setCourse] = useState('igcse');
  const [subjectSelection, setSubject] = useState('');
  const [offering, setOffering] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const options = data.catalog.courseSubjects?.[course] ?? [];
  const subject = options.includes(subjectSelection) ? subjectSelection : options[0];
  const query = useQuery({
    queryKey: ['course-readiness', data.user.id, course, subject],
    queryFn: () => api<Readiness>(`admin/course-readiness/${course}/${subject}`),
    enabled: !!subject,
  });
  return (
    <section className="panel stack">
      <h2>Published course topics</h2>
      <div className="two-cols">
        <label>Course<select value={course} onChange={(event) => { setCourse(event.target.value); setOffering(''); setError(''); }}>
          {courseOptions.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select></label>
        <label>Subject<select value={subject ?? ''} onChange={(event) => setSubject(event.target.value)}>
          {!subject && <option value="">No subjects offered</option>}
          {data.subjects.filter((item) => options.includes(item.id)).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
      </div>
      {query.error && <p role="alert">{errorMessage(query.error)}</p>}
      {query.data && (query.data.topics.length > 0 ? (
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="Published course topic readiness">
            <thead><tr><th>Published topic</th><th>Retrieval preflight</th><th>Flashcards</th><th>Exam question mapping</th></tr></thead>
            <tbody>{query.data.topics.map((item) => (
              <tr key={item.topicRef}>
                <td>{item.group} · {item.code} {item.title}</td>
                <td>{item.retrievalChecked ? 'Passed' : 'Needs a passing check'}</td>
                <td>{item.flashcardsReleased ? 'Deck released' : 'No released deck'}</td>
                <td>{item.publishedQuestionMapped ? 'Published question mapped' : 'No published question mapped'}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p>Publish textbook topics for this course and subject to make them available.</p>)}
      {data.subjects.some((item) => !options.includes(item.id)) && (
        <form className="stack" onSubmit={async (event) => {
          event.preventDefault();
          setSaving(true);
          setError('');
          try {
            await api(`admin/course-subjects/${course}/${offering}`, {});
            setOffering('');
            await refresh();
          } catch (caught) { setError(errorMessage(caught)); }
          finally { setSaving(false); }
        }}>
          <label>Offer another subject<select required value={offering} onChange={(event) => setOffering(event.target.value)}>
            <option value="">Choose a subject</option>
            {data.subjects.filter((item) => !options.includes(item.id)).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          <div><Button type="submit" disabled={saving || !offering}>Add subject to course</Button></div>
          {error && <p role="alert">{error}</p>}
        </form>
      )}
    </section>
  );
}
