/**
 * Inside the website of Telegram a browser may forbid storage. Then nothing is
 * remembered, but everything works.
 */
function safely(find: () => Storage) {
  return {
    get(name: string): string | null {
      try {
        return find().getItem(name);
      } catch {
        return null;
      }
    },
    names(): string[] {
      try {
        return Object.keys(find());
      } catch {
        return [];
      }
    },
    /** `null` forgets it. */
    set(name: string, value: string | null): void {
      try {
        if (value === null) find().removeItem(name);
        else find().setItem(name, value);
      } catch {
        // There is nothing to do about it.
      }
    },
  };
}

export const stored = safely(() => localStorage);
export const storedInTab = safely(() => sessionStorage);
