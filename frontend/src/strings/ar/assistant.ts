import { money, pct } from "../../lib/format";
import type { Strings } from "../en";
import { batches, items } from "./plural";

export const assistant: Strings["assistant"] = {
  title: "المساعد",
  subtitle: "إجابات من بيانات صيدليتك",
  welcomeChat: "أهلًا. اسألني عن المخزون أو الصلاحية أو الطلبيات أو المبيعات أو الآجل أو مستحقات الموردين، أو اضغط على أحد الأزرار بالأسفل.",
  inputLabel: "اسأل المساعد",
  inputPlaceholder: "اسأل عن المخزون أو الصلاحية أو المبيعات",
  send: "إرسال",
  you: "أنت",
  welcome: "أهلًا. أستطيع الإجابة عن أربعة أسئلة من بيانات صيدليتك. اختر واحدًا بالأسفل.",
  prompts: {
    expiring: "ما الذي ينتهي قريبًا؟",
    order: "ماذا أطلب؟",
    sales_today: "كيف المبيعات اليوم؟",
    dead_stock: "ما هو المخزون الراكد؟",
  },
  unknown: "أجيب فقط عن هذه الأسئلة الأربعة: ما ينتهي قريبًا، وما يجب طلبه، ومبيعات اليوم، والمخزون الراكد.",
  failed: "لم أتمكن من قراءة البيانات الآن. تأكد أن خادم المرافق يعمل.",
  thinking: "جارٍ البحث...",
  chatRefused: "لا أستطيع الإجابة عن هذا.",
  chatFailed: "لم يتمكن المساعد من الإجابة الآن. حاول مرة أخرى، أو استخدم الأزرار بالأسفل.",
  chatLimit: "وصلت إلى الحد اليومي للأسئلة الحرة. استخدم الأزرار بالأسفل أو حاول غدًا.",
  chatOff: "الأسئلة الحرة متوقفة. استخدم الأزرار بالأسفل.",
  basedOn: (topics: string) => `اعتمادًا على: ${topics}`,
  tools: {
    get_sales: "المبيعات", get_expiring: "المخزون قريب الانتهاء", get_shortages: "الأصناف تحت الحد الأدنى", get_dead_stock: "المخزون الراكد",
    find_item: "البحث عن صنف", get_customer_credit: "إجمالي آجل العملاء", get_supplier_dues: "مستحقات الموردين",
    get_running_out: "أصناف توشك على النفاد", get_overstock: "المخزون الزائد", explain_item_risk: "خطر الصنف", get_period_summary: "تقرير الفترة",
    get_orders_on_the_way: "الطلبيات في الطريق", get_purchase_budget: "ميزانية المشتريات", draft_task: "مسودة مهمة", draft_order: "مسودة طلبية",
  },
  answer: {
    expiring: (d, cur) => {
      const h = d.by_horizon ?? {};
      const within = (k: string) => h[k]?.batches ?? 0;
      const soon = within("30") + within("60") + within("90");
      const top = (d.top ?? []).map((t) => `${t.item_name}${t.batch_no ? ` (تشغيلة ${t.batch_no})` : ""}: ${money(t.value_at_risk, cur)}`).join("؛ ");
      return `${batches(soon)} تنتهي خلال 90 يومًا (منها ${within("30")} خلال 30 يومًا)، و${within("0")} منتهية بالفعل. المتوقع ألا يُباع بوتيرة البيع الحالية: ${money(d.likely_unsold_value, cur)}.${top ? ` الأكبر: ${top}.` : ""}`;
    },
    order: (d, cur) => {
      const sup = d.suppliers ?? [];
      if (!d.items_below_minimum) return "لا توجد أصناف تحت الحد الأدنى. لا شيء يلزم طلبه.";
      const lines = sup.map((x) => `${x.supplier_name}: ${items(x.lines)}${x.est_total == null ? "" : `، حوالي ${money(x.est_total, cur)}`}`).join("؛ ");
      return `${items(d.items_below_minimum)} تحت الحد الأدنى. الطلبيات المقترحة: ${lines}.`;
    },
    sales_today: (d, cur) => d.today?.total === null
      ? `مبيعات اليوم مخفية حتى إغلاق الوردية. نفس اليوم من الأسبوع الماضي: ${money(d.same_day_last_week?.total, cur)}.`
      : `مبيعات اليوم: ${money(d.today?.total, cur)} من ${d.today?.invoices ?? 0} فاتورة. نفس اليوم من الأسبوع الماضي: ${money(d.same_day_last_week?.total, cur)} (${pct(d.change_pct ?? null)}).`,
    dead_stock: (d, cur) => {
      if (!d.items) return "لا يوجد مخزون راكد الآن.";
      const top = (d.top ?? []).map((t) => `${t.item_name}: ${money(t.value_at_risk, cur)}`).join("؛ ");
      return `${items(d.items)} لم تُبَع خلال مدة الركود، وتحبس ${money(d.value, cur)} بسعر التكلفة.${top ? ` الأكبر: ${top}.` : ""}`;
    },
  },
};
