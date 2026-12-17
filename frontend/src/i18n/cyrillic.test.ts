import { describe, expect, it } from 'vitest';
import { toCyrillic } from './cyrillic';

describe('toCyrillic', () => {
  it.each([
    ["O'quvchilar", 'Ўқувчилар'],
    ["To'lov qabul qilindi", 'Тўлов қабул қилинди'],
    ["Yo'qlama", 'Йўқлама'],
    ['Yangi guruh', 'Янги гуруҳ'],
    ['Sinov darsi, ertaga', 'Синов дарси, эртага'],
    ["Ma'lumot", 'Маълумот'],
    ['Elektr energiyasi', 'Электр энергияси'],
    ['Chegirma', 'Чегирма'],
    ['16-dekabr', '16-декабрь'],
    ['Sentabr', 'Сентябрь'],
    ['Amortizatsiya', 'Амортизация'],
    ["Familiya va sug'urta", 'Фамилия ва суғурта'],
    ['Tizm — {name} uchun', 'Tizm — {name} учун'],
    ['Telegram yoki Instagram', 'Telegram ёки Instagram'],
  ])('%s', (latin, cyrillic) => {
    expect(toCyrillic(latin)).toBe(cyrillic);
  });
});
