const subjectLimits: Readonly<Record<string, number>> = {
  biology: 120,
  chemistry: 120,
};
const defaultLimit = 60;
export const practiceDurationThreshold = 20;

export function practiceDurationBands(subjectId: string, availableMarks: number) {
  const limit = subjectLimits[subjectId] ?? defaultLimit;
  if (availableMarks <= practiceDurationThreshold) return [];
  const bands: { minimum: number; maximum: number }[] = [];
  for (let minimum = practiceDurationThreshold; minimum < Math.min(availableMarks, limit); minimum += 10) {
    bands.push({ minimum, maximum: Math.min(minimum + 10, limit) });
  }
  return bands;
}

/** Keep the original order while including only whole questions within the estimate. */
export function fitPracticeDuration<T extends { marks: number }>(ordered: readonly T[], maxMinutes: number): T[] {
  let remaining = maxMinutes;
  return ordered.filter(question => {
    if (question.marks > remaining) return false;
    remaining -= question.marks;
    return true;
  });
}
