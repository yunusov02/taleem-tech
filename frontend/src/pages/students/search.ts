import { keepPreviousData } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { $api } from '@/api/client';
import { formatMoney, formatPhone } from '@/i18n/format';

function useSettled(text: string, delay = 250): string {
  const [settled, setSettled] = useState(text);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text), delay);
    return () => clearTimeout(timer);
  }, [text, delay]);
  return settled;
}

/** For `Picker`. */
export function useStudentSearch(text: string) {
  const q = useSettled(text);
  const query = $api.useQuery(
    'get',
    '/students',
    { params: { query: { q, limit: 8 } } },
    { enabled: q !== '', placeholderData: keepPreviousData },
  );
  const found = (query.data?.items ?? []).map((student) => ({
    id: student.id,
    name: `${student.first_name} ${student.last_name}`,
    note: [
      student.phone_number && formatPhone(student.phone_number),
      student.branch.name,
      student.balance && Number(student.balance) < 0 && formatMoney(student.balance),
    ]
      .filter(Boolean)
      .join(', '),
  }));
  return { found, isLoading: query.isFetching || q !== text };
}
