export type Call = (method: string, path: string, data?: object) => Promise<any>;

/**
 * Rows of its own for a test: a group of one student, with a lesson this night. The tests
 * run side by side, so none of them may count on the same student as another.
 */
export async function lessonToday(call: Call, parentPhone?: string) {
  const [course] = (await call('GET', '/courses?limit=1')).items;
  const [branch] = (await call('GET', '/branches?limit=1')).items;
  const digits = String(Math.floor(Math.random() * 1e7)).padStart(7, '0');
  const day = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Tashkent' });
  const group = await call('POST', '/groups', {
    name: `Sinov guruhi ${digits}`,
    course_id: course.id,
    branch_id: branch.id,
    started_on: day,
  });
  const student = await call('POST', '/students', {
    first_name: 'Sinov',
    last_name: `Sinovov${digits}`,
    branch_id: branch.id,
    guardians: parentPhone ? [{ full_name: 'Ona Sinovova', phone_number: parentPhone }] : [],
  });
  await call('POST', '/enrollments', {
    group_id: group.id,
    student_id: student.id,
    joined_on: day,
  });
  const lesson = await call('POST', '/lessons', {
    group_id: group.id,
    starts_at: `${day}T00:05:00+05:00`,
    ends_at: `${day}T00:35:00+05:00`,
  });
  return { group: group.name as string, lesson: lesson.id as string, student };
}
