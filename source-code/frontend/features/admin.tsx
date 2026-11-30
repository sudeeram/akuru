'use client';
import { courseOptions, learnerLevel } from '@/lib/course-enrolment';
import { AccountTablePagination, useAccountTablePagination } from '@/components/portal/account-table-pagination';
import { CourseReadiness } from './course-readiness';
import { PilotFeedbackToggle } from './practice-feedback';
import { StudentNavigationSettings } from './student-navigation-settings';
import { CreateOperatorAccount, StaffCoinWorkspace } from './student-coins';
import {
  ExamDocumentWorkflow,
  useExamWorkflows,
} from './exam-document-workflow';
import { StudentAvatar } from '@/components/portal/student-avatar';
import { subjectAccent } from '@/lib/subject-accent';
import {
  MetadataBadge,
  ReviewBadge,
  StatusBadge,
} from '@/components/portal/badges';
import { useEffect, useState } from 'react';
import { BookOpen, ClipboardCheck, GraduationCap, Pencil, Search, Users } from 'lucide-react';
import { MetricCard } from '@/components/portal/dashboard-widgets';
import {
  FilterToolbar,
  EditorDrawer,
  AdvancedPanel,
  useWorkspaceGuard,
} from '@/components/portal/workspace';
import { useWorkspaceSearch } from '@/lib/use-workspace-search';
import Image from 'next/image';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Checkbox } from '@/components/ui/checkbox';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog';
import {
  api,
  errorMessage,
  getDocumentExtraction,
  createDocumentReviewRevision,
  getLatestDocumentJob,
  getCurriculumPlan,
  createCurriculumPlanDraft,
  getOfficialMaterialReview,
  getPaperMappings,
  publishCurriculumPlan,
  publishOfficialMaterialReview,
  publishReferenceDocument,
  publishQuestionMappings,
  saveCurriculumPlan,
  saveOfficialMaterialReview,
  proposeOfficialMaterialReview,
  saveQuestionMappings,
  suggestQuestionMappings,
  removeDocument,
  retryDocument,
  uploadLearningDocument,
  type DocumentExtraction,
  type ExtractionBlock,
  type DocumentJob,
  type State,
  type Student,
  type CurriculumPlan,
  type OfficialMaterialReview,
  type PaperMappings,
  type TopicMapping,
  type AssessmentAudit,
  getAssessmentAudit,
  reassessAssessment,
  updateExtractionBlock,
  updateExtractionPage,
  confirmVisualReferenceLabels,
  type ScientificTextContent,
} from '@/api';
import {
  ScientificTextEditor,
  scientificPlainText,
} from '@/components/scientific-text-editor';
import { ResultReview } from './result-review';
import { MediaAdmin } from './media-admin';
import { EvaluationAdmin } from './evaluation-admin';
import { OperationsAdmin } from './operations-admin';
import { FlashcardAdmin } from './flashcards';
import { TutorPresetAdmin } from './tutor-profiles';
import { TutorQuotaAdmin } from './tutor-quotas';
import { TutorHistory } from './tutor-history';
import { TextbookStructureAdmin } from './textbook-structure';
import { FinalDocumentReviewWorkspace } from './final-document-review';
import { OfficialPaperReview } from './official-paper-review';
import { PaperAccuracyPage } from './paper-accuracy';
import { Heading, Picker, Empty } from './shared';

type Props = {
  data: State;
  view: string;
  refresh: () => Promise<void>;
  notify: (s: string) => void;
  pathname: string;
  search: string;
  navigate: (to: string) => void;
};
type AIAccount = {
  name: string;
  credentialAlias: string;
  priority: number;
  model: string;
  enabled: boolean;
  credentialConfigured: boolean;
  healthStatus: string;
  cooldownUntil?: string | null;
  lastErrorCode?: string | null;
  lastSuccessAt?: string | null;
  lastFailureAt?: string | null;
};
const options = (items: string[]) =>
  items.map((value) => ({ value, label: value }));

const isVisualBlock = (block: ExtractionBlock) =>
  ['image', 'diagram'].includes(block.kind);
const isFigureCaption = (block: ExtractionBlock) => {
  const match = /\b(?:figure|fig\.?)\s*\d+(?:\.\d+)?\b/i.exec(
    block.text.trim(),
  );
  // OCR can prefix a caption with a panel label or diagram labels, and may
  // classify the combined caption as a paragraph or equation. Keep the match
  // conservative so later body references to figures are not joined.
  return Boolean(match && match.index <= 80);
};
const extractFigureCaption = (value: string) => {
  const lines = value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  for (const line of lines) {
    const match = /\b(?:figure|fig\.?)\s*\d+(?:\.\d+)?\b/i.exec(line);
    if (match && match.index <= 80) return line.slice(match.index).trim();
  }
  const match = /\b(?:figure|fig\.?)\s*\d+(?:\.\d+)?\b/i.exec(value);
  if (!match || match.index > 80) return '';
  const candidate = value.slice(match.index).trim();
  return (
    candidate.match(/^.*?[.!?](?:\s|$)/)?.[0]?.trim() ||
    candidate.slice(0, 1000)
  );
};
function groupExtractionBlocks(blocks: ExtractionBlock[]): ExtractionBlock[][] {
  const ordered = [...blocks].sort(
    (left, right) => left.sequenceNumber - right.sequenceNumber,
  );
  const groups: ExtractionBlock[][] = [];
  for (let index = 0; index < ordered.length; index += 1) {
    const current = ordered[index],
      next = ordered[index + 1];
    if (isVisualBlock(current) && next && isFigureCaption(next)) {
      groups.push([current, next]);
      index += 1;
    } else if (isFigureCaption(current) && next && isVisualBlock(next)) {
      groups.push([next, current]);
      index += 1;
    } else groups.push([current]);
  }
  return groups;
}
function Field({
  label,
  value,
  onChange,
  type = 'text',
  multiline = false,
  minLength,
  maxLength,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  multiline?: boolean;
  minLength?: number;
  maxLength?: number;
}) {
  return (
    <label className="stack">
      {label}
      {multiline ? (
        <Textarea
          aria-label={label}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          minLength={minLength}
          maxLength={maxLength}
          required
        />
      ) : (
        <Input
          aria-label={label}
          value={value}
          type={type}
          onChange={(e) => onChange(e.target.value)}
          required
        />
      )}
    </label>
  );
}
function Checks({
  label,
  items,
  selected,
  change,
}: {
  label: string;
  items: { id: string; name: string }[];
  selected: string[];
  change: (v: string[]) => void;
}) {
  return (
    <fieldset className="panel spaced">
      <legend>{label}</legend>
      {items.length ? (
        items.map((x) => (
          <label className="check-label spaced" key={x.id}>
            <Checkbox
              checked={selected.includes(x.id)}
              onCheckedChange={(yes) =>
                change(
                  yes
                    ? [...selected, x.id]
                    : selected.filter((id) => id !== x.id),
                )
              }
            />
            {x.name}
          </label>
        ))
      ) : (
        <p>No matching items yet.</p>
      )}
    </fieldset>
  );
}
export function AdminWorkspace(p: Props) {
  const examWorkflows = useExamWorkflows(
    (p.pathname.startsWith('/admin/exam-documents') ? p.data.documents : [])
      .filter((d) =>
        ['Past paper', 'Marking scheme', 'Examiner report'].includes(d.kind),
      )
      .map((d) => d.id),
    p.data.documents,
  );
  const [filters, setFilters] = useWorkspaceSearch({
    q: '',
    subject: 'all',
    status: 'all',
    record: '',
    grade: 'Grade 10',
    term: 'Term1',
    section: 'all',
  });
  const [accountOpen, setAccountOpen] = useState(false);
  const [queueSearch, setQueueSearch] = useState('');
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const [role, setRole] = useState('parent'),
    [username, setUsername] = useState(''),
    [name, setName] = useState(''),
    [password, setPassword] = useState('');
  const [parentId, setParentId] = useState(''),
    [editId, setEditId] = useState('');
  const [pastPaperChatEnabled, setPastPaperChatEnabled] = useState(false);
  const [initialEnrolment, setInitialEnrolment] = useState('');
  const [resetTarget, setResetTarget] = useState<{
    publicRef: string;
    name: string;
    username: string;
  } | null>(null);
  const [resetResult, setResetResult] = useState<{
    username: string;
    temporaryPassword: string;
    sessionsRevoked: number;
  } | null>(null);
  const [securityEvents, setSecurityEvents] = useState<
    Array<{
      action: string;
      actorName: string;
      targetRef: string;
      occurredAt: string;
      details: Record<string, unknown>;
    }>
  >([]);
  const [securitySearch, setSecuritySearch] = useState('');
  const securityRows = securityEvents.map((event) => {
    const account = p.data.accounts.find(
      (item) => item.id === event.targetRef || item.publicRef === event.targetRef,
    );
    const username = typeof event.details.username === 'string' ? event.details.username : account?.username;
    const role = typeof event.details.role === 'string' ? event.details.role : account?.role;
    return {
      event,
      activity: event.action === 'account.created' ? 'Account created' : event.action.replace(/^account\./, '').replaceAll('_', ' '),
      account: username ? [username, role].filter(Boolean).join(' · ') : '—',
      occurredAt: new Date(event.occurredAt).toLocaleString(),
      details: typeof event.details.sessionsRevoked === 'number'
        ? `${event.details.sessionsRevoked} sessions revoked`
        : event.details.reason === 'current_password_incorrect' ? 'Incorrect current password' : '—',
    };
  }).filter(({ event, activity, account, occurredAt, details }) =>
    [activity, account, event.actorName, occurredAt, details, event.occurredAt.slice(0, 10)]
      .join(' ').toLowerCase().includes(securitySearch.trim().toLowerCase()),
  );
  const courseOnly = p.data.catalog.courseOnlyEnrolment;
  const [courseId, setCourseId] = useState('igcse');
  const [blueprintCourseId, setBlueprintCourseId] = useState('igcse');
  const [documentCourseId, setDocumentCourseId] = useState('igcse');
  const courseSubjects = (course: string) => p.data.subjects.filter(
    (item) => p.data.catalog.courseSubjects?.[course]?.includes(item.id),
  );
  const [grade, setGrade] = useState('Grade 10'),
    [term, setTerm] = useState('Term1'),
    [progression, setProgression] = useState<string[]>(['Grade 10|Term1']),
    [enrolled, setEnrolled] = useState<string[]>(['maths']);
  const [localSubject, setSubject] = useState('maths'),
    [kind, setKind] = useState('Textbook'),
    [textbookId, setTextbookId] = useState(''),
    [paperId, setPaperId] = useState('');
  const [edition, setEdition] = useState(''),
    [publicationYear, setPublicationYear] = useState(''),
    [examSession, setExamSession] = useState(''),
    [component, setComponent] = useState(''),
    [variant, setVariant] = useState(''),
    [publisher, setPublisher] = useState(''),
    [isbn, setIsbn] = useState(''),
    [sourceUrl, setSourceUrl] = useState('');
  const subject =
    ['coverage', 'questions'].includes(p.view) &&
    p.data.subjects.some((item) => item.id === filters.subject)
      ? filters.subject
      : localSubject;
  const coverageTerm = ['1', '2', '3'].includes(filters.section)
    ? filters.section
    : 'all';
  const setCoverageTerm = (section: string) => setFilters({ section });
  const [selectedDocId, setDocId] = useState('');
  const docId =
    ['library', 'units'].includes(p.view) && filters.record
      ? p.data.documents.find(
          (item) => (item.publicRef || item.id) === filters.record,
        )?.id || selectedDocId
      : selectedDocId;
  const reviewSearch = filters.q,
    reviewSubject = filters.subject,
    reviewStatus = filters.status;
  const setReviewSearch = (q: string) => setFilters({ q });
  const setReviewSubject = (subject: string) => setFilters({ subject });
  const setReviewStatus = (status: string) => setFilters({ status });
  const [extraction, setExtraction] = useState<DocumentExtraction | null>(null);
  const [documentJob, setDocumentJob] = useState<DocumentJob | null>(null);
  const [extractionError, setExtractionError] = useState('');
  const [hideReviewedBlocks, setHideReviewedBlocks] = useState<
    Record<string, boolean>
  >({});
  const [showFinalDocument, setShowFinalDocument] = useState(false);
  const [curriculumPlan, setCurriculumPlan] = useState<CurriculumPlan | null>(
    null,
  );
  const [officialReview, setOfficialReview] =
    useState<OfficialMaterialReview | null>(null);
  const [paperMappings, setPaperMappings] = useState<PaperMappings | null>(
    null,
  );
  const [mappingQuestionId, setMappingQuestionId] = useState('');
  const [mappingDraft, setMappingDraft] = useState<TopicMapping[]>([]);
  const [coverageSaved, setCoverageSaved] = useState('');
  const coverageDirty =
    !courseOnly && p.view === 'coverage' &&
    Boolean(curriculumPlan) &&
    JSON.stringify(curriculumPlan?.periods) !== coverageSaved;
  const mappingDirty =
    p.view === 'questions' &&
    Boolean(mappingQuestionId) &&
    JSON.stringify(mappingDraft) !==
      JSON.stringify(
        paperMappings?.questions.find(
          (item) => item.questionId === mappingQuestionId,
        )?.mappings || [],
      );
  useWorkspaceGuard(coverageDirty || mappingDirty, busy);
  const [blueprintName, setBlueprintName] = useState('Term mock'),
    [blueprintMarks, setBlueprintMarks] = useState('20'),
    [blueprintMinutes, setBlueprintMinutes] = useState('30'),
    [blueprintQuestions, setBlueprintQuestions] = useState('4'),
    [blueprintSkills, setBlueprintSkills] = useState('knowledge, application');
  const parents = p.data.accounts.filter((a) => a.role === 'parent');
  const [studentQuery, setStudentQuery] = useState(filters.q);
  const [parentQuery, setParentQuery] = useState('');
  const studentSearch = studentQuery.trim().toLowerCase();
  const parentSearch = parentQuery.trim().toLowerCase();
  const filteredStudents = p.data.students.filter((item) =>
    `${item.name} ${item.username} ${courseOnly ? item.level : item.grade}`.toLowerCase().includes(studentSearch));
  const filteredParents = parents.filter((item) =>
    `${item.name} ${item.username}`.toLowerCase().includes(parentSearch));
  const studentPagination = useAccountTablePagination(filteredStudents.length, studentSearch);
  const parentPagination = useAccountTablePagination(filteredParents.length, parentSearch);
  const pagedStudents = filteredStudents.slice(studentPagination.start, studentPagination.end);
  const pagedParents = filteredParents.slice(parentPagination.start, parentPagination.end);
  const lastLogin = (value?: string | null) =>
    value ? new Date(value).toLocaleString() : 'Never signed in';
  const editedStudent = p.data.students.find((student) => student.id === editId);
  const [tutorStudent, setTutorStudent] = useState<Student | null>(null);
  const [tutorMode, setTutorMode] = useState<'none' | 'pilot'>('pilot');
  const [tutorExpiry, setTutorExpiry] = useState('');
  function editTutorRelease(student: Student) {
    const expiry = student.tutorRelease?.expiresAt;
    const date = expiry ? new Date(expiry) : null;
    const local = date ? new Date(date.getTime() - date.getTimezoneOffset() * 60000) : null;
    setTutorStudent(student);
    setTutorMode('pilot');
    setTutorExpiry(local?.toISOString().slice(0, 16) ?? '');
  }
  async function resetPassword() {
    if (!resetTarget) return;
    setBusy(true);
    setError('');
    try {
      const result = await api<{
        username: string;
        temporaryPassword: string;
        sessionsRevoked: number;
      }>(`admin/accounts/${resetTarget.publicRef}/reset-password`, {
        requestKey: crypto.randomUUID(),
      });
      setResetResult(result);
      setResetTarget(null);
      await p.refresh();
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }
  const books = p.data.documents.filter(
    (d) => d.subject === subject && d.kind === 'Textbook',
  );
  const papers = p.data.documents.filter(
    (d) => d.subject === subject && d.kind === 'Past paper' && !d.legacy &&
      (!courseOnly || d.course === courseOptions.find((item) => item.value === documentCourseId)?.label),
  );
  const selectedDocument =
    ['library', 'units'].includes(p.view) && filters.record
      ? p.data.documents.find(
          (item) => (item.publicRef || item.id) === filters.record,
        )
      : undefined;
  const doc = selectedDocument || p.data.documents.find((d) => d.id === docId);
  const visualReferenceReview = doc?.sourceRole === 'visual_reference';
  const extractionReview = extraction
    ? {
        totalPages: extraction.pages.length,
        pendingPages: extraction.pages.filter((page) =>
          visualReferenceReview
            ? !page.printedPageLabel?.trim() ||
              page.metadata.printedPageLabelConfirmed !== true
            : page.needsReview || !page.printedPageLabel?.trim(),
        ),
        totalBlocks: visualReferenceReview
          ? 0
          : extraction.pages.reduce(
              (total, page) => total + page.blocks.length,
              0,
            ),
        pendingBlocks: visualReferenceReview
          ? 0
          : extraction.pages.reduce(
              (total, page) =>
                total + page.blocks.filter((block) => block.needsReview).length,
              0,
            ),
      }
    : null;
  const documentKinds = {
    Textbook: 'textbook',
    'Reference material': 'reference',
    'Past paper': 'past_paper',
    'Marking scheme': 'mark_scheme',
    'Examiner report': 'examiner_report',
  } as const;
  const textbookReviewMode = p.pathname.startsWith('/admin/textbooks/review');
  const officialPaperReviewId = p.pathname.match(
    /^\/admin\/exam-documents\/review\/([0-9a-f-]{36})(?:\/accuracy)?$/,
  )?.[1];
  const paperAccuracyMode =
    p.pathname.endsWith('/accuracy') && Boolean(officialPaperReviewId);
  const requestedReviewDocument = p.pathname.match(
    /^\/admin\/textbooks\/review\/([^/]+)$/,
  )?.[1];
  const examSection =
    p.pathname.match(/^\/admin\/exam-documents\/([^/]+)$/)?.[1] || 'all';
  const examKind = (
    {
      'past-papers': 'Past paper',
      'mark-schemes': 'Marking scheme',
      'examiner-reports': 'Examiner report',
      references: 'Reference material',
    } as Record<string, string>
  )[examSection];
  const requestedTextbook = new URLSearchParams(p.search).get('textbook');
  const visibleDocuments = textbookReviewMode
    ? p.data.documents.filter((document) => document.kind === 'Textbook')
    : p.data.documents.filter(
        (document) =>
          document.kind !== 'Textbook' &&
          (!examKind || document.kind === examKind),
      );
  const filteredDocuments = visibleDocuments.filter(
    (document) =>
      (reviewSubject === 'all' || document.subject === reviewSubject) &&
      (reviewStatus === 'all' || document.status === reviewStatus) &&
      (!requestedTextbook || document.textbookRef === requestedTextbook) &&
      (!reviewSearch.trim() ||
        [
          document.name,
          document.textbookTitle,
          document.groupTitle,
          document.topicTitle,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
          .includes(reviewSearch.trim().toLowerCase())),
  );
  const processingDocuments = p.data.documents.some((document) =>
    ['queued', 'processing'].includes(document.status),
  );
  const currentView = textbookReviewMode ? 'library' : p.view;
  const refreshPortal = p.refresh;
  useEffect(() => {
    if (!textbookReviewMode) return;
    const selected = p.data.documents.find(
      (document) =>
        (document.publicRef || document.id) === requestedReviewDocument,
    );
    if ((selected?.id || '') === docId) {
      if (
        selected?.status === 'published' &&
        selected.sourceRole !== 'visual_reference' &&
        !showFinalDocument
      )
        queueMicrotask(() => setShowFinalDocument(true));
      return;
    }
    queueMicrotask(() => {
      setDocId(selected?.id || '');
      setExtraction(null);
      setDocumentJob(null);
      setExtractionError('');
      setShowFinalDocument(
        selected?.status === 'published' &&
          selected.sourceRole !== 'visual_reference',
      );
    });
  }, [
    textbookReviewMode,
    requestedReviewDocument,
    p.data.documents,
    docId,
    showFinalDocument,
  ]);
  useEffect(() => {
    if (currentView !== 'accounts') return;
    let active = true;
    void api<typeof securityEvents>('admin/accounts/security-events')
      .then((events) => {
        if (active) setSecurityEvents(events);
      })
      .catch((cause) => {
        if (active) setError(errorMessage(cause));
      });
    return () => {
      active = false;
    };
  }, [currentView, p.data.accounts]);
  useEffect(() => {
    if (currentView !== 'library' || !processingDocuments) return;
    const timer = window.setInterval(() => void refreshPortal(), 2000);
    return () => window.clearInterval(timer);
  }, [currentView, refreshPortal, processingDocuments]);
  useEffect(() => {
    if (currentView !== 'library' || !docId) return;
    const selected = p.data.documents.find((document) => document.id === docId);
    if (!selected) return;
    let active = true;
    const extractionRequest =
      selected.kind === 'Textbook' ||
      ['needs_review', 'completed'].includes(selected.status)
        ? getDocumentExtraction(docId)
        : Promise.resolve(null);
    void Promise.all([getLatestDocumentJob(docId), extractionRequest])
      .then(([job, extracted]) => {
        if (active) {
          setDocumentJob(job);
          setExtraction(extracted);
          if (
            ['Past paper', 'Marking scheme', 'Examiner report'].includes(
              selected.kind,
            )
          )
            void getOfficialMaterialReview(docId)
              .then(setOfficialReview)
              .catch(() => setOfficialReview(null));
          else setOfficialReview(null);
        }
      })
      .catch((cause) => {
        if (active) setExtractionError(errorMessage(cause));
      });
    return () => {
      active = false;
    };
  }, [currentView, docId, p.data.documents]);
  useEffect(() => {
    if (currentView !== 'coverage' || courseOnly) return;
    let active = true;
    void getCurriculumPlan(subject)
      .then((plan) => {
        if (active) {
          setCurriculumPlan(plan);
          setCoverageSaved(JSON.stringify(plan.periods));
        }
      })
      .catch((cause) => {
        if (active) {
          setCurriculumPlan(null);
          setError(errorMessage(cause));
        }
      });
    return () => {
      active = false;
    };
  }, [currentView, subject, courseOnly]);
  useEffect(() => {
    if (currentView !== 'questions' || !paperId) return;
    let active = true;
    void getPaperMappings(paperId)
      .then((response) => {
        if (!active) return;
        setPaperMappings(response);
        const first = response.questions[0];
        setMappingQuestionId(first?.questionId || '');
        setMappingDraft(first?.mappings || []);
      })
      .catch((cause) => {
        if (active) {
          setPaperMappings(null);
          setError(errorMessage(cause));
        }
      });
    return () => {
      active = false;
    };
  }, [currentView, paperId]);
  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true);
    setError('');
    try {
      await action();
      await p.refresh();
      p.notify(message);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function saveAllReviewChanges() {
    if (!doc || !extraction || doc.status === 'published') return;
    const draft = extraction;
    await run(async () => {
      const saved = await getDocumentExtraction(doc.id);
      const savedPages = new Map(saved.pages.map((page) => [page.id, page]));
      let changes = 0;
      for (const page of draft.pages) {
        const previous = savedPages.get(page.id);
        if (!previous) continue;
        if (
          (page.printedPageLabel || '') !== (previous.printedPageLabel || '')
        ) {
          await updateExtractionPage(
            doc.id,
            page.id,
            page.printedPageLabel || '',
          );
          changes++;
        }
        const savedBlocks = new Map(
          previous.blocks.map((block) => [block.id, block]),
        );
        for (const block of page.blocks) {
          const before = savedBlocks.get(block.id);
          if (!before) continue;
          const content = block.metadata.scientificContent as
            | ScientificTextContent
            | undefined;
          const priorContent = before.metadata.scientificContent;
          const caption =
            typeof block.metadata.reviewedCaption === 'string'
              ? block.metadata.reviewedCaption
              : undefined;
          if (
            block.kind === before.kind &&
            block.text === before.text &&
            block.latex === before.latex &&
            block.sequenceNumber === before.sequenceNumber &&
            caption === before.metadata.reviewedCaption &&
            JSON.stringify(content) === JSON.stringify(priorContent)
          )
            continue;
          await updateExtractionBlock(doc.id, block.id, {
            kind: block.kind,
            text: block.text,
            latex: block.latex,
            sequenceNumber: block.sequenceNumber,
            caption,
            scientificContent: content,
          });
          changes++;
        }
      }
      setExtraction(await getDocumentExtraction(doc.id));
      if (!changes) throw new Error('There are no unsaved section changes.');
    }, 'All changed sections saved. Review the complete document before publishing the Topic.');
  }
  function enrolmentDraftKey(
    name: string, parentId: string, grade: string, term: string,
    progression: string[], subjects: string[],
    courseId: string, pastPaperAccess: boolean,
  ) {
    return JSON.stringify([name, parentId, courseOnly ? [courseId] : [grade, term, [...progression].sort()], [...subjects].sort(), pastPaperAccess]);
  }

  const accountDirty = editId
    ? initialEnrolment !== enrolmentDraftKey(name, parentId, grade, term, progression, enrolled, courseId, pastPaperChatEnabled)
    : Boolean(password || username || name);

  function edit(s: Student) {
    const initialGrade = p.data.catalog.grades.includes(s.grade) ? s.grade : 'Grade 10';
    const initialTerm = s.term || 'Term1';
    const initialProgression = (s.progression || [{ grade: s.grade, term: s.term }])
      .map((period) => `${period.grade}|${period.term}`);
    setInitialEnrolment(enrolmentDraftKey(
      s.name, s.parentId, initialGrade, initialTerm, initialProgression, s.subjects, s.courseId || 'igcse', Boolean(s.pastPaperChatEnabled),
    ));
    setAccountOpen(true);
    setEditId(s.id);
    setRole('student');
    setName(s.name);
    setParentId(s.parentId);
    setCourseId(s.courseId || 'igcse');
    setGrade(initialGrade);
    setTerm(initialTerm);
    setProgression(initialProgression);
    setEnrolled(s.subjects);
    setPastPaperChatEnabled(Boolean(s.pastPaperChatEnabled));
  }
  const subjectPicker = (
    <Picker
      label="Subject"
      value={subject}
      onChange={(v) => {
        if (
          (coverageDirty || mappingDirty) &&
          !window.confirm('Discard unsaved workspace changes?')
        )
          return;
        setError('');
        if (['coverage', 'questions'].includes(p.view))
          setFilters({ subject: v });
        setSubject(v);
        setTextbookId('');
        setPaperId('');
        setPaperMappings(null);
        setMappingQuestionId('');
        setMappingDraft([]);
      }}
      options={p.data.subjects.map((s) => ({ value: s.id, label: s.name }))}
    />
  );
  const gradeTerm = (
    <div className="two-cols">
      <Picker
        label="Grade"
        value={grade}
        onChange={setGrade}
        options={options(p.data.catalog.grades)}
      />
      <Picker
        label="Term"
        value={term}
        onChange={setTerm}
        options={options(p.data.catalog.terms)}
      />
    </div>
  );
  const progressionPicker = (
    <Checks
      label="Completed/current Grade + Term progression"
      items={p.data.catalog.progressionPairs.map((x) => ({
        id: `${x.grade}|${x.term}`,
        name: `${x.grade} · ${x.term}`,
      }))}
      selected={progression}
      change={(v) => {
        setProgression(v);
        const last = v.at(-1)?.split('|');
        if (last) {
          setGrade(last[0]);
          setTerm(last[1]);
        }
      }}
    />
  );
  return (
    <>
      {!officialPaperReviewId && (
        <Heading
          eyebrow="ADMIN · PHASE 1"
          title={
            {
              today: 'Curriculum administration',
              accounts: 'Accounts & enrolments',
              library: 'Exam Documents',
              units: 'Textbooks',
              coverage: courseOnly ? 'Course content readiness' : 'Grade & term coverage',
              questions: 'Question mapping',
              blueprints: 'Mock paper blueprints',
              'ai-accounts': 'OpenAI account routing',
              'tutor-presets': 'Tutor presets',
              'tutor-quotas': 'Tutor allowances',
              'tutor-history': 'Tutor history and safety',
              'assessment-audit': 'Assessment audit',
              media: 'Visual media',
              evaluations: 'Evaluation & release gates',
              operations: 'Security & operations',
            }[p.view] || 'Administration'
          }
        >
          {courseOnly ? 'iPrimary · iLower Secondary · iGCSE' : 'iGCSE · Grade 10 and Grade 11 · Term1, Term2 and Term3'}
        </Heading>
      )}
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {p.view === 'accounts' && (
        <>
          <StaffCoinWorkspace actor={p.data.user.id} admin accountsOnly />
          <StudentNavigationSettings actor={p.data.user.id} />
        </>
      )}
      {p.view === 'units' && (
        <nav
          className="secondary-nav"
          aria-label="Textbook administration sections"
        >
          {[
            ['/admin/textbooks', 'View Textbooks'],
            ['/admin/textbooks/new', 'Add Textbook'],
            ['/admin/textbooks/review', 'Review Textbooks'],
          ].map(([path, label]) => (
            <Button
              key={path}
              variant={
                p.pathname === path ||
                (path === '/admin/textbooks' &&
                  p.pathname.startsWith('/admin/textbooks/book_'))
                  ? 'default'
                  : 'outline'
              }
              aria-current={p.pathname === path ? 'page' : undefined}
              onClick={() => p.navigate(path)}
            >
              {label}
            </Button>
          ))}
        </nav>
      )}
      {p.view === 'library' && !officialPaperReviewId && (
        <nav className="secondary-nav" aria-label="Exam document sections">
          {[
            ['/admin/exam-documents', 'All Exam Documents'],
            ['/admin/exam-documents/past-papers', 'Past Papers'],
            ['/admin/exam-documents/mark-schemes', 'Mark Schemes'],
            ['/admin/exam-documents/examiner-reports', 'Examiner Reports'],
            ['/admin/exam-documents/references', 'Reference Materials'],
          ].map(([path, label]) => (
            <Button
              key={path}
              variant={p.pathname === path ? 'default' : 'outline'}
              aria-current={p.pathname === path ? 'page' : undefined}
              onClick={() => p.navigate(path)}
            >
              {label}
            </Button>
          ))}
        </nav>
      )}
      {officialPaperReviewId && paperAccuracyMode && (
        <PaperAccuracyPage
          key={officialPaperReviewId}
          paperId={officialPaperReviewId}
          documents={p.data.documents}
          navigate={p.navigate}
        />
      )}
      {officialPaperReviewId && !paperAccuracyMode && (
        <OfficialPaperReview
          key={officialPaperReviewId}
          paperId={officialPaperReviewId}
          documents={p.data.documents}
          navigate={p.navigate}
        />
      )}
      <fieldset disabled={busy} style={{ border: 0, padding: 0, minWidth: 0 }}>
        {p.view === 'today' && (
          <>
            <div className="ak-metrics">
              <MetricCard
                label="Parent accounts"
                value={parents.length}
                detail="Linked family accounts"
                icon={Users}
              />
              <MetricCard
                label="Students"
                value={p.data.students.length}
                detail="Learner accounts"
                icon={GraduationCap}
                tone="violet"
              />
              <MetricCard
                label="Textbooks"
                value={
                  p.data.documents.filter(
                    (document) => document.kind === 'Textbook',
                  ).length
                }
                detail="In the content library"
                icon={BookOpen}
                tone="green"
              />
              <MetricCard
                label="Official papers"
                value={p.data.officialPapers.length}
                detail="Available paper records"
                icon={ClipboardCheck}
                tone="amber"
              />
            </div>
            <section className="panel spaced">
              <h2>Prepare the next learning release</h2>
              <div className="workspace-summary-grid">
                {[
                  [
                    '/admin/accounts',
                    '1. Accounts & enrolments',
                    `${p.data.students.length} learners · confirm enrolment`,
                  ],
                  [
                    '/admin/textbooks',
                    '2. Textbook content',
                    `${p.data.documents.filter((item) => item.kind === 'Textbook').length} source files · review and publish topics`,
                  ],
                  [
                    '/admin/coverage',
                    courseOnly ? '3. Course content readiness' : '3. Grade & term coverage',
                    courseOnly ? 'Check published topics by course and subject' : 'Choose the published topics included in each term',
                  ],
                  [
                    '/admin/exam-documents/past-papers',
                    '4. Exam paper review',
                    'Check the exact paper, scheme, visuals and question mappings',
                  ],
                ].map(([path, title, description]) => (
                  <button
                    type="button"
                    key={path}
                    onClick={() => p.navigate(path)}
                  >
                    <strong>{title}</strong>
                    <small>{description}</small>
                  </button>
                ))}
              </div>
            </section>
            {p.data.students.some((s) => s.needsConfiguration) && (
              <div className="error spaced">
                Some existing learners need enrolment confirmation
                in Accounts & enrolments. Historical work is preserved.
              </div>
            )}
          </>
        )}
        {p.view === 'accounts' && (
          <>
            <EditorDrawer
              busy={busy}
              open={accountOpen}
              onOpenChange={(open) => {
                setAccountOpen(open);
                if (!open) {
                  setPassword('');
                  setTutorStudent(null);
                }
              }}
              title={editId ? 'Edit learner enrolment' : 'Create account'}
              dirty={accountDirty}
              description="Account access and enrolment changes retain the existing Admin checks."
            >
              <form
                className="panel stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(
                    async () => {
                      await api(
                        editId ? 'admin/students' : 'admin/accounts',
                        editId || role === 'student'
                          ? {
                              id: editId,
                              username,
                              name,
                              password,
                              role,
                              parentId,
                              ...(courseOnly ? { courseId } : { level: 'iGCSE', grade, term, progression }),
                              subjects: enrolled,
                              ...(editId ? { pastPaperChatEnabled } : {}),
                            }
                          : { username, name, password, role },
                      );
                      setAccountOpen(false);
                      setTutorStudent(null);
                      setPassword('');
                      setEditId('');
                      setUsername('');
                      setName('');
                    },
                    editId ? 'Enrolment saved.' : 'Account created.',
                  );
                }}
              >
                <h2>{editId ? `Edit ${name}` : 'Create an account'}</h2>
                {!editId && (
                  <>
                    <Picker
                      label="Role"
                      value={role}
                      onChange={setRole}
                      options={options(['parent', 'student'])}
                    />
                    <Field
                      label="Username"
                      value={username}
                      onChange={setUsername}
                      minLength={3}
                      maxLength={40}
                    />
                    <Field
                      label="Temporary password (at least 12 characters)"
                      type="password"
                      value={password}
                      onChange={setPassword}
                      minLength={12}
                      maxLength={200}
                    />
                  </>
                )}
                <Field label="Full name" value={name} onChange={setName} />
                {role === 'student' && (
                  <>
                    <Picker
                      label="Parent account"
                      value={parentId}
                      onChange={setParentId}
                      options={parents.map((a) => ({
                        value: a.id,
                        label: `${a.name} (@${a.username})`,
                      }))}
                    />
                    <Picker
                      label="Course"
                      value={courseOnly ? courseId : 'iGCSE'}
                      onChange={(value) => { setCourseId(value); setEnrolled([]); }}
                      options={courseOnly ? courseOptions : options(p.data.catalog.activeCourses)}
                    />
                    {!courseOnly && gradeTerm}
                    {!courseOnly && progressionPicker}
                    {courseOnly && !courseSubjects(courseId).length && <p>No subjects are offered for this course yet.</p>}
                    <Checks
                      label="Subjects"
                      items={courseOnly ? courseSubjects(courseId) : p.data.subjects}
                      selected={enrolled}
                      change={setEnrolled}
                    />
                    {editId && (
                      <div className="past-paper-access-switch">
                        <div>
                          <label htmlFor="learner-past-paper-chat">Past-paper chat</label>
                          <small id="learner-past-paper-chat-description">
                            Allow official past-paper questions in Guided Tutor and Tutor Room.
                          </small>
                        </div>
                        <Switch
                          id="learner-past-paper-chat"
                          aria-describedby="learner-past-paper-chat-description"
                          checked={pastPaperChatEnabled}
                          onCheckedChange={setPastPaperChatEnabled}
                        />
                      </div>
                    )}
                    {editedStudent?.accountRef && <PilotFeedbackToggle key={editedStudent.accountRef} accountRef={editedStudent.accountRef} />}
                  </>
                )}
                <div className="button-row">
                  <Button type="submit" className="primary">
                    {editId ? 'Save enrolment' : 'Create account'}
                  </Button>
                  {editId && (
                    <Button
                      variant="outline"
                      type="button"
                      onClick={() => {
                        if (accountDirty && !window.confirm('Discard unsaved changes?')) return;
                        setAccountOpen(false);
                        setTutorStudent(null);
                      }}
                    >
                      Cancel edit
                    </Button>
                  )}
                </div>
              </form>
              {editedStudent && (
                <section className="panel stack" aria-label="Learner account actions">
                  <h3>Account actions</h3>
                  <div className="button-row">
                    <Button type="button" variant="outline" disabled={busy}
                      onClick={() => editTutorRelease(editedStudent)}>
                      Edit Tutor release
                    </Button>
                    <Button type="button" variant="outline" disabled={busy}
                      onClick={() => setResetTarget({
                        publicRef: editedStudent.accountRef,
                        name: editedStudent.name,
                        username: editedStudent.username,
                      })}>
                      Reset password
                    </Button>
                  </div>
                </section>
              )}
              {tutorStudent && (
                <form
                  className="panel stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const expiresAt = tutorMode === 'pilot' ? new Date(tutorExpiry).toISOString() : null;
                    void run(async () => {
                      await api(`admin/accounts/${tutorStudent.accountRef}/tutor-release`, {
                        mode: tutorMode,
                        expiresAt,
                      });
                      setTutorStudent(null);
                    }, 'Tutor release saved.');
                  }}
                >
                  <h3>Tutor release for {tutorStudent.name}</h3>
                  <label>
                    Release
                    <select value={tutorMode} onChange={(event) => setTutorMode(event.target.value === 'pilot' ? 'pilot' : 'none')}>
                      <option value="pilot">Limited-time pilot</option>
                      <option value="none">No individual Tutor grant</option>
                    </select>
                  </label>
                  {tutorMode === 'pilot' && (
                    <label>
                      Expiry date and time (local time)
                      <input type="datetime-local" required value={tutorExpiry}
                        onChange={(event) => setTutorExpiry(event.target.value)} />
                    </label>
                  )}
                  <div className="button-row">
                    <Button type="submit" disabled={busy}>Save Tutor release</Button>
                    <Button type="button" variant="outline" onClick={() => setTutorStudent(null)}>Cancel</Button>
                  </div>
                </form>
              )}
            </EditorDrawer>
            <section className="panel family-account-tables">
              <header className="family-account-heading">
                <h2>Learners & family accounts</h2>
                <Button
                  onClick={() => {
                    setEditId('');
                    setUsername('');
                    setName('');
                    setPassword('');
                    setRole('parent');
                    setAccountOpen(true);
                  }}
                >
                  Create account
                </Button>
              </header>
              <section className="family-account-group" aria-label="Students accounts">
                <div className="family-account-heading">
                  <h3>Students</h3>
                  <div className="family-account-search">
                    <Search aria-hidden="true" size={16} />
                    <Input type="search" aria-label="Search students"
                      placeholder="Search students…" value={studentQuery}
                      onChange={(event) => setStudentQuery(event.target.value)} />
                  </div>
                </div>
                <div className="admin-table-wrap">
                  <table
                    className="admin-table"
                    aria-label="Students"
                  >
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Learning context</th>
                        <th>Last login</th>
                        <th>Tutor release</th>
                        <th>Past-paper chat</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pagedStudents.map((item) => (
                          <tr key={item.id}>
                            <td>
                              <strong>{item.name}</strong>
                              <br />
                              <small>@{item.username}</small>
                            </td>
                            <td>
                              {learnerLevel(item, courseOnly)}
                              <br />
                              <small>
                                {item.needsConfiguration
                                  ? 'Configuration required'
                                  : `${item.subjects.length} enrolled subjects`}
                              </small>
                            </td>
                            <td>{lastLogin(item.lastLoginAt)}</td>
                            <td>
                              {item.tutorRelease?.mode === 'standing' ? (
                                <strong>Standing Tutor release</strong>
                              ) : item.tutorRelease?.mode === 'pilot' ? (
                                <>
                                  <strong>
                                    {item.tutorRelease.expired
                                      ? 'Pilot expired'
                                      : 'Limited-time pilot'}
                                  </strong>
                                  <br />
                                  <small>
                                    {item.tutorRelease.expired ? 'Expired' : 'Expires'}{' '}
                                    {lastLogin(item.tutorRelease.expiresAt)}
                                  </small>
                                </>
                              ) : item.tutorRelease?.mode === 'none' ? (
                                'No individual Tutor grant'
                              ) : (
                                'Unavailable'
                              )}
                            </td>
                            <td>
                              <span
                                className="family-account-status-dot"
                                data-enabled={Boolean(item.pastPaperChatEnabled)}
                                role="img"
                                aria-label={item.pastPaperChatEnabled ? 'Enabled' : 'Disabled'}
                                title={item.pastPaperChatEnabled ? 'Enabled' : 'Disabled'}
                              />
                            </td>
                            <td>
                              <Button
                                type="button"
                                variant="outline"
                                size="icon-sm"
                                aria-label={`Edit ${item.name}`}
                                title={`Edit ${item.name}`}
                                onClick={() => edit(item)}
                              >
                                <Pencil aria-hidden="true" />
                              </Button>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                <AccountTablePagination pagination={studentPagination} />
                {studentPagination.total === 0 && <Empty title="No students match this search" />}
              </section>
              <section className="family-account-group" aria-label="Parents accounts">
                <div className="family-account-heading">
                  <h3>Parents</h3>
                  <div className="family-account-search">
                    <Search aria-hidden="true" size={16} />
                    <Input type="search" aria-label="Search parents"
                      placeholder="Search parents…" value={parentQuery}
                      onChange={(event) => setParentQuery(event.target.value)} />
                  </div>
                </div>
                <div className="admin-table-wrap">
                  <table className="admin-table" aria-label="Parents">
                    <thead>
                      <tr><th>Name</th><th>Last login</th><th>Actions</th></tr>
                    </thead>
                    <tbody>
                      {pagedParents.map((item) => (
                          <tr key={item.id}>
                            <td>
                              <strong>{item.name}</strong>
                              <br />
                              <small>@{item.username}</small>
                            </td>
                            <td>{lastLogin(item.lastLoginAt)}</td>
                            <td>
                              <Button
                                variant="outline"
                                onClick={() => setResetTarget(item)}
                              >
                                Reset password
                              </Button>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                <AccountTablePagination pagination={parentPagination} />
                {parentPagination.total === 0 && <Empty title="No parents match this search" />}
              </section>
            </section>
            <CreateOperatorAccount
              accounts={p.data.accounts.filter((account) => account.role === 'operator')}
              refresh={p.refresh}
            />
            <section className="panel spaced">
              <h2>Recent account security activity</h2>
              <label htmlFor="security-activity-search">
                Search account activity
                <Input
                  id="security-activity-search"
                  aria-describedby="security-activity-search-help"
                  type="search"
                  value={securitySearch}
                  onChange={(event) => setSecuritySearch(event.target.value)}
                  placeholder="Search by event, account, actor or date"
                />
              </label>
              <p id="security-activity-search-help">
                Search filters the latest 100 events by activity, account, actor, date or details.
              </p>
              <p>Showing {securityRows.length} of {securityEvents.length} recent events.</p>
              {securityRows.length > 0 ? (
                <div className="admin-table-wrap">
                  <table className="admin-table" aria-label="Recent account security activity">
                    <thead>
                      <tr><th>Activity</th><th>Account</th><th>Performed by</th><th>Date and time</th><th>Details</th></tr>
                    </thead>
                    <tbody>
                      {securityRows.map(({ event, activity, account, occurredAt, details }, index) => (
                        <tr key={`${event.occurredAt}-${event.targetRef}-${index}`}>
                          <td>{activity}</td><td>{account}</td><td>{event.actorName}</td>
                          <td>{occurredAt}</td><td>{details}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p>{securityEvents.length ? 'No activity matches your search.' : 'No account activity yet.'}</p>
              )}
            </section>
            <Dialog
              open={Boolean(resetTarget)}
              onOpenChange={(open) => {
                if (!open) setResetTarget(null);
              }}
            >
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>
                    Reset {resetTarget?.name}&apos;s password?
                  </DialogTitle>
                  <DialogDescription>
                    AKURU will revoke every active session and generate a
                    temporary password. The password will be shown only once.
                  </DialogDescription>
                </DialogHeader>
                <div className="button-row">
                  <Button
                    variant="outline"
                    onClick={() => setResetTarget(null)}
                  >
                    Cancel
                  </Button>
                  <Button disabled={busy} onClick={() => void resetPassword()}>
                    {busy ? 'Resetting…' : 'Reset password'}
                  </Button>
                </div>
              </DialogContent>
            </Dialog>
            <Dialog
              open={Boolean(resetResult)}
              onOpenChange={(open) => {
                if (!open) setResetResult(null);
              }}
            >
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Temporary password created</DialogTitle>
                  <DialogDescription>
                    Give this password securely to @{resetResult?.username}.
                    AKURU cannot show it again. The user must replace it at the
                    next login.
                  </DialogDescription>
                </DialogHeader>
                <div
                  className="temporary-password"
                  aria-label="Generated temporary password"
                >
                  <code>{resetResult?.temporaryPassword}</code>
                </div>
                <p>
                  {resetResult?.sessionsRevoked || 0} existing session(s)
                  revoked.
                </p>
                <div className="button-row">
                  <Button
                    variant="outline"
                    onClick={() =>
                      void navigator.clipboard
                        .writeText(resetResult?.temporaryPassword || '')
                        .then(() => p.notify('Temporary password copied.'))
                    }
                  >
                    Copy password
                  </Button>
                  <Button onClick={() => setResetResult(null)}>Done</Button>
                </div>
              </DialogContent>
            </Dialog>
          </>
        )}
        {p.view === 'ai-accounts' && <AIAccountsPanel notify={p.notify} />}
        {p.view === 'tutor-presets' && <TutorPresetAdmin notify={p.notify} />}
        {p.view === 'tutor-quotas' && <TutorQuotaAdmin notify={p.notify} />}
        {p.view === 'tutor-history' && <TutorHistory admin notify={p.notify} />}
        {p.view === 'assessment-audit' && (
          <AssessmentAuditPanel notify={p.notify} />
        )}
        {p.view === 'media' && <MediaAdmin data={p.data} notify={p.notify} />}
        {p.view === 'evaluations' && (
          <EvaluationAdmin data={p.data} notify={p.notify} />
        )}
        {p.view === 'operations' && <OperationsAdmin />}
        {p.view === 'flashcards' && <FlashcardAdmin notify={p.notify} />}
        {p.view === 'blueprints' && (
          <>
            <AdvancedPanel title="Create a mock blueprint">
              {' '}
              <form
                className="panel stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  void run(
                    () =>
                      api('assessments/admin/blueprints', {
                        name: blueprintName,
                        subjectId: subject,
                        ...(courseOnly ? { courseId: blueprintCourseId } : {
                          grade: Number(grade.replace('Grade ', '')),
                          term: Number(term.replace('Term', '')),
                        }),
                        mode: 'mock',
                        targetMarks: Number(blueprintMarks),
                        durationMinutes: Number(blueprintMinutes),
                        questionCount: Number(blueprintQuestions),
                        skills: blueprintSkills
                          .split(',')
                          .map((x) => x.trim())
                          .filter(Boolean),
                        difficultyProfile: {
                          mixed: Number(blueprintQuestions),
                        },
                      }),
                    'Published mock blueprint created.',
                  );
                }}
              >
                {courseOnly ? (
                  <>
                    <Picker label="Course" value={blueprintCourseId} onChange={(value) => {
                      setBlueprintCourseId(value);
                      setSubject(courseSubjects(value)[0]?.id || '');
                    }} options={courseOptions} />
                    <Picker label="Subject" value={subject} onChange={setSubject}
                      options={courseSubjects(blueprintCourseId).map((item) => ({ value: item.id, label: item.name }))} />
                  </>
                ) : <>{subjectPicker}{gradeTerm}</>}
                <Field
                  label="Blueprint name"
                  value={blueprintName}
                  onChange={setBlueprintName}
                />
                <div className="three-cols">
                  <Field
                    label="Target marks"
                    type="number"
                    value={blueprintMarks}
                    onChange={setBlueprintMarks}
                  />
                  <Field
                    label="Duration in minutes"
                    type="number"
                    value={blueprintMinutes}
                    onChange={setBlueprintMinutes}
                  />
                  <Field
                    label="Question count"
                    type="number"
                    value={blueprintQuestions}
                    onChange={setBlueprintQuestions}
                  />
                </div>
                <Field
                  label="Skills, separated by commas"
                  value={blueprintSkills}
                  onChange={setBlueprintSkills}
                />
                <p className="source-note">
                  AKURU reports a shortage if approved eligible questions cannot
                  meet the exact marks and question count.
                </p>
                <Button className="primary" type="submit" disabled={busy}>
                  Create and publish blueprint
                </Button>
              </form>
            </AdvancedPanel>
            <div className="learner-grid spaced">
              {p.data.assessmentBlueprints.map((blueprint) => (
                <section className="panel" key={blueprint.id}>
                  <h3>{blueprint.name}</h3>
                  <p>
                    {
                      p.data.subjects.find(
                        (item) => item.id === blueprint.subjectId,
                      )?.name
                    }{' '}
                    · {courseOnly ? courseOptions.find((item) => item.value === blueprint.courseId)?.label : `Grade ${blueprint.grade} · Term${blueprint.term}`}
                  </p>
                  <p>
                    {blueprint.questionCount} questions ·{' '}
                    {blueprint.targetMarks} marks · {blueprint.durationMinutes}{' '}
                    minutes
                  </p>
                </section>
              ))}
            </div>
          </>
        )}
        {(p.view === 'library' || textbookReviewMode) &&
          !officialPaperReviewId && (
            <>
              {!textbookReviewMode && (
                <AdvancedPanel title="Upload an exam document">
                  <section className="panel stack">
                    <h2>Upload a learning document</h2>
                    {courseOnly ? (
                      <>
                        <Picker label="Course" value={documentCourseId} options={courseOptions}
                          onChange={(value) => { setDocumentCourseId(value); setPaperId(''); setSubject(courseSubjects(value)[0]?.id || ''); }} />
                        <Picker label="Subject" value={subject} onChange={setSubject}
                          options={courseSubjects(documentCourseId).map((item) => ({ value: item.id, label: item.name }))} />
                      </>
                    ) : subjectPicker}
                    <Picker
                      label="Document type"
                      value={kind}
                      onChange={setKind}
                      options={options(
                        p.data.catalog.kinds.filter(
                          (item) => item !== 'Textbook',
                        ),
                      )}
                    />
                    {kind === 'Past paper' && (
                      <>
                        <Picker
                          label="Existing subject textbook"
                          value={textbookId}
                          onChange={setTextbookId}
                          options={books.map((b) => ({
                            value: b.id,
                            label: b.name,
                          }))}
                        />
                        <p>
                          A same-subject textbook must exist before a past paper
                          can be uploaded. Unit approval is added in Step 6.
                        </p>
                      </>
                    )}
                    <Field
                      label="Edition"
                      value={edition}
                      onChange={setEdition}
                    />
                    <Field
                      label="Publication year"
                      value={publicationYear}
                      onChange={setPublicationYear}
                      type="number"
                    />
                    <Field
                      label="Exam session"
                      value={examSession}
                      onChange={setExamSession}
                    />
                    <Field
                      label="Component"
                      value={component}
                      onChange={setComponent}
                    />
                    <Field
                      label="Variant"
                      value={variant}
                      onChange={setVariant}
                    />
                    <Field
                      label="Publisher"
                      value={publisher}
                      onChange={setPublisher}
                    />
                    <Field label="ISBN" value={isbn} onChange={setIsbn} />
                    <Field
                      label="Source URL"
                      value={sourceUrl}
                      onChange={setSourceUrl}
                      type="url"
                    />
                    {['Marking scheme', 'Examiner report'].includes(kind) && (
                      <Picker
                        label="Related past paper"
                        value={paperId}
                        onChange={setPaperId}
                        options={papers.map((b) => ({
                          value: b.id,
                          label: b.name,
                        }))}
                      />
                    )}
                    <label htmlFor="admin-document-file">
                      Document file · PDF, PNG or JPEG, up to 50 MB
                      <Input
                        id="admin-document-file"
                        type="file"
                        aria-label="Document file"
                        accept="application/pdf,image/png,image/jpeg"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f)
                            void run(
                              () =>
                                uploadLearningDocument(f, {
                                  courseId: courseOnly ? documentCourseId : 'igcse',
                                  subjectId: subject,
                                  kind: documentKinds[
                                    kind as keyof typeof documentKinds
                                  ],
                                  title: f.name.replace(/\.[^.]+$/, ''),
                                  edition: edition || undefined,
                                  year: publicationYear || undefined,
                                  session: examSession || undefined,
                                  component: component || undefined,
                                  variant: variant || undefined,
                                  publisher: publisher || undefined,
                                  isbn: isbn || undefined,
                                  sourceUrl: sourceUrl || undefined,
                                  sourceDocumentId: [
                                    'Marking scheme',
                                    'Examiner report',
                                  ].includes(kind)
                                    ? paperId
                                    : undefined,
                                }),
                              'Uploaded for admin review.',
                            );
                          e.target.value = '';
                        }}
                      />
                    </label>
                  </section>
                </AdvancedPanel>
              )}
              <section className="panel spaced stack">
                <div className="spread">
                  <h2>
                    {requestedReviewDocument && doc
                      ? doc.name
                      : textbookReviewMode
                        ? 'Review textbook documents'
                        : 'Review exam documents'}
                  </h2>
                  {textbookReviewMode && requestedReviewDocument && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        p.navigate(
                          requestedTextbook
                            ? `/admin/textbooks/review?textbook=${encodeURIComponent(requestedTextbook)}`
                            : '/admin/textbooks/review',
                        )
                      }
                    >
                      Return to review list
                    </Button>
                  )}
                </div>
                {(!textbookReviewMode || !requestedReviewDocument) && (
                  <>
                    <fieldset className="catalogue-filters">
                      <legend>Filter review work</legend>
                      <div className="three-cols">
                        <label
                          className="stack"
                          htmlFor="review-document-search"
                        >
                          Search
                          <Input
                            id="review-document-search"
                            type="search"
                            value={reviewSearch}
                            onChange={(event) =>
                              setReviewSearch(event.target.value)
                            }
                            placeholder="Document, textbook, Unit or Topic"
                          />
                        </label>
                        <Picker
                          label="Subject"
                          value={reviewSubject}
                          onChange={setReviewSubject}
                          options={[
                            { value: 'all', label: 'All subjects' },
                            ...p.data.subjects.map((item) => ({
                              value: item.id,
                              label: item.name,
                            })),
                          ]}
                        />
                        <Picker
                          label={
                            textbookReviewMode ? 'Status' : 'Processing status'
                          }
                          value={reviewStatus}
                          onChange={setReviewStatus}
                          options={[
                            { value: 'all', label: 'All statuses' },
                            ...Array.from(
                              new Set(
                                visibleDocuments.map((item) => item.status),
                              ),
                            ).map((value) => ({
                              value,
                              label: value.replaceAll('_', ' '),
                            })),
                          ]}
                        />
                      </div>
                      <div className="button-row">
                        <Button
                          variant="outline"
                          onClick={() =>
                            setFilters({ q: '', subject: 'all', status: 'all' })
                          }
                        >
                          Clear filters
                        </Button>
                        <span>
                          {filteredDocuments.length} document
                          {filteredDocuments.length === 1 ? '' : 's'}
                        </span>
                      </div>
                    </fieldset>
                    <div className="admin-table-wrap">
                      <table className="admin-table">
                        <thead>
                          <tr>
                            <th>Document</th>
                            {textbookReviewMode && (
                              <>
                                <th>Textbook</th>
                                <th>Unit/Module</th>
                                <th>Topic</th>
                              </>
                            )}
                            <th>Subject</th>
                            <th>
                              {textbookReviewMode ? 'Status' : 'Workflow'}
                            </th>
                            <th>Extraction progress</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredDocuments.map((document) => (
                            <tr key={document.id}>
                              <td>
                                <strong>{document.name}</strong>
                                {document.processingError && (
                                  <p className="error">
                                    {document.processingError}
                                  </p>
                                )}
                              </td>
                              {textbookReviewMode && (
                                <>
                                  <td>
                                    {document.textbookTitle || 'Not attached'}
                                  </td>
                                  <td>
                                    {document.groupCode
                                      ? `${document.groupCode} · ${document.groupTitle}`
                                      : '—'}
                                  </td>
                                  <td>
                                    {document.topicCode
                                      ? `${document.topicCode} · ${document.topicTitle}`
                                      : '—'}
                                  </td>
                                </>
                              )}
                              <td>{document.subject}</td>
                              <td>
                                {!textbookReviewMode &&
                                [
                                  'Past paper',
                                  'Marking scheme',
                                  'Examiner report',
                                ].includes(document.kind) ? (
                                  <ExamDocumentWorkflow
                                    workflow={examWorkflows.data[document.id]}
                                    error={examWorkflows.error}
                                    navigate={p.navigate}
                                  />
                                ) : (
                                  <StatusBadge status={document.status} />
                                )}
                              </td>
                              <td>
                                <span
                                  aria-label={`Extraction progress: ${document.processingProgress ?? 0}%`}
                                  title="Document processing only; not review completion or accuracy confidence."
                                >
                                  <MetadataBadge>
                                    {document.processingProgress ?? 0}%
                                  </MetadataBadge>
                                </span>
                              </td>
                              <td>
                                <div className="button-row">
                                  <Button
                                    onClick={() => {
                                      setDocId(document.id);
                                      setFilters({
                                        record:
                                          document.publicRef || document.id,
                                      });
                                      setExtraction(null);
                                      setDocumentJob(null);
                                      if (textbookReviewMode)
                                        p.navigate(
                                          `/admin/textbooks/review/${document.publicRef || document.id}`,
                                        );
                                    }}
                                  >
                                    {document.status === 'published'
                                      ? 'View published source'
                                      : 'Review'}
                                  </Button>
                                  {document.kind === 'Past paper' && (
                                    <Button
                                      variant="outline"
                                      onClick={() =>
                                        p.navigate(
                                          `/admin/exam-documents/review/${document.id}`,
                                        )
                                      }
                                    >
                                      Review questions
                                    </Button>
                                  )}
                                  {document.status === 'failed' && (
                                    <Button
                                      variant="outline"
                                      onClick={() =>
                                        void run(
                                          () => retryDocument(document.id),
                                          'Document processing queued again.',
                                        )
                                      }
                                    >
                                      Retry
                                    </Button>
                                  )}
                                  <Button
                                    variant="outline"
                                    onClick={() => {
                                      if (
                                        window.confirm(
                                          `Remove ${document.name} from AKURU?`,
                                        )
                                      )
                                        void run(
                                          () => removeDocument(document.id),
                                          'Document removed.',
                                        );
                                    }}
                                  >
                                    Remove
                                  </Button>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {!filteredDocuments.length && (
                      <p>No documents match these filters.</p>
                    )}
                  </>
                )}
                {!textbookReviewMode && (
                  <Picker
                    label="Document to review"
                    value={docId}
                    onChange={(v) => {
                      setDocId(v);
                      setExtraction(null);
                      setDocumentJob(null);
                      setExtractionError('');
                    }}
                    options={filteredDocuments.map((d) => ({
                      value: d.id,
                      label: `${d.name} · ${d.subject} · ${d.kind} · ${d.status}`,
                    }))}
                  />
                )}
                {requestedReviewDocument && !doc && (
                  <p role="alert">
                    This textbook document is unavailable. Return to the review
                    list and select a document.
                  </p>
                )}
                {doc && (
                  <>
                    <a
                      href={`/api/v1/documents/${doc.id}/content`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open original document
                    </a>
                    {documentJob && (
                      <div className="small panel">
                        <strong>Extraction job history</strong>
                        <p>
                          {documentJob.stage.replaceAll('_', ' ')} ·{' '}
                          {documentJob.status === 'needs_review'
                            ? 'finished; review was requested after extraction'
                            : documentJob.status.replaceAll('_', ' ')}{' '}
                          · {documentJob.progress}% · attempt{' '}
                          {documentJob.attemptCount}
                        </p>
                        <p>
                          {doc.kind === 'Textbook'
                            ? 'Current Topic source status'
                            : 'Current document status'}
                          : <strong>{doc.status.replaceAll('_', ' ')}</strong>
                        </p>
                        <p>Extractor: {documentJob.extractionVersion}</p>
                      </div>
                    )}
                    {doc.kind === 'Textbook' && (
                      <section className="panel stack">
                        <strong>Topic-based textbook workflow</strong>
                        <p>
                          Create the textbook, its Unit or Module groups, and
                          topics in Textbook structure. Attach each scanned PDF
                          or image directly to its topic, review extraction
                          quality, then publish that topic independently.
                        </p>
                      </section>
                    )}
                    {[
                      'Past paper',
                      'Marking scheme',
                      'Examiner report',
                    ].includes(doc.kind) &&
                      ['needs_review', 'completed'].includes(doc.status) && (
                        <section className="panel stack">
                          <div className="spread">
                            <div>
                              <strong>Official material review</strong>
                              <p>
                                Reconcile every question or linked entry against
                                the rendered source before publication.
                              </p>
                            </div>
                            <Button
                              variant="outline"
                              onClick={() =>
                                void run(async () => {
                                  setOfficialReview(
                                    await proposeOfficialMaterialReview(doc.id),
                                  );
                                }, 'Official material proposal created from extracted evidence.')
                              }
                            >
                              Propose inventory
                            </Button>
                          </div>
                          {officialReview && (
                            <>
                              <div className="two-cols">
                                <Field
                                  label="Expected complete item count"
                                  type="number"
                                  value={String(
                                    officialReview.expectedItemCount,
                                  )}
                                  onChange={(value) =>
                                    setOfficialReview({
                                      ...officialReview,
                                      expectedItemCount: Number(value),
                                    })
                                  }
                                />
                                <div className="check-label spaced">
                                  <Checkbox
                                    aria-label="Confirm the complete source inventory"
                                    checked={
                                      officialReview.completenessConfirmed
                                    }
                                    onCheckedChange={(yes) =>
                                      setOfficialReview({
                                        ...officialReview,
                                        completenessConfirmed: Boolean(yes),
                                      })
                                    }
                                  />
                                  <span>
                                    I checked the entire source and this
                                    inventory is complete
                                  </span>
                                </div>
                              </div>
                              {officialReview.questions.map(
                                (question, index) => (
                                  <article
                                    className="panel stack"
                                    key={`${question.number}-${index}`}
                                  >
                                    <div className="two-cols">
                                      <Field
                                        label="Question / subpart number"
                                        value={question.number}
                                        onChange={(value) =>
                                          setOfficialReview({
                                            ...officialReview,
                                            questions:
                                              officialReview.questions.map(
                                                (row, i) =>
                                                  i === index
                                                    ? { ...row, number: value }
                                                    : row,
                                              ),
                                          })
                                        }
                                      />
                                      <Field
                                        label="Marks"
                                        type="number"
                                        value={String(question.marks)}
                                        onChange={(value) =>
                                          setOfficialReview({
                                            ...officialReview,
                                            questions:
                                              officialReview.questions.map(
                                                (row, i) =>
                                                  i === index
                                                    ? {
                                                        ...row,
                                                        marks: Number(value),
                                                      }
                                                    : row,
                                              ),
                                          })
                                        }
                                      />
                                    </div>
                                    <Field
                                      label="Shared stem"
                                      multiline
                                      value={question.sharedStem}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          questions:
                                            officialReview.questions.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      sharedStem: value,
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <Field
                                      label="Complete question prompt"
                                      multiline
                                      value={question.prompt}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          questions:
                                            officialReview.questions.map(
                                              (row, i) =>
                                                i === index
                                                  ? { ...row, prompt: value }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <Field
                                      label="Equations · one per line"
                                      multiline
                                      value={question.equations.join('\n')}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          questions:
                                            officialReview.questions.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      equations: value
                                                        .split('\n')
                                                        .filter(Boolean),
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <p className="small">
                                      Source:{' '}
                                      {question.sourceLocations
                                        .map((source) => `page ${source.page}`)
                                        .join(', ')}{' '}
                                      · {question.assetIds.length} retained
                                      asset(s)
                                    </p>
                                  </article>
                                ),
                              )}
                              {officialReview.markSchemeEntries.map(
                                (entry, index) => (
                                  <article
                                    className="panel stack"
                                    key={`${entry.questionNumber}-${index}`}
                                  >
                                    <div className="two-cols">
                                      <Field
                                        label="Question / subpart number"
                                        value={entry.questionNumber}
                                        onChange={(value) =>
                                          setOfficialReview({
                                            ...officialReview,
                                            markSchemeEntries:
                                              officialReview.markSchemeEntries.map(
                                                (row, i) =>
                                                  i === index
                                                    ? {
                                                        ...row,
                                                        questionNumber: value,
                                                      }
                                                    : row,
                                              ),
                                          })
                                        }
                                      />
                                      <Field
                                        label="Maximum marks"
                                        type="number"
                                        value={String(entry.maxMarks)}
                                        onChange={(value) =>
                                          setOfficialReview({
                                            ...officialReview,
                                            markSchemeEntries:
                                              officialReview.markSchemeEntries.map(
                                                (row, i) =>
                                                  i === index
                                                    ? {
                                                        ...row,
                                                        maxMarks: Number(value),
                                                      }
                                                    : row,
                                              ),
                                          })
                                        }
                                      />
                                    </div>
                                    <Field
                                      label="Marking points · one per line"
                                      multiline
                                      value={entry.markingPoints
                                        .map(
                                          (point) =>
                                            `${point.code}|${point.kind}|${point.text}`,
                                        )
                                        .join('\n')}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          markSchemeEntries:
                                            officialReview.markSchemeEntries.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      markingPoints: value
                                                        .split('\n')
                                                        .filter(Boolean)
                                                        .map(
                                                          (
                                                            line,
                                                            pointIndex,
                                                          ) => {
                                                            const [
                                                              codeValue,
                                                              kindValue,
                                                              ...textValue
                                                            ] = line.split('|');
                                                            return {
                                                              code:
                                                                codeValue ||
                                                                `P${pointIndex + 1}`,
                                                              kind: [
                                                                'method',
                                                                'accuracy',
                                                                'independent',
                                                                'communication',
                                                              ].includes(
                                                                kindValue,
                                                              )
                                                                ? (kindValue as
                                                                    | 'method'
                                                                    | 'accuracy'
                                                                    | 'independent'
                                                                    | 'communication')
                                                                : 'other',
                                                              text:
                                                                textValue.join(
                                                                  '|',
                                                                ) ||
                                                                kindValue ||
                                                                line,
                                                            };
                                                          },
                                                        ),
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <Field
                                      label="Accepted alternatives · one per line"
                                      multiline
                                      value={entry.alternatives.join('\n')}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          markSchemeEntries:
                                            officialReview.markSchemeEntries.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      alternatives: value
                                                        .split('\n')
                                                        .filter(Boolean),
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <p className="small">
                                      Source:{' '}
                                      {entry.sourceLocations
                                        .map((source) => `page ${source.page}`)
                                        .join(', ')}
                                    </p>
                                  </article>
                                ),
                              )}
                              {officialReview.examinerComments.map(
                                (comment, index) => (
                                  <article
                                    className="panel stack"
                                    key={`${comment.questionNumber}-${index}`}
                                  >
                                    <Field
                                      label="Question / subpart number"
                                      value={comment.questionNumber}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          examinerComments:
                                            officialReview.examinerComments.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      questionNumber: value,
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <Field
                                      label="Common mistakes · one per line"
                                      multiline
                                      value={comment.commonMistakes.join('\n')}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          examinerComments:
                                            officialReview.examinerComments.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      commonMistakes: value
                                                        .split('\n')
                                                        .filter(Boolean),
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <Field
                                      label="Examiner advice · one per line"
                                      multiline
                                      value={comment.advice.join('\n')}
                                      onChange={(value) =>
                                        setOfficialReview({
                                          ...officialReview,
                                          examinerComments:
                                            officialReview.examinerComments.map(
                                              (row, i) =>
                                                i === index
                                                  ? {
                                                      ...row,
                                                      advice: value
                                                        .split('\n')
                                                        .filter(Boolean),
                                                    }
                                                  : row,
                                            ),
                                        })
                                      }
                                    />
                                    <p className="small">
                                      Source:{' '}
                                      {comment.sourceLocations
                                        .map((source) => `page ${source.page}`)
                                        .join(', ')}
                                    </p>
                                  </article>
                                ),
                              )}
                              <div className="button-row">
                                <Button
                                  variant="outline"
                                  onClick={() =>
                                    void run(async () => {
                                      setOfficialReview(
                                        await saveOfficialMaterialReview(
                                          doc.id,
                                          officialReview,
                                        ),
                                      );
                                    }, 'Official material review saved.')
                                  }
                                >
                                  Save review
                                </Button>
                                <Button
                                  className="primary"
                                  disabled={
                                    officialReview.status === 'published' ||
                                    !officialReview.completenessConfirmed
                                  }
                                  onClick={() => {
                                    if (
                                      window.confirm(
                                        `Publish the attested ${officialReview.expectedItemCount}-item inventory for ${doc.name}?`,
                                      )
                                    )
                                      void run(async () => {
                                        setOfficialReview(
                                          await publishOfficialMaterialReview(
                                            doc.id,
                                            officialReview.kind !==
                                              'past_paper',
                                          ),
                                        );
                                      }, 'Official material published.');
                                  }}
                                >
                                  Publish official material
                                </Button>
                              </div>
                            </>
                          )}
                        </section>
                      )}
                    {extractionError && (
                      <p className="error" role="alert">
                        {extractionError}
                      </p>
                    )}
                    {doc.status === 'published' && (
                      <div className="source-note stack">
                        <strong>Published source · read-only.</strong>
                        <p>
                          Create a separate review revision to correct several
                          sections. Students keep the current published version
                          until you confirm the revised document and publish the
                          Topic again.
                        </p>
                        {doc.kind === 'Textbook' &&
                          doc.sourceRole !== 'visual_reference' && (
                            <Button
                              variant="outline"
                              disabled={busy}
                              onClick={() => {
                                if (
                                  !window.confirm(
                                    'Create an editable copy of this published textbook source? The current Student version will stay available until you publish the Topic again.',
                                  )
                                )
                                  return;
                                void run(async () => {
                                  const revision =
                                    await createDocumentReviewRevision(doc.id);
                                  await p.refresh();
                                  setDocId(revision.id);
                                  setExtraction(
                                    await getDocumentExtraction(revision.id),
                                  );
                                  setShowFinalDocument(false);
                                  p.navigate(
                                    `/admin/textbooks/review/document_${revision.id.replaceAll('-', '')}`,
                                  );
                                }, 'Review revision created. Edit and save the sections you want to correct.');
                              }}
                            >
                              Create review revision
                            </Button>
                          )}
                      </div>
                    )}
                    {doc.kind === 'Textbook' &&
                      doc.status !== 'published' &&
                      doc.sourceRole !== 'visual_reference' && (
                        <div className="source-note stack">
                          <strong>Editing reviewed text</strong>
                          <p>
                            You can change several sections before republishing.
                            Save changed sections, inspect the complete revised
                            document, and publish the Topic once from Textbook
                            structure.
                          </p>
                          <Button
                            variant="outline"
                            disabled={busy || !extraction}
                            onClick={() => {
                              void saveAllReviewChanges();
                            }}
                          >
                            Save all changed sections
                          </Button>
                        </div>
                      )}
                    {(textbookReviewMode ||
                      doc.kind === 'Reference material') &&
                      extraction &&
                      !visualReferenceReview &&
                      doc.status !== 'published' && (
                        <div className="button-row">
                          <Button
                            className={showFinalDocument ? '' : 'primary'}
                            variant={showFinalDocument ? 'outline' : 'default'}
                            onClick={() => setShowFinalDocument(false)}
                          >
                            Review pages and blocks
                          </Button>
                          <Button
                            className={showFinalDocument ? 'primary' : ''}
                            variant={showFinalDocument ? 'default' : 'outline'}
                            onClick={() => setShowFinalDocument(true)}
                          >
                            Review complete document
                          </Button>
                        </div>
                      )}
                    {showFinalDocument &&
                      doc &&
                      extraction &&
                      !visualReferenceReview && (
                        <FinalDocumentReviewWorkspace
                          key={doc.id}
                          documentId={doc.id}
                          notify={p.notify}
                          extractionChanged={setExtraction}
                          readOnly={doc.status === 'published'}
                        />
                      )}
                    {doc.kind === 'Reference material' &&
                      doc.status === 'completed' && (
                        <div className="source-note stack">
                          <strong>
                            Release this reviewed reference to students
                          </strong>
                          <p>
                            First confirm the complete document above. Only
                            students enrolled in this subject will be able to
                            open the original PDF.
                          </p>
                          <Button
                            className="primary"
                            disabled={busy}
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Publish ${doc.name} for enrolled students?`,
                                )
                              )
                                void run(
                                  () => publishReferenceDocument(doc.id),
                                  'Reference published for enrolled students.',
                                );
                            }}
                          >
                            Publish student reference
                          </Button>
                        </div>
                      )}
                    {!showFinalDocument &&
                      doc.status !== 'published' &&
                      extractionReview && (
                        <section
                          className="extraction-review-summary stack"
                          aria-labelledby="extraction-review-summary-title"
                        >
                          <div className="spread">
                            <div>
                              <strong id="extraction-review-summary-title">
                                Extraction review progress
                              </strong>
                              <p className="small">
                                {visualReferenceReview
                                  ? 'Confirm every Printed page label. OCR text is excluded from retrieval and does not need correction.'
                                  : 'Review every red item and confirm every Printed page label before publishing this textbook topic.'}
                              </p>
                            </div>
                            <ReviewBadge
                              state={
                                extractionReview.pendingPages.length
                                  ? 'required'
                                  : 'complete'
                              }
                            >
                              {extractionReview.pendingPages.length
                                ? 'Review required'
                                : 'Reviewed'}
                            </ReviewBadge>
                          </div>
                          <div
                            className="extraction-review-stats"
                            aria-label="Extraction review statistics"
                          >
                            <div>
                              <strong>{extractionReview.totalPages}</strong>
                              <span>Total pages</span>
                            </div>
                            <div>
                              <strong>
                                {extractionReview.pendingPages.length}
                              </strong>
                              <span>Pages to review</span>
                            </div>
                            <div>
                              <strong>
                                {extractionReview.totalPages -
                                  extractionReview.pendingPages.length}
                              </strong>
                              <span>Reviewed pages</span>
                            </div>
                            <div>
                              <strong>{extractionReview.pendingBlocks}</strong>
                              <span>Blocks to review</span>
                            </div>
                            <div>
                              <strong>
                                {extractionReview.totalBlocks -
                                  extractionReview.pendingBlocks}
                              </strong>
                              <span>Cleared blocks</span>
                            </div>
                          </div>
                          {visualReferenceReview &&
                            extractionReview.pendingPages.length > 0 &&
                            extraction?.pages.every((page) =>
                              page.printedPageLabel?.trim(),
                            ) && (
                              <div className="source-note stack">
                                <p>
                                  The Printed page labels are present but some
                                  have not been confirmed by an Admin. Compare
                                  them with the original pages before
                                  confirming.
                                </p>
                                <Button
                                  variant="outline"
                                  disabled={busy}
                                  onClick={() => {
                                    if (
                                      !window.confirm(
                                        `Have you checked the saved Printed page labels against all ${extraction?.pages.length ?? 0} original pages? Unsaved edits are not included.`,
                                      )
                                    )
                                      return;
                                    void run(async () => {
                                      setExtraction(
                                        await confirmVisualReferenceLabels(
                                          doc.id,
                                        ),
                                      );
                                    }, 'All saved Visual Reference page labels confirmed.');
                                  }}
                                >
                                  Confirm all saved page labels
                                </Button>
                              </div>
                            )}
                          {extractionReview.pendingPages.length > 0 && (
                            <nav
                              className="extraction-page-links"
                              aria-label="Pages requiring review"
                            >
                              <strong>Go to page:</strong>
                              {extractionReview.pendingPages.map((page) => (
                                <a
                                  key={page.id}
                                  href={`#extraction-page-${page.pageNumber}`}
                                >
                                  Page {page.pageNumber}
                                </a>
                              ))}
                            </nav>
                          )}
                        </section>
                      )}
                    {!showFinalDocument &&
                      (doc.status !== 'published' || visualReferenceReview) &&
                      extraction?.pages.map((page) => {
                        const pendingBlocks = visualReferenceReview
                          ? 0
                          : page.blocks.filter((block) => block.needsReview)
                              .length;
                        const blockReviews = page.blocks.filter(
                          (block) => block.metadata.adminReviewed === true,
                        ).length;
                        const pageLabelComplete =
                          Boolean(page.printedPageLabel?.trim()) &&
                          (!visualReferenceReview ||
                            page.metadata.printedPageLabelConfirmed === true);
                        const completedReviews = visualReferenceReview
                          ? Number(pageLabelComplete)
                          : blockReviews + Number(pageLabelComplete);
                        const requiredReviews = visualReferenceReview
                          ? 1
                          : pendingBlocks + blockReviews + 1;
                        const pageComplete =
                          pageLabelComplete && pendingBlocks === 0;
                        const pageStatus = pageComplete
                          ? 'Fully reviewed'
                          : completedReviews > 0
                            ? 'Partially reviewed'
                            : visualReferenceReview &&
                                page.printedPageLabel?.trim()
                              ? 'Confirm page label'
                              : 'Needs page label';
                        const hideReviewed = Boolean(
                          hideReviewedBlocks[page.id],
                        );
                        const reviewGroups = groupExtractionBlocks(page.blocks);
                        const visibleGroups = hideReviewed
                          ? reviewGroups.filter((group) =>
                              group.some((block) => block.needsReview),
                            )
                          : reviewGroups;
                        const visibleBlockCount = visibleGroups.reduce(
                          (count, group) => count + group.length,
                          0,
                        );
                        return (
                          <details
                            className="panel extraction-page-review"
                            id={`extraction-page-${page.pageNumber}`}
                            key={`page-${page.pageNumber}`}
                          >
                            <summary className="extraction-page-header">
                              <div>
                                <strong>
                                  Extracted page {page.pageNumber}
                                </strong>
                                <p>
                                  {page.method} ·{' '}
                                  {Math.round(page.confidence * 100)}%
                                  extraction confidence
                                </p>
                              </div>
                              <div
                                className="extraction-page-review-counts"
                                aria-label={`Page ${page.pageNumber} review summary`}
                              >
                                <span>
                                  <strong>{requiredReviews}</strong> required
                                </span>
                                <span>
                                  <strong>{completedReviews}</strong> completed
                                </span>
                                <span>
                                  <strong>
                                    {visualReferenceReview
                                      ? requiredReviews - completedReviews
                                      : pendingBlocks}
                                  </strong>{' '}
                                  remaining
                                </span>
                              </div>
                              <ReviewBadge
                                state={
                                  pageComplete
                                    ? 'complete'
                                    : completedReviews > 0
                                      ? 'partial'
                                      : 'required'
                                }
                              >
                                {pageStatus}
                              </ReviewBadge>
                            </summary>
                            <div className="stack extraction-page-body">
                              {visualReferenceReview && (
                                <div className="source-note">
                                  <strong>
                                    Visual reference review — OCR excluded from
                                    retrieval
                                  </strong>
                                  <p>
                                    Confirm the Printed page label. Extracted
                                    OCR blocks remain available as read-only
                                    provenance and are not required review work.
                                  </p>
                                  {doc?.textbookRef && (
                                    <Button
                                      variant="outline"
                                      onClick={() =>
                                        p.navigate(
                                          `/admin/textbooks/${doc.textbookRef}`,
                                        )
                                      }
                                    >
                                      Manage selected visuals
                                    </Button>
                                  )}
                                  <details>
                                    <summary>View OCR provenance</summary>
                                    <pre className="source-note">
                                      {page.blocks
                                        .map((block) => block.text)
                                        .filter(Boolean)
                                        .join('\n\n') ||
                                        'No OCR text was extracted from this page.'}
                                    </pre>
                                  </details>
                                </div>
                              )}
                              {!visualReferenceReview && (
                                <div className="button-row extraction-block-visibility">
                                  <Button
                                    variant="outline"
                                    aria-pressed={hideReviewed}
                                    onClick={() =>
                                      setHideReviewedBlocks((current) => ({
                                        ...current,
                                        [page.id]: !hideReviewed,
                                      }))
                                    }
                                  >
                                    {hideReviewed
                                      ? 'Show reviewed blocks'
                                      : 'Hide reviewed blocks'}
                                  </Button>
                                  <span className="small">
                                    Showing {visibleBlockCount} of{' '}
                                    {page.blocks.length} extracted content
                                    blocks in {visibleGroups.length} review
                                    boxes
                                  </span>
                                </div>
                              )}
                              <div className="two-cols">
                                {doc.status === 'published' ? (
                                  <p>
                                    <strong>Printed page label:</strong>{' '}
                                    {page.printedPageLabel || 'Not recorded'}
                                  </p>
                                ) : (
                                  <>
                                    <Field
                                      label="Printed page label"
                                      value={page.printedPageLabel || ''}
                                      onChange={(value) =>
                                        setExtraction({
                                          ...extraction,
                                          pages: extraction.pages.map((row) =>
                                            row.id === page.id
                                              ? {
                                                  ...row,
                                                  printedPageLabel: value,
                                                }
                                              : row,
                                          ),
                                        })
                                      }
                                    />
                                    <Button
                                      variant="outline"
                                      onClick={() =>
                                        void run(async () => {
                                          setExtraction(
                                            await updateExtractionPage(
                                              doc.id,
                                              page.id,
                                              page.printedPageLabel || '',
                                            ),
                                          );
                                        }, 'Printed page label saved.')
                                      }
                                    >
                                      Save page label
                                    </Button>
                                  </>
                                )}
                              </div>
                              <div className="extraction-review-grid">
                                <div>
                                  <strong className="small">
                                    Original page
                                  </strong>
                                  <Image
                                    src={`/api/v1/documents/${doc.id}/assets/${page.originalRenderAssetId || page.renderAssetId}/content`}
                                    alt={`Rendered source page ${page.pageNumber}`}
                                    width={Math.max(
                                      1,
                                      Math.round(page.widthPoints),
                                    )}
                                    height={Math.max(
                                      1,
                                      Math.round(page.heightPoints),
                                    )}
                                    unoptimized
                                    loading="lazy"
                                    style={{
                                      maxWidth: '100%',
                                      maxHeight: '32rem',
                                      objectFit: 'contain',
                                    }}
                                  />
                                </div>
                                <div>
                                  <strong className="small">
                                    Normalized review page
                                  </strong>
                                  <Image
                                    src={`/api/v1/documents/${doc.id}/assets/${page.renderAssetId}/content`}
                                    alt={`Normalized review page ${page.pageNumber}`}
                                    width={Math.max(
                                      1,
                                      Math.round(page.widthPoints),
                                    )}
                                    height={Math.max(
                                      1,
                                      Math.round(page.heightPoints),
                                    )}
                                    unoptimized
                                    loading="lazy"
                                    style={{
                                      maxWidth: '100%',
                                      maxHeight: '32rem',
                                      objectFit: 'contain',
                                    }}
                                  />
                                </div>
                                {!visualReferenceReview && (
                                  <div>
                                    <strong className="small">
                                      Extracted content
                                    </strong>
                                    {visibleGroups.map((group) => {
                                      const visual = group.find(isVisualBlock),
                                        caption = group.find(isFigureCaption);
                                      const reviewedCaption =
                                        visual &&
                                        typeof visual.metadata
                                          .reviewedCaption === 'string'
                                          ? visual.metadata.reviewedCaption
                                          : caption
                                            ? extractFigureCaption(caption.text)
                                            : '';
                                      const groupPending = group.some(
                                        (block) => block.needsReview,
                                      );
                                      return (
                                        <section
                                          className={`small stack extraction-block-group ${visual && caption ? 'extraction-visual-caption-group' : ''}`}
                                          key={`${page.pageNumber}-${group.map((block) => block.id).join('-')}`}
                                        >
                                          <div className="spread">
                                            <span>
                                              <strong>
                                                {visual && caption
                                                  ? 'Diagram and caption'
                                                  : group[0].kind}
                                              </strong>{' '}
                                              · {group.length} block
                                              {group.length === 1 ? '' : 's'}
                                            </span>
                                            <ReviewBadge
                                              state={
                                                groupPending
                                                  ? 'required'
                                                  : 'complete'
                                              }
                                            >
                                              {groupPending
                                                ? 'Review required'
                                                : 'Reviewed'}
                                            </ReviewBadge>
                                          </div>
                                          {visual?.sourceAssetId && (
                                            <figure className="stack">
                                              <Image
                                                src={`/api/v1/documents/${doc.id}/assets/${visual.sourceAssetId}/content`}
                                                alt={
                                                  reviewedCaption ||
                                                  `Source crop for ${visual.kind} on page ${page.pageNumber}`
                                                }
                                                width={420}
                                                height={260}
                                                unoptimized
                                                loading="lazy"
                                                style={{
                                                  maxWidth: '26rem',
                                                  height: 'auto',
                                                  objectFit: 'contain',
                                                }}
                                              />
                                              {reviewedCaption && (
                                                <figcaption>
                                                  <strong>
                                                    Caption preview:
                                                  </strong>{' '}
                                                  {reviewedCaption}
                                                </figcaption>
                                              )}
                                            </figure>
                                          )}
                                          {visual && caption && (
                                            <Field
                                              label="Reviewed figure caption"
                                              value={reviewedCaption}
                                              onChange={(value) =>
                                                setExtraction({
                                                  ...extraction,
                                                  pages: extraction.pages.map(
                                                    (row) =>
                                                      row.id === page.id
                                                        ? {
                                                            ...row,
                                                            blocks:
                                                              row.blocks.map(
                                                                (item) =>
                                                                  item.id ===
                                                                  visual.id
                                                                    ? {
                                                                        ...item,
                                                                        metadata:
                                                                          {
                                                                            ...item.metadata,
                                                                            reviewedCaption:
                                                                              value,
                                                                          },
                                                                      }
                                                                    : item,
                                                              ),
                                                          }
                                                        : row,
                                                  ),
                                                })
                                              }
                                            />
                                          )}
                                          {group.map((block) => (
                                            <div
                                              className="stack extraction-group-member"
                                              key={block.id}
                                            >
                                              <div className="spread">
                                                <span>
                                                  <strong>
                                                    {block === caption
                                                      ? 'Figure caption'
                                                      : block.kind}
                                                  </strong>{' '}
                                                  · {block.method} ·{' '}
                                                  {Math.round(
                                                    block.confidence * 100,
                                                  )}
                                                  %
                                                </span>
                                                <span>
                                                  Reading order{' '}
                                                  {block.sequenceNumber}
                                                </span>
                                              </div>
                                              <div className="two-cols">
                                                <Field
                                                  label="Block type"
                                                  value={block.kind}
                                                  onChange={(value) =>
                                                    setExtraction({
                                                      ...extraction,
                                                      pages:
                                                        extraction.pages.map(
                                                          (row) =>
                                                            row.id === page.id
                                                              ? {
                                                                  ...row,
                                                                  blocks:
                                                                    row.blocks.map(
                                                                      (item) =>
                                                                        item.id ===
                                                                        block.id
                                                                          ? {
                                                                              ...item,
                                                                              kind: value,
                                                                            }
                                                                          : item,
                                                                    ),
                                                                }
                                                              : row,
                                                        ),
                                                    })
                                                  }
                                                />
                                                <Field
                                                  label="Reading order"
                                                  type="number"
                                                  value={String(
                                                    block.sequenceNumber,
                                                  )}
                                                  onChange={(value) =>
                                                    setExtraction({
                                                      ...extraction,
                                                      pages:
                                                        extraction.pages.map(
                                                          (row) =>
                                                            row.id === page.id
                                                              ? {
                                                                  ...row,
                                                                  blocks:
                                                                    row.blocks.map(
                                                                      (item) =>
                                                                        item.id ===
                                                                        block.id
                                                                          ? {
                                                                              ...item,
                                                                              sequenceNumber:
                                                                                Number(
                                                                                  value,
                                                                                ),
                                                                            }
                                                                          : item,
                                                                    ),
                                                                }
                                                              : row,
                                                        ),
                                                    })
                                                  }
                                                />
                                              </div>
                                              <ScientificTextEditor
                                                id={`scientific-text-${block.id}`}
                                                content={
                                                  (block.metadata
                                                    .scientificContent as
                                                    | ScientificTextContent
                                                    | undefined) || {
                                                    version: 1,
                                                    text: block.text,
                                                    plainText:
                                                      scientificPlainText(
                                                        block.text,
                                                      ),
                                                    marks: [],
                                                  }
                                                }
                                                proposal={
                                                  block.metadata
                                                    .scientificProposal as
                                                    | {
                                                        marks?: Array<{
                                                          type: string;
                                                          start: number;
                                                          end: number;
                                                          confidence: number;
                                                        }>;
                                                        ambiguousTokens?: string[];
                                                      }
                                                    | undefined
                                                }
                                                onChange={(value) =>
                                                  setExtraction({
                                                    ...extraction,
                                                    pages: extraction.pages.map(
                                                      (row) =>
                                                        row.id === page.id
                                                          ? {
                                                              ...row,
                                                              blocks:
                                                                row.blocks.map(
                                                                  (item) =>
                                                                    item.id ===
                                                                    block.id
                                                                      ? {
                                                                          ...item,
                                                                          text: value.text,
                                                                          metadata:
                                                                            {
                                                                              ...item.metadata,
                                                                              scientificContent:
                                                                                value,
                                                                              searchAlias:
                                                                                value.plainText,
                                                                            },
                                                                        }
                                                                      : item,
                                                                ),
                                                            }
                                                          : row,
                                                    ),
                                                  })
                                                }
                                              />
                                              <Field
                                                label="Equation or formula (LaTeX)"
                                                multiline
                                                value={block.latex || ''}
                                                onChange={(value) =>
                                                  setExtraction({
                                                    ...extraction,
                                                    pages: extraction.pages.map(
                                                      (row) =>
                                                        row.id === page.id
                                                          ? {
                                                              ...row,
                                                              blocks:
                                                                row.blocks.map(
                                                                  (item) =>
                                                                    item.id ===
                                                                    block.id
                                                                      ? {
                                                                          ...item,
                                                                          latex:
                                                                            value,
                                                                        }
                                                                      : item,
                                                                ),
                                                            }
                                                          : row,
                                                    ),
                                                  })
                                                }
                                              />
                                              {!visual &&
                                                block.sourceAssetId && (
                                                  <Image
                                                    src={`/api/v1/documents/${doc.id}/assets/${block.sourceAssetId}/content`}
                                                    alt={`Source crop for ${block.kind} on page ${page.pageNumber}`}
                                                    width={320}
                                                    height={180}
                                                    unoptimized
                                                    loading="lazy"
                                                    style={{
                                                      maxWidth: '20rem',
                                                      height: 'auto',
                                                      objectFit: 'contain',
                                                    }}
                                                  />
                                                )}
                                            </div>
                                          ))}
                                          <Button
                                            variant="outline"
                                            onClick={() =>
                                              void run(
                                                async () => {
                                                  let next = extraction;
                                                  for (const block of group)
                                                    next =
                                                      await updateExtractionBlock(
                                                        doc.id,
                                                        block.id,
                                                        {
                                                          kind: block.kind,
                                                          text: block.text,
                                                          latex: block.latex,
                                                          caption:
                                                            block === visual
                                                              ? reviewedCaption
                                                              : undefined,
                                                          sequenceNumber:
                                                            block.sequenceNumber,
                                                          scientificContent:
                                                            block.metadata
                                                              .scientificContent as
                                                              | ScientificTextContent
                                                              | undefined,
                                                        },
                                                      );
                                                  setExtraction(next);
                                                },
                                                visual && caption
                                                  ? 'Diagram and caption reviewed and saved.'
                                                  : 'Extracted block reviewed and saved.',
                                              )
                                            }
                                          >
                                            {visual && caption
                                              ? 'Save reviewed diagram and caption'
                                              : 'Save reviewed block'}
                                          </Button>
                                        </section>
                                      );
                                    })}
                                    {!visibleGroups.length && (
                                      <p className="source-note">
                                        All extracted content blocks on this
                                        page have been reviewed.
                                      </p>
                                    )}
                                  </div>
                                )}
                              </div>
                            </div>
                          </details>
                        );
                      })}
                    <p className="small">
                      Editing extracted blocks, saving review notes, and
                      publishing documents are part of the Step 6 Admin approval
                      workflow.
                    </p>
                  </>
                )}
              </section>
            </>
          )}
        {p.view === 'units' && !textbookReviewMode && (
          <TextbookStructureAdmin
            subjects={p.data.subjects}
            students={p.data.students}
            catalogue={p.data.catalog}
            notify={p.notify}
            refreshPortal={p.refresh}
            pathname={p.pathname}
            navigate={p.navigate}
          />
        )}
        {p.view === 'coverage' && courseOnly && <CourseReadiness data={p.data} refresh={p.refresh} />}
        {p.view === 'coverage' && !courseOnly && (
          <section className="panel stack">
            {subjectPicker}
            {curriculumPlan ? (
              <>
                <div className="spread">
                  <div>
                    <h2>{curriculumPlan.textbookTitle}</h2>
                    <p>
                      Edition {curriculumPlan.textbookEdition} · Plan{' '}
                      {curriculumPlan.versionNumber || 'not saved'} ·{' '}
                      {curriculumPlan.status.replaceAll('_', ' ')}
                    </p>
                  </div>
                </div>
                <p>
                  Assign each published topic to the Grade and Term where it is
                  first taught. Grade 10 Term1 and Term2 are combined for a
                  student who has reached Term2, and coverage continues
                  accumulating through later periods.
                </p>
                {curriculumPlan.status === 'published' && (
                  <Button
                    variant="outline"
                    onClick={() =>
                      void run(
                        async () => {
                          setCurriculumPlan(
                            await createCurriculumPlanDraft(subject),
                          );
                        },
                        `Plan ${curriculumPlan.versionNumber + 1} draft created from the published plan.`,
                      )
                    }
                  >
                    Add topics covered now
                  </Button>
                )}
                <div className="toolbar">
                  <Picker
                    label="Term to review"
                    value={coverageTerm}
                    onChange={setCoverageTerm}
                    options={[
                      { value: 'all', label: 'All terms' },
                      ...[1, 2, 3].map((value) => ({
                        value: String(value),
                        label: `Term ${value}`,
                      })),
                    ]}
                  />
                  <p className="small">
                    Use this keyboard-friendly filter to focus on the term being
                    planned. A student receives cumulative coverage from earlier
                    terms.
                  </p>
                </div>
                {curriculumPlan.periods
                  .filter(
                    (period) =>
                      coverageTerm === 'all' ||
                      String(period.term) === coverageTerm,
                  )
                  .map((period) => {
                    const index = curriculumPlan.periods.findIndex(
                      (row) =>
                        row.grade === period.grade && row.term === period.term,
                    );
                    const cumulativeIds = curriculumPlan.periods
                      .filter(
                        (row) =>
                          row.grade < period.grade ||
                          (row.grade === period.grade &&
                            row.term <= period.term),
                      )
                      .flatMap((row) => row.topicRefs || []);
                    const publishedIds =
                      curriculumPlan.publishedPeriods.find(
                        (row) =>
                          row.grade === period.grade &&
                          row.term === period.term,
                      )?.topicRefs || [];
                    return (
                      <section
                        className="panel stack"
                        aria-labelledby={`coverage-${period.grade}-${period.term}`}
                        key={`${period.grade}-${period.term}`}
                      >
                        <h3 id={`coverage-${period.grade}-${period.term}`}>
                          Grade {period.grade} · Term{period.term}
                        </h3>
                        {curriculumPlan.groups.map((group) => (
                          <Checks
                            key={group.groupRef}
                            label={`${curriculumPlan.groupLabel === 'module' ? 'Module' : 'Unit'} ${group.code} · ${group.title}`}
                            items={group.topics.map((topic) => ({
                              id: topic.topicRef,
                              name: `${topic.code} · ${topic.title}${publishedIds.includes(topic.topicRef) ? ' · published' : ''}`,
                            }))}
                            selected={period.topicRefs || []}
                            change={(ids) =>
                              setCurriculumPlan({
                                ...curriculumPlan,
                                periods: curriculumPlan.periods.map((row, i) =>
                                  i === index
                                    ? {
                                        ...row,
                                        topicRefs: [
                                          ...(row.topicRefs || []).filter(
                                            (ref) =>
                                              !group.topics.some(
                                                (topic) =>
                                                  topic.topicRef === ref,
                                              ),
                                          ),
                                          ...ids,
                                        ],
                                      }
                                    : {
                                        ...row,
                                        topicRefs: (row.topicRefs || []).filter(
                                          (ref) => !ids.includes(ref),
                                        ),
                                      },
                                ),
                              })
                            }
                          />
                        ))}
                        <p className="small">
                          <strong>Cumulative coverage preview:</strong>{' '}
                          {curriculumPlan.groups
                            .flatMap((group) => group.topics)
                            .filter((topic) =>
                              cumulativeIds.includes(topic.topicRef),
                            )
                            .map((topic) => topic.code)
                            .join(', ') || 'No topics configured'}
                        </p>
                      </section>
                    );
                  })}
                {!!curriculumPlan.changes.length && (
                  <section className="callout stack">
                    <strong>
                      Changes from published plan{' '}
                      {curriculumPlan.basedOnVersion}
                    </strong>
                    {curriculumPlan.changes.map((change) => (
                      <span key={change.topicRef}>
                        {change.code} · {change.change}
                        {change.fromPeriod ? ` from ${change.fromPeriod}` : ''}
                        {change.toPeriod ? ` to ${change.toPeriod}` : ''}
                      </span>
                    ))}
                    {curriculumPlan.requiresPublishedChangeConfirmation && (
                      <p>
                        Moving or removing published coverage can change future
                        practice, mock papers and Tutor access. Existing
                        assessments retain their original snapshot.
                      </p>
                    )}
                  </section>
                )}
                <div className="workspace-sticky-actions">
                  <output>
                    {coverageDirty
                      ? 'Unsaved coverage changes'
                      : 'Coverage changes saved'}
                  </output>
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        const saved = await saveCurriculumPlan(
                          subject,
                          curriculumPlan.periods,
                        );
                        setCurriculumPlan(saved);
                        setCoverageSaved(JSON.stringify(saved.periods));
                      }, 'Curriculum plan draft saved.')
                    }
                  >
                    Save draft
                  </Button>
                  <Button
                    className="primary"
                    disabled={curriculumPlan.status !== 'draft'}
                    onClick={() => {
                      if (
                        window.confirm(
                          `Publish curriculum plan ${curriculumPlan.versionNumber} for ${curriculumPlan.textbookTitle}? Existing assessments keep their current snapshot.`,
                        )
                      )
                        void run(async () => {
                          setCurriculumPlan(
                            await publishCurriculumPlan(
                              subject,
                              curriculumPlan.requiresPublishedChangeConfirmation,
                            ),
                          );
                        }, 'Curriculum plan published.');
                    }}
                  >
                    Publish plan
                  </Button>
                </div>
              </>
            ) : (
              <p>Loading the published textbook and curriculum plan…</p>
            )}
          </section>
        )}
        {p.view === 'questions' && (
          <section className="panel stack">
            {subjectPicker}
            <Picker
              label="Published past paper"
              value={paperId}
              onChange={(value) => {
                if (
                  mappingDirty &&
                  !window.confirm('Discard unsaved mapping changes?')
                )
                  return;
                setPaperId(value);
                setPaperMappings(null);
                setMappingQuestionId('');
                setMappingDraft([]);
              }}
              options={papers.map((item) => ({
                value: item.id,
                label: item.name,
              }))}
            />
            {paperMappings && (
              <>
                <p>
                  <strong>{paperMappings.paperTitle}</strong> ·{' '}
                  {paperMappings.textbookTitle}, {paperMappings.textbookEdition}{' '}
                  · {paperMappings.confirmedQuestionCount}/
                  {paperMappings.totalQuestionCount} questions confirmed
                </p>
                <div className="button-row">
                  <FilterToolbar
                    search={queueSearch}
                    onSearch={setQueueSearch}
                    placeholder="Search questions…"
                  />
                  {paperMappings.questions
                    .filter(
                      (question) =>
                        !queueSearch ||
                        `${question.number} ${question.prompt}`
                          .toLowerCase()
                          .includes(queueSearch.toLowerCase()),
                    )
                    .map((question) => (
                      <Button
                        key={question.questionId}
                        variant={
                          mappingQuestionId === question.questionId
                            ? 'default'
                            : 'outline'
                        }
                        onClick={() => {
                          if (
                            mappingDirty &&
                            !window.confirm('Discard unsaved mapping changes?')
                          )
                            return;
                          setMappingQuestionId(question.questionId);
                          setMappingDraft(question.mappings);
                        }}
                      >
                        Q{question.number} · {question.status}
                      </Button>
                    ))}
                </div>
                {paperMappings.questions
                  .filter(
                    (question) => question.questionId === mappingQuestionId,
                  )
                  .map((question) => (
                    <article className="panel stack" key={question.questionId}>
                      <h2>
                        Question {question.number} · {question.marks} marks
                      </h2>
                      {question.sharedStem && (
                        <p>
                          <strong>Shared evidence:</strong>{' '}
                          {question.sharedStem}
                        </p>
                      )}
                      <p>{question.prompt}</p>
                      <p className="small">
                        Extracted evidence:{' '}
                        {question.sourceLocations
                          .map((source) => `page ${source.page}`)
                          .join(', ') || 'source page retained'}
                      </p>
                      <p>
                        Choose every related topic, assign weights totaling
                        exactly 100%, and mark the topics that every student
                        must have covered.
                      </p>
                      {paperMappings.groups.map((group) => (
                        <fieldset className="panel stack" key={group.groupRef}>
                          <legend>
                            {paperMappings.groupLabel === 'module'
                              ? 'Module'
                              : 'Unit'}{' '}
                            {group.code} · {group.title}
                          </legend>
                          {group.topics.map((topic) => {
                            const mapped = mappingDraft.find(
                              (row) => row.topicRef === topic.topicRef,
                            );
                            return (
                              <div className="spread" key={topic.topicRef}>
                                <div className="check-label">
                                  <Checkbox
                                    aria-label={`Map ${topic.code}`}
                                    disabled={question.status === 'confirmed'}
                                    checked={Boolean(mapped)}
                                    onCheckedChange={(yes) =>
                                      setMappingDraft(
                                        yes
                                          ? [
                                              ...mappingDraft,
                                              {
                                                topicRef: topic.topicRef,
                                                weight: 0,
                                                required: true,
                                                rationale: '',
                                                method: 'admin',
                                              },
                                            ]
                                          : mappingDraft.filter(
                                              (row) =>
                                                row.topicRef !== topic.topicRef,
                                            ),
                                      )
                                    }
                                  />
                                  <span>
                                    {topic.code} · {topic.title}
                                  </span>
                                </div>
                                {mapped && (
                                  <div className="button-row">
                                    <label
                                      className="check-label"
                                      htmlFor={`required-${question.questionId}-${topic.topicRef}`}
                                    >
                                      <Checkbox
                                        id={`required-${question.questionId}-${topic.topicRef}`}
                                        disabled={
                                          question.status === 'confirmed'
                                        }
                                        checked={mapped.required}
                                        onCheckedChange={(value) =>
                                          setMappingDraft(
                                            mappingDraft.map((row) =>
                                              row.topicRef === topic.topicRef
                                                ? {
                                                    ...row,
                                                    required: Boolean(value),
                                                  }
                                                : row,
                                            ),
                                          )
                                        }
                                      />
                                      Required
                                    </label>
                                    <Input
                                      aria-label={`${topic.code} weight percentage`}
                                      disabled={question.status === 'confirmed'}
                                      type="number"
                                      min="1"
                                      max="100"
                                      value={mapped.weight}
                                      onChange={(event) =>
                                        setMappingDraft(
                                          mappingDraft.map((row) =>
                                            row.topicRef === topic.topicRef
                                              ? {
                                                  ...row,
                                                  weight: Number(
                                                    event.target.value,
                                                  ),
                                                }
                                              : row,
                                          ),
                                        )
                                      }
                                      style={{ maxWidth: '7rem' }}
                                    />
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </fieldset>
                      ))}
                      {!!Object.keys(question.groupWeights).length && (
                        <p className="small">
                          <strong>Group summary:</strong>{' '}
                          {Object.entries(question.groupWeights)
                            .map(([code, weight]) => `${code} ${weight}%`)
                            .join(' · ')}
                        </p>
                      )}
                      <p
                        className={
                          mappingDraft.reduce(
                            (sum, row) => sum + row.weight,
                            0,
                          ) === 100
                            ? 'small'
                            : 'error'
                        }
                      >
                        Total weight:{' '}
                        {mappingDraft.reduce((sum, row) => sum + row.weight, 0)}
                        %
                      </p>
                      <div className="button-row">
                        <Button
                          variant="outline"
                          disabled={question.status === 'confirmed'}
                          onClick={() =>
                            void run(async () => {
                              const response = await suggestQuestionMappings(
                                question.questionId,
                              );
                              setMappingDraft(response.suggestions);
                            }, 'Mapping suggestions prepared for Admin review.')
                          }
                        >
                          Suggest mappings
                        </Button>
                        <Button
                          variant="outline"
                          disabled={
                            question.status === 'confirmed' ||
                            mappingDraft.reduce(
                              (sum, row) => sum + row.weight,
                              0,
                            ) !== 100
                          }
                          onClick={() =>
                            void run(async () => {
                              const response = await saveQuestionMappings(
                                question.questionId,
                                mappingDraft,
                              );
                              setPaperMappings({
                                ...paperMappings,
                                questions: paperMappings.questions.map((row) =>
                                  row.questionId === response.questionId
                                    ? response
                                    : row,
                                ),
                              });
                            }, 'Mapping draft saved.')
                          }
                        >
                          Save mapping
                        </Button>
                        <Button
                          className="primary"
                          disabled={question.status !== 'draft'}
                          onClick={() => {
                            if (
                              window.confirm(
                                `Confirm the topic mapping for question ${question.number}? It becomes immutable.`,
                              )
                            )
                              void run(async () => {
                                const response = await publishQuestionMappings(
                                  question.questionId,
                                );
                                setPaperMappings({
                                  ...paperMappings,
                                  questions: paperMappings.questions.map(
                                    (row) =>
                                      row.questionId === response.questionId
                                        ? response
                                        : row,
                                  ),
                                });
                                setMappingDraft(response.mappings);
                              }, 'Question mapping confirmed.');
                          }}
                        >
                          Confirm mapping
                        </Button>
                      </div>
                    </article>
                  ))}
              </>
            )}
          </section>
        )}
      </fieldset>
    </>
  );
}

function AssessmentAuditPanel({
  notify,
}: {
  notify: (message: string) => void;
}) {
  const [filters, setFilters] = useWorkspaceSearch({
    q: '',
    subject: 'all',
    record: '',
  });
  const [results, setResults] = useState<AssessmentAudit[]>([]);
  const [loading, setLoading] = useState(true);
  const [requestKeys] = useState(() => new Map<string, string>());
  const [selectedResult, setChosen] = useState<AssessmentAudit | null>(null);
  const chosen = filters.record
    ? results.find((item) => item.resultId === filters.record) || selectedResult
    : selectedResult;
  const [reviewDirty, setReviewDirty] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function load() {
    setError('');
    setLoading(true);
    try {
      setResults((await getAssessmentAudit()).results);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    void getAssessmentAudit()
      .then((data) => {
        if (active) setResults(data.results);
      })
      .catch((cause) => {
        if (active) setError(errorMessage(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  async function reassess(row: AssessmentAudit) {
    setBusy(true);
    setError('');
    try {
      await reassessAssessment(
        row.assessmentId,
        requestKeys.get(row.resultId) ||
          (() => {
            const key = crypto.randomUUID();
            requestKeys.set(row.resultId, key);
            return key;
          })(),
      );
      await load();
      setChosen(null);
      notify('AKURU created a new, fully versioned assessment result.');
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {error && (
        <div className="error" role="alert">
          {error}{' '}
          <Button variant="outline" onClick={() => void load()}>
            Retry
          </Button>
        </div>
      )}
      <section className="panel stack">
        <div className="spread">
          <div>
            <h2>AI-derived assessment results</h2>
            <p>
              Inspect evidence, versions and confidence before asking AKURU to
              reassess.
            </p>
          </div>
          <Button variant="outline" onClick={() => void load()}>
            Refresh
          </Button>
        </div>
        <FilterToolbar
          search={filters.q}
          onSearch={(q) => setFilters({ q })}
          placeholder="Find learner, assessment or result…"
          onClear={() => setFilters({ q: '', subject: 'all' })}
        >
          <Picker
            label="Subject"
            value={filters.subject}
            onChange={(subject) => setFilters({ subject })}
            options={[
              { value: 'all', label: 'All subjects' },
              ...Array.from(new Set(results.map((item) => item.subjectId))).map(
                (value) => ({ value, label: value }),
              ),
            ]}
          />
        </FilterToolbar>
        {results
          .filter(
            (row) =>
              (filters.subject === 'all' ||
                row.subjectId === filters.subject) &&
              (!filters.q ||
                `${row.studentName} ${row.assessmentTitle} ${row.version}`
                  .toLowerCase()
                  .includes(filters.q.toLowerCase())),
          )
          .map((row) => (
            <button
              className="attempt-row"
              key={row.resultId}
              onClick={() => {
                setChosen(row);
                setFilters({ record: row.resultId });
              }}
            >
              <div>
                <h3>
                  {row.studentName} · {row.assessmentTitle} · Q
                  {row.questionNumber}
                </h3>
                <p>
                  {row.subjectId} · result v{row.version} · {row.provider}/
                  {row.model}
                </p>
              </div>
              <span>{row.provider === 'deterministic' ? 'Deterministic rule execution' : `${Math.round(row.confidence * 100)}% confidence`}</span>
              <strong>
                {row.status === 'published' ? `${row.awardedMarks}/${row.maxMarks}` : 'Awaiting review'}
              </strong>
            </button>
          ))}
        {loading && <output>Loading assessment audit…</output>}
        {!loading && !results.length && !error && (
          <Empty title="No assessment results yet">
            Submitted, evaluated answers will appear here with their full audit
            trail.
          </Empty>
        )}
      </section>
      <Dialog
        open={!!chosen}
        onOpenChange={(open) => {
          if (
            !open &&
            (!reviewDirty || window.confirm('Discard unsaved review changes?'))
          ) {
            setChosen(null);
            setFilters({ record: '' });
            setReviewDirty(false);
          }
        }}
      >
        <DialogContent className="wide-dialog">
          <DialogHeader>
            <DialogTitle>
              {chosen?.studentName} · Question {chosen?.questionNumber}
            </DialogTitle>
            <DialogDescription>Result audit and provenance</DialogDescription>
          </DialogHeader>
          {chosen && (
            <div className="stack">
              {error && (
                <div className="error" role="alert">
                  {error} Retry the action below.
                </div>
              )}
              <p>{chosen.questionPrompt}</p>
              <h3>Submitted answer</h3>
              <p className="preserve">{chosen.answer || 'No typed answer.'}</p>
              {Object.entries(chosen.drawingUrls || {}).map(([part, url]) => (
                <p key={part}>
                  <a href={url} target="_blank" rel="noreferrer">
                    Inspect original drawing for ({part})
                  </a>
                </p>
              ))}
              {chosen.workingUrl && (
                <a href={chosen.workingUrl} target="_blank" rel="noreferrer">
                  Open original submitted working
                </a>
              )}
              <div className="source-note">
                <strong>
                  {chosen.status === 'published' ? `${chosen.awardedMarks}/${chosen.maxMarks}` : 'Awaiting review'}
                </strong>{' '}
                · {chosen.provider === 'deterministic' ? 'Deterministic rule execution' : `${Math.round(chosen.confidence * 100)}% confidence`} ·{' '}
                {chosen.status.replaceAll('_', ' ')} · version {chosen.version}
              </div>
              {!!chosen.reviewReasons.length && (
                <div className="error">
                  <strong>Review required</strong>
                  <ul>
                    {chosen.reviewReasons.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </div>
              )}
              <h3>Marking decisions and student evidence</h3>
              {chosen.markingDecisions.map((point) => (
                <article className="source-note" key={point.pointId}>
                  <div className="spread">
                    <strong>
                      {point.pointId} · {point.criterion}
                    </strong>
                    <strong>
                      {point.creditState === 'matched_capped'
                        ? 'Correct · mark limit reached'
                        : point.creditState === 'not_required'
                          ? 'Optional · not required'
                          : `${point.marksAwarded}/${point.maxMarks}`}
                    </strong>
                  </div>
                  <p>Evidence: {point.studentEvidence}</p>
                  <p>
                    {point.rationale}{chosen.provider !== 'deterministic' && ` · ${Math.round(point.confidence * 100)}%`}
                    confidence
                  </p>
                </article>
              ))}
              <h3>Versions and checks</h3>
              <p className="small">
                Prompt {chosen.promptName} v{chosen.promptVersion} · engine{' '}
                {chosen.subjectEngine} v{chosen.subjectEngineVersion} ·{' '}
                {chosen.provider}/{chosen.model}
              </p>
              <pre className="source-note">
                {JSON.stringify(chosen.deterministicChecks, null, 2)}
              </pre>
              <h3>Source manifest</h3>
              {chosen.sourceManifest.map((source, index) => (
                <pre className="source-note" key={index}>
                  {JSON.stringify(source, null, 2)}
                </pre>
              ))}
              <ResultReview
                onDirtyChange={setReviewDirty}
                key={chosen.resultId}
                resultId={chosen.resultId}
                decisions={chosen.markingDecisions}
                feedback={chosen.teachingExplanation}
                improvedAnswer={chosen.improvedAnswer}
                strengths={chosen.strengths}
                smallMistakes={chosen.smallMistakes}
                conceptualMistakes={chosen.conceptualMistakes}
                saved={async () => {
                  await load();
                  setChosen(null);
                  setFilters({ record: '' });
                  setReviewDirty(false);
                  notify('Reviewed result published.');
                }}
              />
              <p className="small">
                Reassessment evaluates every question in this assessment using
                OpenAI.
              </p>
              <Button
                className="primary"
                disabled={busy}
                onClick={() => void reassess(chosen)}
              >
                {busy ? 'Reassessing…' : 'Reassess and create new version'}
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

function AIAccountsPanel({ notify }: { notify: (message: string) => void }) {
  const [editorOpen, setEditorOpen] = useState(false);
  const [filters, setFilters] = useWorkspaceSearch({ q: '' });
  const [accounts, setAccounts] = useState<AIAccount[]>([]);
  const [name, setName] = useState('');
  const [credentialAlias, setCredentialAlias] = useState('');
  const [priority, setPriority] = useState('0');
  const [model, setModel] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [editingAlias, setEditingAlias] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    const result = (await api('admin/ai-accounts')) as AIAccount[];
    setAccounts(result);
  }
  useEffect(() => {
    let active = true;
    void api('admin/ai-accounts')
      .then((result) => {
        if (active) setAccounts(result as AIAccount[]);
      })
      .catch((cause) => {
        if (active) setError(errorMessage(cause));
      });
    return () => {
      active = false;
    };
  }, []);
  function edit(account: AIAccount) {
    setEditorOpen(true);
    setEditingAlias(account.credentialAlias);
    setName(account.name);
    setCredentialAlias(account.credentialAlias);
    setPriority(String(account.priority));
    setModel(account.model);
    setEnabled(account.enabled);
    setError('');
  }
  function clear() {
    setEditingAlias('');
    setName('');
    setCredentialAlias('');
    setPriority('0');
    setModel('');
    setEnabled(true);
  }
  return (
    <>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      <FilterToolbar
        search={filters.q}
        onSearch={(q) => setFilters({ q })}
        placeholder="Find a routing account…"
      >
        <Button
          onClick={() => {
            clear();
            setEditorOpen(true);
          }}
        >
          Add account
        </Button>
      </FilterToolbar>
      <EditorDrawer
        busy={busy}
        open={editorOpen}
        onOpenChange={setEditorOpen}
        title={editingAlias ? 'Edit routing account' : 'Add routing account'}
        description="Credentials stay in the existing protected backend configuration."
      >
        {' '}
        <section className="panel stack">
          <h2>{editingAlias ? `Edit ${name}` : 'Add an OpenAI account'}</h2>
          <p>
            Add the key to the backend dotenv JSON map first. AKURU stores only
            its alias. Priorities must be unique; the lowest number is selected
            first.
          </p>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              setBusy(true);
              setError('');
              void api(
                editingAlias
                  ? `admin/ai-accounts/${editingAlias}`
                  : 'admin/ai-accounts',
                {
                  name,
                  credentialAlias,
                  priority: Number(priority),
                  model,
                  enabled,
                },
              )
                .then(load)
                .then(() => {
                  notify(
                    editingAlias
                      ? 'OpenAI account updated.'
                      : 'OpenAI account added.',
                  );
                  clear();
                  setEditorOpen(false);
                })
                .catch((cause) => setError(errorMessage(cause)))
                .finally(() => setBusy(false));
            }}
          >
            <Field label="Account name" value={name} onChange={setName} />
            <Field
              label="Credential alias"
              value={credentialAlias}
              onChange={setCredentialAlias}
            />
            <Field
              label="Priority (0–100)"
              value={priority}
              onChange={setPriority}
              type="number"
            />
            <Field label="OpenAI model" value={model} onChange={setModel} />
            <label className="check-label" htmlFor="ai-account-enabled">
              <Checkbox
                id="ai-account-enabled"
                checked={enabled}
                onCheckedChange={(value) => setEnabled(Boolean(value))}
              />
              Enabled for new AI operations
            </label>
            <div className="button-row">
              <Button className="primary" type="submit" disabled={busy}>
                {editingAlias ? 'Save account' : 'Add account'}
              </Button>
              {editingAlias && (
                <Button type="button" variant="outline" onClick={clear}>
                  Cancel edit
                </Button>
              )}
            </div>
          </form>
        </section>
      </EditorDrawer>
      <div className="learner-grid spaced">
        {[...accounts]
          .filter(
            (account) =>
              !filters.q ||
              `${account.name} ${account.model}`
                .toLowerCase()
                .includes(filters.q.toLowerCase()),
          )
          .sort((a, b) => a.priority - b.priority)
          .map((account) => (
            <section className="panel stack" key={account.credentialAlias}>
              <div className="spread">
                <h3>{account.name}</h3>
                <strong>Priority {account.priority}</strong>
              </div>
              <p>
                {account.credentialAlias} · {account.model}
              </p>
              <p>
                {account.enabled ? 'Enabled' : 'Disabled'} ·{' '}
                {account.healthStatus.replaceAll('_', ' ')} ·{' '}
                {account.credentialConfigured
                  ? 'Credential configured'
                  : 'Credential missing'}
              </p>
              {account.lastErrorCode && (
                <p>Last error: {account.lastErrorCode.replaceAll('_', ' ')}</p>
              )}
              <Button variant="outline" onClick={() => edit(account)}>
                Edit configuration
              </Button>
            </section>
          ))}
      </div>
      {!accounts.length && (
        <Empty title="No OpenAI accounts configured">
          Add credential aliases to the backend dotenv, then create the first
          account here.
        </Empty>
      )}
    </>
  );
}

export function FamilyCourses({ data }: { data: State }) {
  const [filters, setFilters] = useWorkspaceSearch({ q: '' });
  const learners = data.students.filter((item) =>
    `${item.name} ${item.grade} ${item.subjects.map((id) => data.subjects.find((subject) => subject.id === id)?.name).join(' ')}`
      .toLowerCase()
      .includes(filters.q.toLowerCase()),
  );
  return (
    <>
      <Heading title="Your children's courses">
        An Admin manages accounts, grades, terms and subject enrolments. Contact
        your Admin to request a change.
      </Heading>
      <FilterToolbar
        search={filters.q}
        onSearch={(q) => setFilters({ q })}
        count={learners.length}
        placeholder="Find a child or course…"
      />
      <div className="learner-grid">
        {learners.map((s) => (
          <section className="panel" key={s.id}>
            <h2 className="ak-learner-heading">
              <StudentAvatar
                avatar={s.avatar}
                fallback={s.name
                  .split(' ')
                  .map((part) => part[0])
                  .slice(0, 2)
                  .join('')}
              />
              {s.name}
            </h2>
            <p>
              {data.catalog.courseOnlyEnrolment ? learnerLevel(s, true) : `${s.level} · ${learnerLevel(s)}`}
            </p>
            <p>
              <strong>Last login:</strong>{' '}
              {s.lastLoginAt
                ? new Date(s.lastLoginAt).toLocaleString()
                : 'Never signed in'}
            </p>
            {s.needsConfiguration && (
              <p>Admin confirmation required before practice.</p>
            )}
            <ul>
              {s.subjects.map((id) => (
                <li
                  className="resource-row ak-subject-resource"
                  data-accent={subjectAccent(id)}
                  key={id}
                >
                  <strong>
                    {data.subjects.find((x) => x.id === id)?.name}
                  </strong>
                  <span>{s.courses[id]?.level || s.level} · Enrolled</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
export function FamilyLibrary({ data }: { data: State }) {
  const [filters, setFilters] = useWorkspaceSearch({
    q: '',
    subject: 'all',
    kind: 'all',
  });
  const items = data.documents.filter(
    (item) =>
      (filters.subject === 'all' || item.subject === filters.subject) &&
      (filters.kind === 'all' || item.kind === filters.kind) &&
      (!filters.q ||
        `${item.name} ${item.subject} ${item.kind}`
          .toLowerCase()
          .includes(filters.q.toLowerCase())),
  );
  return (
    <>
      <Heading title="Approved learning resources">
        Your Admin uploads and reviews textbooks and reference material. Full
        past papers remain in the Admin library and practice uses only
        eligible mapped questions.
      </Heading>
      <FilterToolbar
        search={filters.q}
        onSearch={(q) => setFilters({ q })}
        count={items.length}
        placeholder="Find a learning resource…"
        onClear={() => setFilters({ q: '', subject: 'all', kind: 'all' })}
      >
        <Picker
          label="Subject"
          value={filters.subject}
          onChange={(subject) => setFilters({ subject })}
          options={[
            { value: 'all', label: 'All subjects' },
            ...data.subjects.map((item) => ({
              value: item.id,
              label: item.name,
            })),
          ]}
        />
        <Picker
          label="Kind"
          value={filters.kind}
          onChange={(kind) => setFilters({ kind })}
          options={[
            { value: 'all', label: 'All kinds' },
            ...Array.from(new Set(data.documents.map((item) => item.kind))).map(
              (value) => ({ value, label: value }),
            ),
          ]}
        />
      </FilterToolbar>
      <section className="panel">
        {items.length ? (
          items.map((d) => (
            <a
              className="resource-row"
              key={d.id}
              href={`/api/files/${d.id}`}
              target="_blank"
              rel="noreferrer"
            >
              <span>
                <strong>{d.name}</strong>
                <small>
                  {data.subjects.find((item) => item.id === d.subject)?.name ||
                    d.subject}{' '}
                  · {d.kind}
                </small>
              </span>
              <span>Open PDF ↗</span>
            </a>
          ))
        ) : (
          <Empty title="No approved resources yet">
            Ask your Admin to prepare your subjects.
          </Empty>
        )}
      </section>
    </>
  );
}
