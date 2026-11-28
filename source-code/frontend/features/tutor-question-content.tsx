import { tutorQuestionTextBlocks } from '@/lib/tutor-question-format';

export function TutorQuestionContent({ content }: { content: string }) {
  return tutorQuestionTextBlocks(content).map((block, index) => {
    if (block.kind === 'text') {
      return block.text.trim() ? (
        <div className="tutor-message-copy" key={index}>
          {block.text.trim().split(/\n\s*\n/).map((paragraph, position) => (
            <p key={position} style={{ whiteSpace: 'pre-line' }}>{paragraph}</p>
          ))}
        </div>
      ) : null;
    }
    const hasOptionLabels = /^(?:row|option)$/i.test(block.header[0]);
    return (
      <div className="admin-table-wrap" key={index}>
        <table className="admin-table" aria-label={hasOptionLabels ? 'Answer options' : 'Question data'}>
          <thead><tr>{block.header.map((cell, column) => <th key={column} scope="col">{cell}</th>)}</tr></thead>
          <tbody>{block.rows.map((row, position) => (
            <tr key={position}>{row.map((cell, column) => hasOptionLabels && column === 0
              ? <th key={column} scope="row">{cell}</th>
              : <td key={column}>{cell}</td>)}</tr>
          ))}</tbody>
        </table>
      </div>
    );
  });
}
