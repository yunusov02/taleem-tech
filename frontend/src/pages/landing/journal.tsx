import { useState, type CSSProperties } from 'react';
import { t } from '@/i18n';

const SIGN = { present: '+', late: '±', absent: '−' } as const;
type Mark = keyof typeof SIGN;
const MARKS = Object.keys(SIGN) as Mark[];

const DAYS = [2, 4, 7, 9, 11];
const TODAY = 14;
const PUPILS: [string, string][] = [
  ['Malika', '+++++'],
  ['Jasur', '+±+++'],
  ['Dilnoza', '+++−+'],
  ['Sardor', '−++++'],
  ['Madina', '++++±'],
];

function markOf(sign: string): Mark {
  return MARKS.find((mark) => SIGN[mark] === sign) ?? 'present';
}

/** The paper journal that every centre has, and what Tizm makes of it. */
export function Journal() {
  const [marks, setMarks] = useState<Partial<Record<string, Mark>>>({});
  const isDone = PUPILS.every(([name]) => marks[name]);

  function next(name: string) {
    const index = marks[name] ? MARKS.indexOf(marks[name]) + 1 : 0;
    setMarks({ ...marks, [name]: MARKS[index % MARKS.length] });
  }

  return (
    <div className="landing-journal">
      <h2>{t('landing.course')}</h2>
      <table>
        <thead>
          <tr>
            <td />
            {DAYS.map((day) => (
              <th key={day} scope="col">
                {day}
              </th>
            ))}
            <th scope="col" data-today>
              {TODAY}
            </th>
          </tr>
        </thead>
        <tbody>
          {PUPILS.map(([name, signs]) => {
            const mark = marks[name];
            return (
              <tr key={name}>
                <th scope="row">{name}</th>
                {[...signs].map((sign, index) => (
                  <td
                    key={DAYS[index]}
                    data-mark={markOf(sign)}
                    style={{ '--column': index } as CSSProperties}
                  >
                    <span>{sign}</span>
                  </td>
                ))}
                <td data-today>
                  <button
                    type="button"
                    data-mark={mark}
                    aria-label={`${name}: ${mark ? t(`attendance.${mark}`) : t('landing.unmarked')}`}
                    onClick={() => next(name)}
                  >
                    {mark && SIGN[mark]}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p aria-live="polite" data-done={isDone || undefined}>
        {isDone ? t('landing.tried') : t('landing.try')}
      </p>
    </div>
  );
}
