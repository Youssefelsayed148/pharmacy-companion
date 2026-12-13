import type { Strings } from "../en";

export const palette: Strings["palette"] = {
  title: "بحث",
  placeholder: "اكتب للبحث عن الأصناف والتشغيلات والموردين",
  empty: "لا توجد نتائج.",
  hintMin: "اكتب حرفين على الأقل للبحث.",
  groupGo: "انتقل إلى",
  groupItems: "الأصناف",
  groupBatches: "التشغيلات",
  groupSuppliers: "الموردون",
  batch: (no: string | null) => (no ? `تشغيلة ${no}` : "تشغيلة"),
};
