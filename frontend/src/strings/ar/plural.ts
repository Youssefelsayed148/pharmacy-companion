/** Arabic plural forms: 1 singular, 2 dual, 3-10 plural, 11+ singular again. Numbers stay Western digits. */
export function plural(n: number, one: string, two: string, few: string, many: string): string {
  const a = Math.abs(n);
  if (a === 1) return `${n} ${one}`;
  if (a === 2) return `${n} ${two}`;
  if (a >= 3 && a <= 10) return `${n} ${few}`;
  return `${n} ${many}`;
}
export const units = (n: number) => plural(n, "وحدة", "وحدتان", "وحدات", "وحدة");
export const days = (n: number) => plural(n, "يوم", "يومان", "أيام", "يومًا");
export const batches = (n: number) => plural(n, "تشغيلة", "تشغيلتان", "تشغيلات", "تشغيلة");
export const items = (n: number) => plural(n, "صنف", "صنفان", "أصناف", "صنفًا");
export const suppliers = (n: number) => plural(n, "مورّد", "موردان", "موردين", "مورّدًا");
export const shifts = (n: number) => plural(n, "وردية", "ورديتان", "ورديات", "وردية");
export const customers = (n: number) => plural(n, "عميل", "عميلان", "عملاء", "عميلًا");
