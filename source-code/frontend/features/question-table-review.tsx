import { Button } from '@/components/ui/button';
import type { QuestionTable } from '@/api/assessments/official-paper-review.api';

export function QuestionTableReview({ tables, onChange }: {
  tables?: QuestionTable[];
  onChange: (tables: QuestionTable[]) => void;
}) {
  if (!tables?.length) return null;

  return <section className="stack" aria-label="Question tables">
    <h3>Question tables</h3>
    <p>Compare each header and cell with the original PDF. Leave answer blanks empty. Keep the original table transcription in the wording so AKURU can place the reviewed table correctly.</p>
    {tables.map((table, index) => {
      const update = (next: QuestionTable) => onChange(tables.map((item, i) => i === index ? next : item));
      return <fieldset className="panel stack" key={`${table.page}-${table.bounds.x0}-${table.bounds.y0}`}>
        <legend>PDF page {table.page} · {table.status === 'approved' ? 'Reviewed' : 'Needs review'}</legend>
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label={`Extracted table on PDF page ${table.page}`}>
            <thead><tr>{table.headers.map((cell, column) => <th scope="col" key={column}>
              <input aria-label={`Column ${column + 1} heading`} value={cell} maxLength={500}
                onChange={event => update({ ...table, status: 'proposed',
                  headers: table.headers.map((value, i) => i === column ? event.target.value : value) })} />
            </th>)}</tr></thead>
            <tbody>{table.rows.map((row, rowIndex) => <tr key={rowIndex}>
              {row.map((cell, column) => <td key={column}>
                <input aria-label={`Row ${rowIndex + 1}, column ${column + 1}`} value={cell} maxLength={500}
                  onChange={event => update({ ...table, status: 'proposed', rows: table.rows.map((values, i) =>
                    i === rowIndex ? values.map((value, j) => j === column ? event.target.value : value) : values) })} />
              </td>)}
            </tr>)}</tbody>
          </table>
        </div>
        <div className="row">
          <Button type="button" variant="outline" onClick={() => update({
            ...table, status: table.status === 'approved' ? 'proposed' : 'approved',
          })}>{table.status === 'approved' ? 'Mark as needing review' : 'Confirm table matches the source'}</Button>
          <Button type="button" variant="outline" onClick={() => {
            if (window.confirm('Remove this structured table proposal? Attach a reviewed table crop if the question still refers to the table.')) {
              onChange(tables.filter((_, i) => i !== index));
            }
          }}>Use a source crop instead</Button>
        </div>
      </fieldset>;
    })}
  </section>;
}
