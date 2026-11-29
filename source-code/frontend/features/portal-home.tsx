'use client';
import { learnerLevel } from '@/lib/course-enrolment';
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  ClipboardCheck,
  Library,
  TrendingUp,
} from 'lucide-react';
import type { State, Student } from '@/api';
import { Button } from '@/components/ui/button';
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts';
import { ProfileBanner } from './account-profile';
import {
  ActivityTimeline,
  AssignmentList,
  ChildSwitcher,
  DashboardCard,
  MetricCard,
  PageHeader,
  StudentSummaryCard,
  SubjectProgressCard,
} from '@/components/portal/dashboard-widgets';
import { learnerSummary, markedScore } from '@/lib/dashboard-summary';
type HomeProps = {
  data: State;
  child: Student;
  go: (view: string, subject?: string, assignmentId?: string) => void;
};
const subjectName = (data: State, id: string) =>
  data.subjects.find((subject) => subject.id === id)?.name ?? id;

function LearningOverview({
  data,
  child,
  go,
  parent,
}: HomeProps & { parent: boolean }) {
  const summary = learnerSummary(data.attempts, data.assignments, child.id);
  return (
    <div className={parent ? "ak-dashboard-columns" : undefined}>
      <div className="ak-stack">
        <DashboardCard
          title={parent ? 'Subject performance' : 'My subjects'}
          description="Marks from checked or reviewed practice · not a mastery estimate"
          action={
            <Button
              variant="ghost"
              size="sm"
              onClick={() => go(parent ? 'progress' : 'subjects')}
            >
              View all <ArrowRight size={14} />
            </Button>
          }
        >
          <div className="ak-subject-grid">
            {child.subjects.map((id) => (
              <SubjectProgressCard
                key={id}
                subjectId={id}
                title={subjectName(data, id)}
                description={child.courses[id]?.level ?? child.level}
                value={markedScore(summary.attempts, id)}
                label="Checked practice marks"
                onOpen={() => go(parent ? 'progress' : 'subjects', id)}
              />
            ))}
          </div>
          {!child.subjects.length && (
            <p>Your subjects will appear after your account is configured.</p>
          )}
        </DashboardCard>
        <DashboardCard title="Recent learning">
          <ActivityTimeline
            items={summary.recent.map((item) => ({
              id: item.id,
              title: item.title,
              detail: `${subjectName(data, item.subject)} · ${item.status === 'needs-review' ? 'Awaiting review' : item.status.replaceAll('-', ' ')}`,
              date: new Date(item.createdAt).toLocaleDateString(),
            }))}
          />
        </DashboardCard>
      </div>
      {parent && <div className="ak-stack">
        <DashboardCard
          title="Up next"
          description="Open assignments, earliest due first"
          action={<Button variant="ghost" size="sm" onClick={() => go('assignments')}>View all <ArrowRight size={14} /></Button>}
        >
          <AssignmentList
            items={summary.assignments.slice(0, 4).map((item) => ({
              ...item,
              subject: subjectName(data, item.subject),
              due: `Due ${item.due}`,
              status: 'Assigned',
            }))}
            onOpen={() => go('assignments')}
          />
        </DashboardCard>
        <DashboardCard title="A little attention goes a long way">
          <p>
            {summary.pending.length
              ? `${summary.pending.length} ${summary.pending.length === 1 ? 'answer is' : 'answers are'} ready for your feedback.`
              : 'There are no answers awaiting your review for this learner.'}
          </p>
          <Button variant="outline" onClick={() => go('reviews')}>
            Assessment reviews <ArrowRight size={16} />
          </Button>
        </DashboardCard>
        <Button variant="outline" onClick={() => go('library')}>
          <Library size={17} /> Open learning library
        </Button>
      </div>}
    </div>
  );
}
export function ParentHome({
  data,
  child,
  go,
  choose,
}: HomeProps & { choose: (id: string) => void }) {
  const summary = learnerSummary(data.attempts, data.assignments, child.id);
  return (
    <div className="ak-live-home">
      <PageHeader
        eyebrow="FAMILY OVERVIEW"
        title="Your family, moving forward."
        description="A clear view of their learning, and where a little support can help."
        action={
          <Button onClick={() => go('assignments')}>
            Assign practice <ArrowRight size={16} />
          </Button>
        }
      />
      <div className="ak-dashboard-heading">
        <div>
          <h2>Your learner’s week</h2>
          <p>Choose a learner to see their assignments and recent work.</p>
        </div>
        <ChildSwitcher
          learners={data.students.map((item) => ({ ...item, grade: learnerLevel(item, data.catalog.courseOnlyEnrolment) }))}
          value={child.id}
          onChange={choose}
        />
      </div>
      <StudentSummaryCard
        avatar={child.avatar}
        name={child.name}
        grade={learnerLevel(child, data.catalog.courseOnlyEnrolment)}
        term=""
        subjects={child.subjects.map((id) => subjectName(data, id))}
        action={
          <Button variant="outline" onClick={() => go('students')}>
            View courses <ArrowRight size={16} />
          </Button>
        }
      />
      <div className="ak-metrics">
        <MetricCard
          label="Questions this week"
          value={summary.weekly.length}
          detail="Attempts since Monday"
          icon={ClipboardCheck}
        />
        <MetricCard
          label="Enrolled subjects"
          value={child.subjects.length}
          detail={learnerLevel(child, data.catalog.courseOnlyEnrolment)}
          icon={BookOpen}
          tone="violet"
        />
        <MetricCard
          label="Active assignments"
          value={summary.assignments.length}
          detail="For the selected learner"
          icon={CalendarDays}
          tone="amber"
        />
        <MetricCard
          label="Awaiting review"
          value={summary.pending.length}
          detail="Answers ready for feedback"
          icon={TrendingUp}
          tone="green"
        />
      </div>
      <LearningOverview data={data} child={child} go={go} parent />
    </div>
  );
}
export function StudentHome({ data, child, go, editAvatar }: HomeProps & { editAvatar: () => void }) {
  const summary = learnerSummary(data.attempts, data.assignments, child.id);
  const activity = data.todayActivity;
  const dateLabel = (value: string) => new Intl.DateTimeFormat(undefined, {
    month: 'short', day: 'numeric', timeZone: 'UTC',
  }).format(new Date(value));
  const practicedSubjects = Object.entries(activity?.subjectAttempts ?? {})
    .sort(([first], [second]) => subjectName(data, first).localeCompare(subjectName(data, second)));
  return (
    <div className="ak-live-home">
      <PageHeader
        eyebrow={`${learnerLevel(child, data.catalog.courseOnlyEnrolment).toUpperCase()} · YOUR LEARNING JOURNEY`}
        title={`Welcome back, ${child.name}.`}
        description="A fresh question. A new connection. A little more confidence."
        action={
          <Button variant="outline" onClick={() => go('plan')}>
            <CalendarDays size={16} /> Study plan
          </Button>
        }
      />
      <ProfileBanner data={data} showBot onEditAvatar={editAvatar} />
      <div className="ak-metrics">
        <MetricCard label="Experience points" icon={ClipboardCheck} tone="violet"
          value={activity ? `${activity.totalXp.toLocaleString()} XP` : '—'}
          detail="Daily XP · Last 7 days">
          {activity ? <>
            <div className="student-today-xp-chart">
              <ResponsiveContainer width="100%" height={96}>
                <LineChart data={activity.dailyXp} margin={{ top: 8, right: 14, bottom: 0, left: 14 }}
                  aria-label="Experience points earned each day over the last seven days">
                  <XAxis dataKey="date" tickFormatter={dateLabel} tickLine={false} axisLine={false}
                    interval="preserveStartEnd" fontSize={10} />
                  <Tooltip labelFormatter={(label) => dateLabel(String(label))} />
                  <Line dataKey="xp" name="XP" stroke="#7045b6" strokeWidth={2}
                    dot={{ r: 2 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <ul className="sr-only" aria-label="Daily XP totals">
              {activity.dailyXp.map(({ date, xp }) => <li key={date}>{dateLabel(date)}: {xp} XP</li>)}
            </ul>
          </> : <p>XP history is unavailable.</p>}
        </MetricCard>
        <MetricCard label="Subjects explored last 7 days" icon={BookOpen} tone="blue"
          value={activity ? practicedSubjects.length : '—'} detail="Guided Tutor practice">
          {!activity ? <p>Practice history is unavailable.</p> : practicedSubjects.length ? (
            <ul className="student-today-subject-attempts">
              {practicedSubjects.map(([id, count]) => (
                <li key={id}><b>{subjectName(data, id)}</b>
                  <span>{count} {count === 1 ? 'attempt' : 'attempts'}</span></li>
              ))}
            </ul>
          ) : <p>No Guided Tutor practice recorded in this period.</p>}
        </MetricCard>
        <MetricCard
          label="Assignments open"
          value={summary.assignments.length}
          detail="Your next learning steps"
          icon={CalendarDays}
          tone="amber"
        />
        <MetricCard
          label="Assignments completed"
          value={summary.completed}
          detail={`${summary.totalAssignments} assigned in total`}
          icon={TrendingUp}
          tone="green"
        />
      </div>
      <LearningOverview data={data} child={child} go={go} parent={false} />
    </div>
  );
}
