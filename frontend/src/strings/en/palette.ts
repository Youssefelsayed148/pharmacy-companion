export const palette = {
  title: "Search",
  placeholder: "Type to search items, batches and suppliers",
  empty: "Nothing found.",
  hintMin: "Type at least 2 characters to search.",
  groupGo: "Go to",
  groupItems: "Items",
  groupBatches: "Batches",
  groupSuppliers: "Suppliers",
  batch: (no: string | null) => (no ? `Batch ${no}` : "Batch"),
};
