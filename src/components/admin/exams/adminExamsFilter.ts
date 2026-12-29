import { AdminExamItem } from '../adminTypes';

export function extractExamCourses(exams: AdminExamItem[]): string[] {
  const unique = new Set<string>();
  for (const exam of exams) {
    const course = String(exam.courseName || '').trim();
    if (course) unique.add(course);
  }
  return Array.from(unique).sort((a, b) => a.localeCompare(b, 'vi'));
}

export function filterAdminExams(
  exams: AdminExamItem[],
  searchTerm: string,
  courseFilter: string
): AdminExamItem[] {
  const normalizedCourse = String(courseFilter || 'all').trim();
  const term = searchTerm.trim().toLowerCase();

  return exams.filter((e) => {
    if (normalizedCourse && normalizedCourse !== 'all') {
      if (String(e.courseName || '').trim() !== normalizedCourse) {
        return false;
      }
    }
    if (!term) return true;
    return (
      e.examId.toLowerCase().includes(term) ||
      e.courseName.toLowerCase().includes(term) ||
      (e.title && e.title.toLowerCase().includes(term)) ||
      (e.lecturer && e.lecturer.toLowerCase().includes(term)) ||
      (e.faculty && e.faculty.toLowerCase().includes(term))
    );
  });
}
