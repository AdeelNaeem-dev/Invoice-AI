export interface DateRange {
  from: string; // YYYY-MM-DD, or "" for no limit
  to: string;
}

export const ALL_TIME: DateRange = { from: "", to: "" };

export const PRESETS = {
  all: "All time",
  this_month: "This month",
  last_month: "Last month",
  last_3_months: "Last 3 months",
  this_year: "This year",
  last_year: "Last year",
} as const;

export type Preset = keyof typeof PRESETS;

/** Local calendar date; toISOString() would shift the day in timezones ahead of UTC. */
export function toIso(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function presetRange(preset: Preset, today: Date = new Date()): DateRange {
  const year = today.getFullYear();
  const month = today.getMonth();
  // Day 0 of a month is the last day of the one before it.
  const span = (from: Date, to: Date) => ({ from: toIso(from), to: toIso(to) });
  switch (preset) {
    case "this_month":
      return span(new Date(year, month, 1), new Date(year, month + 1, 0));
    case "last_month":
      return span(new Date(year, month - 1, 1), new Date(year, month, 0));
    case "last_3_months":
      return span(new Date(year, month - 2, 1), new Date(year, month + 1, 0));
    case "this_year":
      return span(new Date(year, 0, 1), new Date(year, 11, 31));
    case "last_year":
      return span(new Date(year - 1, 0, 1), new Date(year - 1, 11, 31));
    default:
      return ALL_TIME;
  }
}

export function rangeQuery({ from, to }: DateRange): string {
  const params = new URLSearchParams();
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  return params.toString();
}

/** Parse YYYY-MM-DD as a local date (new Date("2026-01-01") would be UTC). */
export function fromIso(value: string): Date | undefined {
  if (!value) return undefined;
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function matchPreset(range: DateRange): Preset | undefined {
  return (Object.keys(PRESETS) as Preset[]).find((key) => {
    const preset = presetRange(key);
    return preset.from === range.from && preset.to === range.to;
  });
}

const dayFormat = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function rangeLabel(range: DateRange): string {
  const preset = matchPreset(range);
  if (preset) return PRESETS[preset];
  const show = (value: string) => (value ? dayFormat.format(fromIso(value)) : "…");
  return range.from === range.to ? show(range.from) : `${show(range.from)} – ${show(range.to)}`;
}
