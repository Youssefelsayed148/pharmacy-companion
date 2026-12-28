import type { Strings } from "../en";
import { days, units } from "./plural";

export const expiry: Strings["expiry"] = {
  title: "مركز الصلاحية",
  subtitle: "تشغيلات قريبة من تاريخ انتهائها، مرتبة حسب المبلغ المعرّض للخطر. أنت من يقرر ما يُفعل بكل واحدة.",
  tabsLabel: "مدة الصلاحية",
  tabs: { "0": "منتهية", "30": "30 يومًا", "60": "60 يومًا", "90": "90 يومًا" },
  listLabel: (tab: string) => `التشغيلات: ${tab}`,
  suggested: "أرجعها للمورد أو خفّض سعرها أو قدّم بيعها: القرار لك.",
  suggestedExpired: "لا يجوز بيع المخزون المنتهي. أزله من الرف ثم أرجعه للمورد أو أعدمه.",
  itemFallback: (id: string) => `صنف رقم ${id}`,
  batch: (no: string | null) => (no ? `تشغيلة ${no}` : "تشغيلة (بدون رقم)"),
  expires: (iso: string) => `تنتهي ${iso}`,
  quantity: "في المخزون",
  valueAtRisk: "المبلغ المعرّض للخطر",
  likelyUnsold: "المتوقع ألا يُباع",
  atCost: "بسعر التكلفة",
  daysLeft: (n: number) => (n < 0 ? `انتهت منذ ${days(-n)}` : n === 0 ? "تنتهي اليوم" : `متبقٍّ ${days(n)}`),
  verdictSells: "تُباع في الوقت المناسب",
  verdictUnsold: (n: number) => `المتوقع ألا يُباع ${units(n)}`,
  explainLabel: "لماذا",
  explain: (v) =>
    `بيع ${units(v.units)} في آخر ${days(v.windowDays)} (${v.rate} في اليوم)؛ المتبقي ${days(v.daysLeft)} × المعدل = حوالي ${units(v.soldBefore)} تُباع قبل الانتهاء؛ والمخزون ${v.quantity}.`,
  explainExpired: (v) =>
    `انتهت منذ ${days(v.daysAgo)}، فلا يمكن بيع أي منها. ما زالت ${units(v.quantity)} محسوبة في المخزون.`,
  openItem: "افتح الصنف",
  openItemLabel: (name: string) => `افتح الصنف: ${name}`,
  snooze: "تأجيل",
  snoozeLabel: (name: string) => `أجّل حتى الغد: ${name}`,
  done: "تم",
  doneLabel: (name: string) => `علّم كمنجز: ${name}`,
  snoozedToast: "تم التأجيل حتى الغد.",
  doneToast: "تم التعليم كمنجز.",
  empty: {
    "0": "لا يوجد مخزون منتهي الصلاحية على الرف. لا شيء لإزالته.",
    "30": "لا شيء ينتهي خلال 30 يومًا. لا شيء لفعله هنا.",
    "60": "لا شيء ينتهي بين 31 و60 يومًا من الآن.",
    "90": "لا شيء ينتهي بين 61 و90 يومًا من الآن.",
  },
};
