'use client';
import { subjectAccent } from '@/lib/subject-accent';
import { StatusBadge } from '@/components/portal/badges';
import {
  BookOpen,
  Calculator,
  FlaskConical,
  Monitor,
  Feather,
} from 'lucide-react';
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/components/ui/select';
import { PageHeader, EmptyState } from '@/components/portal/dashboard-widgets';
import { Progress } from '@/components/ui/progress';
import type { Subject, State, Student, Attempt } from '@/api';
export const subjectIcons: Record<string, typeof BookOpen> = {
  maths: Calculator,
  science: FlaskConical,
  english: Feather,
  ict: Monitor,
};
export function SubjectIcon({ subject }: { subject: Subject }) {
  const Icon = subjectIcons[subject.id] || BookOpen;
  return (
    <span className="subject-icon" data-accent={subjectAccent(subject.id)}>
      <Icon size={23} />
    </span>
  );
}
export function Heading({
  eyebrow,
  title,
  children,
  action,
}: {
  eyebrow?: string;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <PageHeader
      eyebrow={eyebrow}
      title={title}
      description={children}
      action={action}
    />
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return <EmptyState title={title} description={children} />;
}

export function Picker({
  label,
  value,
  onChange,
  options,
  disabled,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
  disabled?: boolean;
  placeholder?: string;
}) {
  return (
    <div className="picker">
      <label>{label}</label>
      <Select
        value={options.length ? value : null}
        disabled={disabled}
        onValueChange={(v) => v !== null && onChange(String(v))}
        items={Object.fromEntries(options.map((o) => [o.value, o.label]))}
      >
        <SelectTrigger aria-label={label}>
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
export type FeatureProps = {
  data: State;
  child: Student;
  subject: string;
  setSubject: (id: string) => void;
  refresh: () => Promise<void>;
  notify: (s: string) => void;
  go: (view: string, subject?: string, assignmentId?: string) => void;
  selected: string;
  setSelected: (id: string) => void;
};
export function Status({ status }: { status: string }) {
  return (
    <StatusBadge
      status={status}
      label={
        status === 'checked'
          ? 'Answer checked'
          : status === 'reviewed'
            ? 'Parent reviewed'
            : undefined
      }
    />
  );
}
export function Evidence({ attempts }: { attempts: Attempt[] }) {
  const checked = attempts.filter((a) => a.mark !== null);
  const possible = checked.reduce((n, a) => n + a.maxMarks, 0);
  const earned = checked.reduce((n, a) => n + (a.mark || 0), 0);
  return (
    <>
      <div className="spread small">
        <span>Marks on assessed attempts</span>
        <strong>
          {possible ? `${earned} / ${possible}` : 'No assessed attempts'}
        </strong>
      </div>
      <Progress
        value={possible ? (100 * earned) / possible : 0}
        className="evidence-progress"
      />
    </>
  );
}
