export const courseOptions = [
  { value: 'igcse', label: 'iGCSE' },
  { value: 'ilower-secondary', label: 'iLower Secondary' },
  { value: 'iprimary', label: 'iPrimary' },
];

export function learnerLevel(learner: { courseId?: string | null; level: string; grade: string; term: string }, courseOnly?: boolean) {
  return (courseOnly ? learner.level : [learner.grade, learner.term].filter(Boolean).join(' · ')) || 'Course not assigned';
}
