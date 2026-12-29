export type Values = Record<string, number | null>;
export type Food = {
  name: string;
  grams: number;
  low: number;
  high: number;
  ingredients: string[];
  preparation: string;
  assumptions: string;
  clarify: string;
  source: string;
  values: Values;
};
export type Meal = {
  id: string;
  created: string;
  sample: boolean;
  items: Food[];
  values: Values;
  low: Values;
  high: Values;
};
let scanAccess = "";
export function setScanAccess(code: string) {
  scanAccess = code;
}
export async function api<T = Meal>(
  path: string,
  method = "GET",
  body?: FormData | object,
): Promise<T> {
  const token = (localStorage.nutriKey ||= crypto.randomUUID());
  const form = body instanceof FormData;
  const accessNeeded =
    path === "scan-access" || path === "analyze" || method === "PATCH";
  const res = await fetch(
    (import.meta.env.VITE_API_URL || "") + "/api/" + path,
    {
      method,
      redirect: "error",
      headers: {
        Authorization: "Bearer " + token,
        ...(accessNeeded && scanAccess && !import.meta.env.VITE_API_URL
          ? { "X-Nutriscan-Access": scanAccess }
          : {}),
        ...(form ? {} : { "Content-Type": "application/json" }),
      },
      body: form ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(95000),
    },
  );
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok || !data)
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Cannot reach the analysis server. Check the API connection.",
    );
  return data;
}
export const display = (v: number | null, precision = 1) =>
  v == null
    ? "Unknown"
    : v === 0
      ? "0"
      : v < 10 ** -precision
        ? "<" + 10 ** -precision
        : String(+v.toFixed(precision));
export function unit(k: string) {
  return k === "calories"
    ? "kcal"
    : ["protein", "carbs", "fat", "saturated", "fibre", "sugar"].includes(k)
      ? "g"
      : ["vitaminA", "vitaminD", "vitaminK", "vitaminB12", "folate"].includes(k)
        ? "µg"
        : "mg";
}
export function title(k: string) {
  return (
    (
      {
        carbs: "Carbohydrates",
        saturated: "Saturated fat",
        fibre: "Dietary fibre",
        fat: "Total fat",
      } as Record<string, string>
    )[k] || (k[0].toUpperCase() + k.slice(1)).replace("Vitamin", "Vitamin ")
  );
}
export function csv(meal: Meal) {
  const keys = Object.keys(meal.values);
  const rows = [
    [
      "Estimated food",
      "Grams",
      "Min g",
      "Max g",
      "Source",
      "Assumptions",
      "Ingredients",
      "Preparation",
      "Confirmation needed",
      ...keys.map((k) => title(k) + " (" + unit(k) + ")"),
    ],
    ...meal.items.map((i) => [
      i.name,
      i.grams,
      i.low,
      i.high,
      i.source,
      i.assumptions,
      i.ingredients.join(", "),
      i.preparation,
      i.clarify,
      ...keys.map((k) => i.values[k]),
    ]),
    [
      "Total (estimated)",
      "",
      "",
      "",
      "",
      "",
      "",
      "",
      "",
      ...keys.map((k) => meal.values[k]),
    ],
  ];
  return rows
    .map((row) =>
      row
        .map(
          (v) =>
            '"' +
            String(v ?? "Unknown")
              .replace(/^([\s]*[=+@-])/, "'$1")
              .replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
}
export function download(meal: Meal) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff" + csv(meal)], { type: "text/csv;charset=utf-8" }),
  );
  a.download = "NutriScanX.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
