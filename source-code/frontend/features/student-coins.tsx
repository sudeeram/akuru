import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouterState } from '@tanstack/react-router';
import { useState, type SyntheticEvent } from 'react';
import { Coins, Star } from 'lucide-react';
import { api, errorMessage, type State } from '@/api';
import { courseOptions } from '@/lib/course-enrolment';
import { studentWalletQueryKey } from '@/lib/query-client';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { FilterToolbar } from '@/components/portal/workspace';
import { AccountTablePagination, useAccountTablePagination } from '@/components/portal/account-table-pagination';
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from '@/components/ui/combobox';

type Wallet = {
  balance: number;
  percent: number;
  expiresAt: string | null;
  expired: boolean;
  textTokens: number;
  usageByFeature?: Record<string, { coins: number; units: number }>;
  features: Record<string, boolean>;
  navigation?: Record<string, boolean>;
  xp?: number;
};
type Learner = {
  ref: string;
  id: string;
  name: string;
  username: string;
  role: 'parent' | 'student';
  premier?: boolean;
  wallet?: Wallet;
};
type DirectoryAccount = Pick<Learner, 'ref' | 'name' | 'username'> & {
  role: 'parent' | 'student';
  active: boolean;
  lastLoginAt: string | null;
  course: string | null;
  subjectCount: number;
};

type Assignment = {
  student: string;
  actor: string;
  coins: number;
  amount?: string;
  currency?: string;
  usdValue?: string | null;
  assignedAt: string;
};
type Audience = 'off' | 'premier' | 'all';

const date = (value: string | null) =>
  value ? new Date(value).toLocaleString() : 'No expiry yet';

export function useStudentWallet(actorId: string | undefined) {
  return useQuery({
    queryKey: [...studentWalletQueryKey, actorId],
    queryFn: () => api<Wallet>('student/ai-coins'),
    enabled: !!actorId,
    refetchInterval: 15_000,
    refetchOnWindowFocus: 'always',
  });
}

const walletTimestamp = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'medium',
  timeZone: 'Asia/Colombo',
});

export function StudentRewards({ wallet, updatedAt }: { wallet: Wallet; updatedAt: number }) {
  return <div className="student-rewards" aria-label="Student rewards">
    <StudentCoinIndicator wallet={wallet} updatedAt={updatedAt} />
    <span className="student-xp" title="Lifetime experience points">
      <Star aria-hidden="true" className="student-reward-icon student-reward-icon--xp" />
      <span><strong>{(wallet.xp ?? 0).toLocaleString()}</strong> XP</span>
    </span>
  </div>;
}

function StudentCoinIndicator({ wallet, updatedAt }: { wallet: Wallet; updatedAt: number }) {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const percent = Math.floor(wallet.percent);
  const color = wallet.percent < 10 ? '#ad2435' : wallet.percent < 20 ? '#a65c00' : '#08774c';
  return (
    <Popover key={pathname}>
      <PopoverTrigger className="coin-indicator-trigger" aria-label={`AI Coins, ${percent}% available`}>
        <span className="coin-ring" style={{ background: `conic-gradient(${color} ${wallet.percent}%, #d6dbe2 0)` }}>
          <span>{percent}%</span>
        </span>
        <Coins aria-hidden="true" className="student-reward-icon student-reward-icon--coins" />
        <span>AI Coins</span>
      </PopoverTrigger>
      <PopoverContent align="end" className="coin-indicator-detail" aria-label="AI Coins details">
        <strong>{wallet.balance.toLocaleString()} coins available</strong>
        <span>{wallet.textTokens.toLocaleString()} text tokens used</span>
        <span title="Sri Lanka time">
          {wallet.expiresAt ? <>
            {wallet.expired ? 'Expired' : 'Expires'}{' '}
            <time dateTime={wallet.expiresAt}>{walletTimestamp.format(new Date(wallet.expiresAt))}</time>
          </> : 'No expiry yet'}
        </span>
        {updatedAt > 0 && (
          <span title="Sri Lanka time">
            Last updated <time dateTime={new Date(updatedAt).toISOString()}>{walletTimestamp.format(updatedAt)}</time>
          </span>
        )}
      </PopoverContent>
    </Popover>
  );
}

function formatCoinCost(value: string | null, scale = 1) {
  if (value === null) return 'No priced usage';
  return new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD', maximumFractionDigits: 4,
  }).format(Number(value) * scale);
}

export function StaffCoinWorkspace({ actor, admin, accountsOnly = false, catalogue }: {
  actor: string;
  admin: boolean;
  accountsOnly?: boolean;
  catalogue?: State['catalog'];
}) {
  const client = useQueryClient();
  const [selection, setSelection] = useState('');
  const [supportRef, setSupportRef] = useState('');
  const [historyPage, setHistoryPage] = useState(0);
  const [directorySearch, setDirectorySearch] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [temporaryPassword, setTemporaryPassword] = useState('');
  const [allocationId, setAllocationId] = useState(() => crypto.randomUUID());
  const [createRole, setCreateRole] = useState('parent');
  const [familyCourse, setFamilyCourse] = useState('igcse');
  const [costFilters, setCostFilters] = useState('');
  const key = ['staff-coins', actor];
  const learners = useQuery({
    queryKey: [...key, 'learners'],
    queryFn: () => api<Learner[]>('staff/learners'),
  });
  const directory = useQuery({
    queryKey: [...key, 'account-directory'],
    queryFn: () => api<DirectoryAccount[]>('staff/account-directory'),
    enabled: !admin,
  });
  const directoryRows = directory.data?.filter(({ name, username, role, course }) =>
    `${name} ${username} ${role} ${course ?? ''}`.toLowerCase().includes(directorySearch.trim().toLowerCase()),
  );
  const directoryPagination = useAccountTablePagination(directoryRows?.length ?? 0, directorySearch);
  const supportAccount = learners.data?.find((learner) => learner.ref === supportRef);
  const historyStudent = admin ? selection : '';
  const assignments = useQuery({
    queryKey: [...key, 'assignments', historyStudent, historyPage],
    queryFn: () => api<Assignment[]>(`staff/ai-coins?student=${encodeURIComponent(historyStudent)}&offset=${historyPage * 50}`),
    enabled: !accountsOnly,
  });
  const audiences = useQuery({
    queryKey: [...key, 'audiences'],
    queryFn: () => api<Record<string, Audience>>('admin/student-feature-audiences'),
    enabled: admin && !accountsOnly,
  });
  const costs = useQuery({
    queryKey: [...key, 'costs', costFilters],
    queryFn: () => api<{
      usdPer100Coins: string | null;
      textTokensPerCoin?: number;
      projectedTextUsdPer10000Coins?: string | null;
      attributedCoins: number;
      unknownEstimates: number;
      allocated: number;
      spent: number;
      expiredUnused: number;
      studentInvocations: number;
      staffOrPlatformInvocations: number;
      inputTokens: number;
      outputTokens: number;
      failedRouterAttemptsWithUnknownCost: number;
      attributedUsd: string;
      unchargedUsd: string;
      partiallyPricedUsd: string;
      perStudent: {
        studentRef: string;
        name: string;
        projectedTextUsdPer10000Coins?: string | null;
        attributedCoins: number;
        usdPer100Coins: string | null;
      }[];
    }>(`admin/ai-coins/costs?${costFilters}`),
    enabled: admin && !accountsOnly,
  });
  const selected = learners.data?.find((learner) => learner.ref === selection);
  function selectAccount(ref: string) {
    setSelection(ref);
    if (admin) setHistoryPage(0);
  }

  async function save(action: () => Promise<unknown>, success: string) {
    setPending(true);
    setError('');
    setMessage('');
    setTemporaryPassword('');
    try {
      await action();
      setMessage(success);
      await client.invalidateQueries({ queryKey: key });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setPending(false);
    }
  }
  const submit = (event: SyntheticEvent<HTMLFormElement>, action: (form: FormData) => Promise<unknown>, success: string) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void save(() => action(form), success);
  };
  return (
    <div className={admin ? (accountsOnly ? 'panel coin-workspace coin-workspace-compact learner-coins-card' : 'coin-admin-workspace stack') : 'stack'}>
      <h2>{accountsOnly ? 'Learner AI Coins and category' : admin ? 'AI Coins' : 'Account support'}</h2>
      {(error || learners.error || assignments.error || costs.error || audiences.error) &&
        <p role="alert">{error || errorMessage(learners.error || assignments.error || costs.error || audiences.error)}</p>}
      {message && <output>{message}</output>}
      {!admin && <section className="panel coin-workspace">
        <h3>Learners & family accounts</h3>
        <FilterToolbar search={directorySearch} onSearch={setDirectorySearch}
          placeholder="Find learner or parent…" onClear={() => setDirectorySearch('')} />
        {directory.error && <p role="alert">{errorMessage(directory.error)}</p>}
        {directoryRows?.length ? (
          <div className="admin-table-wrap">
            <table className="admin-table" aria-label="Learners and family accounts">
              <thead><tr><th>Name</th><th>Role / learning context</th><th>Last login</th><th>Actions</th></tr></thead>
              <tbody>{directoryRows.slice(directoryPagination.start, directoryPagination.end).map((item) => (
                <tr key={item.ref}>
                  <td><strong>{item.name}</strong><br /><small>@{item.username}</small></td>
                  <td>
                    {item.role === 'parent' ? 'Parent' : `Student · ${item.course ?? 'Course not assigned'}`}
                    {item.role === 'student' && <><br /><small>{item.subjectCount} enrolled {item.subjectCount === 1 ? 'subject' : 'subjects'}</small></>}
                  </td>
                  <td>{item.lastLoginAt ? date(item.lastLoginAt) : 'Never signed in'}</td>
                  <td>{item.active ? (
                    <Button type="button" variant="outline" aria-label={`Open support for ${item.name}`}
                      onClick={() => {
                        setSupportRef(item.ref);
                        setTemporaryPassword('');
                      }}>
                      Open support
                    </Button>
                  ) : 'Inactive'}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : directory.data && <p>No accounts match this search.</p>}
        <AccountTablePagination pagination={directoryPagination} />
      {supportAccount && <>
        <form aria-label={`Support for ${supportAccount.name}`} className="family-name-form" key={supportAccount.ref} onSubmit={(event) => submit(event, (form) =>
          api(`staff/learners/${supportAccount.ref}/name`, { name: form.get('name') }), 'Name saved.')}>
          <label>Display name<input required name="name" defaultValue={supportAccount.name} maxLength={160} /></label>
          <button type="submit" disabled={pending}>Save name</button>
        </form>
        <button className="family-reset-button" type="button" disabled={pending} onClick={() => {
          if (!window.confirm(`Reset the password for ${supportAccount.username} and revoke active sessions?`)) return;
          void save(async () => {
            const result = await api<{ temporaryPassword: string }>(`staff/accounts/${supportAccount.ref}/reset-password`, { requestKey: crypto.randomUUID() });
            setTemporaryPassword(result.temporaryPassword);
          }, 'Password reset. Copy the temporary password now.');
        }}>Reset password</button>
        {temporaryPassword && <p><code>{temporaryPassword}</code> <button type="button" onClick={() => setTemporaryPassword('')}>Hide temporary password</button></p>}
      </>}
      </section>}
      <section className={accountsOnly ? 'learner-coins-controls' : 'panel coin-workspace'}>
        {!accountsOnly && <h3>Assign AI Coins</h3>}
      {accountsOnly ? (
        <div className="coin-student-picker">
          <label htmlFor="coin-student-search">Student</label>
          <Combobox
            items={learners.data?.filter((learner) => learner.role === 'student') ?? []}
            value={selected ?? null}
            itemToStringLabel={(learner) => `${learner.name} (${learner.username})`}
            isItemEqualToValue={(learner, value) => learner.ref === value.ref}
            onValueChange={(learner) => setSelection(learner?.ref ?? '')}
          >
            <ComboboxInput id="coin-student-search" placeholder="Search by name or username" showClear />
            <ComboboxContent>
              <ComboboxEmpty>No matching students</ComboboxEmpty>
              <ComboboxList>
                {(learner: Learner) => (
                  <ComboboxItem key={learner.ref} value={learner}>
                    {learner.name} ({learner.username})
                  </ComboboxItem>
                )}
              </ComboboxList>
            </ComboboxContent>
          </Combobox>
        </div>
      ) : (
        <label>{admin ? 'Learner or parent' : 'Student'}
          <select value={selection} onChange={(event) => selectAccount(event.target.value)}>
            <option value="">{admin ? 'All accounts' : 'Select a student'}</option>
            {learners.data?.filter((learner) => admin || learner.role === 'student').map((learner) => <option key={learner.ref} value={learner.ref}>{learner.name} ({learner.username})</option>)}
          </select>
        </label>
      )}
      {selected?.wallet && <>
        <p className={accountsOnly ? 'learner-coin-balance' : undefined}>
          <strong>{selected.wallet.balance.toLocaleString()} coins available</strong>
          {' · '}{selected.wallet.textTokens.toLocaleString()} text tokens used
          {' · '}{selected.wallet.expired ? 'Expired' : `Expires ${date(selected.wallet.expiresAt)}`}
        </p>
        {admin && selected.wallet.usageByFeature && Object.entries(selected.wallet.usageByFeature).map(([feature, usage]) =>
          <p key={feature}>{feature.replaceAll('_', ' ')} · {usage.coins} coins · {usage.units.toLocaleString()} {feature === 'tutor_voice' ? 'seconds' : 'tokens'}</p>)}
        {admin && <label className={accountsOnly ? 'learner-coin-category' : undefined}>Student category
          <select disabled={pending} value={selected.premier ? 'premier' : 'student'}
            onChange={(event) => { const premier = event.target.value === 'premier'; void save(() => api(`admin/learners/${selection}/premier`, { premier }), 'Category saved.'); }}>
            <option value="student">Student</option><option value="premier">Premier Student</option>
          </select>
        </label>}
        <form className="coin-allocation-form" key={selection} onSubmit={(event) => submit(event, async (form) => {
          await api(`staff/learners/${selection}/ai-coins`, {
            requestId: allocationId, coins: Number(form.get('coins')), amount: form.get('amount'), currency: form.get('currency'), usdValue: form.get('usdValue'),
          });
          setAllocationId(crypto.randomUUID());
        }, 'AI Coins assigned.')}>
          {accountsOnly && <h3>Assign AI Coins</h3>}
          <label>Coins<input required type="number" name="coins" min="1" max="1000000" /></label>
          <label>Financial value<input required type="number" name="amount" min="0.01" step="0.01" /></label>
          <label>Currency
            <select required name="currency" defaultValue="LKR">
              <option value="LKR">LKR</option>
              <option value="USD">USD</option>
            </select>
          </label>
          <label>USD value<input required type="number" name="usdValue" min="0.01" step="0.01" /></label>
          {accountsOnly
            ? <Button type="submit" disabled={pending}>Assign coins</Button>
            : <button type="submit" disabled={pending}>Assign coins</button>}
        </form>
      </>}
      </section>
      {!admin && <section className="panel coin-workspace">
      <h3>Create account</h3>
      <form
        className={createRole === 'student' ? 'family-account-form family-account-form-student' : 'family-account-form'}
        onSubmit={(event) => submit(event, async (form) => {
        const term = Number(form.get('term'));
        const grade = form.get('grade') === 'Grade 11' ? 'Grade 11' : 'Grade 10';
        await api('staff/accounts', {
          role: createRole, name: form.get('name'), username: form.get('username'), password: form.get('password'),
          ...(createRole === 'student' ? {
            parentId: form.get('parentId'), subjects: form.getAll('subjects'),
            ...(catalogue?.courseOnlyEnrolment ? { courseId: familyCourse } : {
              level: 'iGCSE', grade, term: `Term${term}`,
              progression: Array.from({ length: term }, (_, index) => `${grade}|Term${index + 1}`),
            }),
          } : {}),
        });
      }, 'Account created.')}>
        <label>Role<select value={createRole} onChange={(event) => setCreateRole(event.target.value)}>
          <option value="parent">Parent</option><option value="student">Student</option>
        </select></label>
        <label>Name<input required name="name" maxLength={160} /></label>
        <label>Username<input required name="username" minLength={3} maxLength={40} autoComplete="off" /></label>
        <label>Initial password<input required type="password" name="password" minLength={12} autoComplete="new-password" /></label>
        {createRole === 'student' && <>
          <label>Parent<select name="parentId" required>
            <option value="">Select Parent</option>
            {learners.data?.filter((learner) => learner.role === 'parent').map((learner) =>
              <option key={learner.ref} value={learner.id}>{learner.name}</option>)}
          </select></label>
          {catalogue?.courseOnlyEnrolment ? (
            <label>Course<select value={familyCourse} onChange={(event) => setFamilyCourse(event.target.value)}>
              {courseOptions.map((course) => <option key={course.value} value={course.value}>{course.label}</option>)}
            </select></label>
          ) : <>
            <label>Grade<select name="grade"><option>Grade 10</option><option>Grade 11</option></select></label>
            <label>Term<select name="term"><option>1</option><option>2</option><option>3</option></select></label>
          </>}
          <label>Enrolled subjects<select key={familyCourse} name="subjects" disabled={catalogue?.courseOnlyEnrolment && !catalogue.courseSubjects?.[familyCourse]?.length} required multiple size={4}>
            {Object.entries({ english: 'English', maths: 'Maths', ict: 'ICT', biology: 'Biology', chemistry: 'Chemistry', physics: 'Physics', french: 'French', 'human-biology': 'Human Biology' }).filter(([id]) => !catalogue?.courseOnlyEnrolment || catalogue.courseSubjects?.[familyCourse]?.includes(id)).map(([id, name]) =>
              <option key={id} value={id}>{name}</option>)}
          </select></label>
        </>}
        <button type="submit" disabled={pending}>Create account</button>
      </form></section>}
      {audiences.data && <section className="panel coin-workspace"><h3>Student feature audiences</h3>
        <div className="coin-audience-grid">
        {Object.entries(audiences.data).map(([feature, audience]) => <label key={feature}>
          {feature.replaceAll('_', ' ')}
          <select disabled={pending} value={audience}
            onChange={(event) => { const next = event.target.value; void save(() => api(`admin/student-feature-audiences/${feature}`, { audience: next }), 'Audience saved.'); }}>
            <option value="off">Off</option><option value="premier">Premier only</option><option value="all">All Students</option>
          </select>
        </label>)}
        </div>
      </section>}
      {!accountsOnly && <section className="panel coin-workspace"><h3>Allocation history</h3>
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="AI Coin allocation history">
            <thead>
              <tr>
                <th scope="col">Student</th>
                <th scope="col">Coins</th>
                <th scope="col">Value</th>
                {admin && <th scope="col">USD value</th>}
                <th scope="col">Assigned by</th>
                <th scope="col">Assigned at</th>
              </tr>
            </thead>
            <tbody>
              {assignments.data?.map((item, index) => (
                <tr key={`${item.assignedAt}-${index}`}>
                  <td><strong>{item.student}</strong></td>
                  <td>{item.coins.toLocaleString()}</td>
                  <td>{item.amount ? `${item.currency ?? ''} ${item.amount}` : '—'}</td>
                  {admin && <td>{item.usdValue ? `USD ${item.usdValue}` : 'Not recorded'}</td>}
                  <td>{item.actor}</td>
                  <td>{date(item.assignedAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {assignments.data?.length === 0 && <p>No allocations found on this page.</p>}
        <nav className="table-pagination" aria-label="Allocation history pagination">
          <div className="table-pagination-actions">
            <Button type="button" variant="outline" disabled={historyPage === 0 || assignments.isFetching}
              onClick={() => setHistoryPage(historyPage - 1)}>Previous page</Button>
            <span>Page {historyPage + 1}</span>
            <Button type="button" variant="outline" disabled={assignments.data?.length !== 50 || assignments.isFetching}
              onClick={() => setHistoryPage(historyPage + 1)}>Next page</Button>
          </div>
        </nav>
      </section>}
      {admin && !accountsOnly && <section className="panel coin-workspace coin-cost-report"><h3>Provider cost reconciliation</h3>
        <form className="coin-cost-filters" onSubmit={(event) => {
          event.preventDefault();
          const filters = new URLSearchParams();
          new FormData(event.currentTarget).forEach((value, name) => {
            if (typeof value === 'string' && value) filters.set(name, value);
          });
          setCostFilters(filters.toString());
        }}>
          <label>Feature<input name="feature" placeholder="tutoring" /></label>
          <label>Model<input name="model" /></label>
          <label>From<input name="since" type="date" /></label>
          <label>Before<input name="until" type="date" /></label>
          <button>Apply filters</button>
        </form>
        {costs.data && <>
          <p>The overall average is weighted by the coins charged for usage with a recorded cost. The text projection applies the current rate to recorded token counts while keeping historical charges intact.</p>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <caption>Estimated API cost per 10,000 AI Coins</caption>
              <thead><tr><th scope="col">Student</th><th scope="col">Coins with a cost estimate</th><th scope="col">USD per 10,000 coins</th>{costs.data.textTokensPerCoin && <th scope="col">Projected text cost at {costs.data.textTokensPerCoin} tokens per coin</th>}</tr></thead>
              <tbody>
                <tr>
                  <th scope="row">All students</th>
                  <td>{costs.data.attributedCoins.toLocaleString()}</td>
                  <td>{formatCoinCost(costs.data.usdPer100Coins, 100)}</td>
                  {costs.data.textTokensPerCoin && <td>{formatCoinCost(costs.data.projectedTextUsdPer10000Coins ?? null)}</td>}
                </tr>
                {(costs.data.perStudent ?? []).map((student) => <tr key={student.studentRef}>
                  <th scope="row">{student.name}</th>
                  <td>{student.attributedCoins.toLocaleString()}</td>
                  <td>{formatCoinCost(student.usdPer100Coins, 100)}</td>
                  {costs.data.textTokensPerCoin && <td>{formatCoinCost(student.projectedTextUsdPer10000Coins ?? null)}</td>}
                </tr>)}
              </tbody>
            </table>
          </div>
          <div className="coin-metric-groups">
            <CoinMetrics title="Coin activity" metrics={[
              ['Coins allocated', costs.data.allocated],
              ['Coins spent', costs.data.spent],
              ['Coins expired unused', costs.data.expiredUnused],
            ]} />
            <CoinMetrics title="API usage" metrics={[
              ['Student model calls', costs.data.studentInvocations],
              ['Staff or platform model calls', costs.data.staffOrPlatformInvocations],
              ['Input tokens', costs.data.inputTokens],
              ['Output tokens', costs.data.outputTokens],
            ]} />
            <CoinMetrics title="Cost tracking" metrics={[
              ['Coins with a cost estimate', costs.data.attributedCoins],
              ['Estimated cost matched to coins', formatCoinCost(costs.data.attributedUsd)],
              ['Estimated cost without a coin charge', formatCoinCost(costs.data.unchargedUsd)],
              ['Incomplete matched cost estimates', formatCoinCost(costs.data.partiallyPricedUsd ?? '0')],
              ['Model calls without a cost estimate', costs.data.unknownEstimates],
              ['Failed routing attempts with unknown cost', costs.data.failedRouterAttemptsWithUnknownCost],
            ]} />
          </div>
          {costs.data.unknownEstimates > 0 && <p>Some provider calls have no recorded USD estimate. The averages exclude usage without a complete recorded cost.</p>}
        </>}
      </section>}
    </div>
  );
}

function CoinMetrics({ title, metrics }: {
  title: string;
  metrics: [label: string, value: string | number][];
}) {
  return (
    <section className="coin-metric-group">
      <h4>{title}</h4>
      <dl>
        {metrics.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{typeof value === 'number' ? value.toLocaleString() : value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function CreateOperatorAccount({ accounts, refresh }: {
  accounts: State['accounts'];
  refresh: () => Promise<void>;
}) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function create(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setPending(true);
    setMessage('');
    setError('');
    try {
      await api('admin/accounts', {
        role: 'operator',
        name: fields.get('name'),
        username: fields.get('username'),
        password: fields.get('password'),
      });
      form.reset();
      setMessage('Operator account created.');
      await refresh();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel spaced coin-workspace">
      <h2>Operator accounts</h2>
      {accounts.length > 0 ? (
        <div className="admin-table-wrap">
          <table className="admin-table" aria-label="Existing Operator accounts">
            <thead><tr><th>Name</th><th>Username</th><th>Last sign-in</th></tr></thead>
            <tbody>
              {accounts.map((account) => (
                <tr key={account.publicRef}>
                  <td>{account.name}</td>
                  <td>{account.username}</td>
                  <td>{account.lastLoginAt ? date(account.lastLoginAt) : 'Never signed in'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p>No Operator accounts yet.</p>}
      <h3>Create Operator account</h3>
      <form className="operator-account-form" onSubmit={(event) => void create(event)}>
        <label>Name<input required name="name" maxLength={160} /></label>
        <label>Username<input required name="username" minLength={3} maxLength={40} autoComplete="off" /></label>
        <label>Initial password<input required type="password" name="password" minLength={12} autoComplete="new-password" /></label>
        <button type="submit" disabled={pending}>Create account</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {message && <output>{message}</output>}
    </section>
  );
}
