import { useState } from 'react';
import { Button } from '@/components/ui/button';

const pageSizes = [10, 25, 50, 100];

export function useAccountTablePagination(total: number, filter: string) {
  const [pageSize, setPageSize] = useState(10);
  const [position, setPosition] = useState({ filter, page: 1 });
  const lastPage = Math.max(1, Math.ceil(total / pageSize));
  const page = position.filter === filter ? Math.min(position.page, lastPage) : 1;
  const start = (page - 1) * pageSize;
  return {
    total, page, pageSize, lastPage, start, end: Math.min(start + pageSize, total),
    go: (page: number) => setPosition({ filter, page }),
    resize: (size: number) => {
      setPageSize(size);
      setPosition({ filter, page: 1 });
    },
  };
}

export function AccountTablePagination({ pagination }: {
  pagination: ReturnType<typeof useAccountTablePagination>;
}) {
  const { total, page, pageSize, lastPage, start, end, go, resize } = pagination;
  return (
    <nav className="table-pagination" aria-label="Account table pagination">
      <output className="table-pagination-count">
        <strong>{end - start} {end - start === 1 ? 'row' : 'rows'} shown</strong>
        {total > 0 && <span>{start + 1}–{end} of {total} accounts</span>}
      </output>
      <label>Rows per page
        <select value={pageSize} onChange={(event) => resize(Number(event.target.value))}>
          {pageSizes.map((size) => <option key={size} value={size}>{size}</option>)}
        </select>
      </label>
      <div className="table-pagination-actions">
        <Button type="button" variant="outline" disabled={page <= 1} onClick={() => go(page - 1)}>Previous page</Button>
        <span>Page {page} of {lastPage}</span>
        <Button type="button" variant="outline" disabled={page >= lastPage} onClick={() => go(page + 1)}>Next page</Button>
      </div>
    </nav>
  );
}
