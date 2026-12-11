"use client";

import { CalendarIcon } from "@solar-icons/react/linear/calendar";
import { AltArrowDownIcon } from "@solar-icons/react/linear/alt-arrow-down";
import { useEffect, useRef, useState } from "react";
import { DayPicker } from "react-day-picker";
import "react-day-picker/style.css";
import { Button, buttonVariants } from "@/components/ui/button";
import { type DateRange, PRESETS, type Preset, fromIso, matchPreset, presetRange, rangeLabel, toIso } from "@/lib/date-range";
import { cn } from "@/lib/utils";

const CALENDAR_THEME = {
  "--rdp-accent-color": "#0f766e",
  "--rdp-accent-background-color": "#ccfbf1",
  "--rdp-day-height": "1.75rem",
  "--rdp-day-width": "1.75rem",
  "--rdp-day_button-height": "1.625rem",
  "--rdp-day_button-width": "1.625rem",
  "--rdp-nav-height": "1.75rem",
  "--rdp-nav_button-height": "1.5rem",
  "--rdp-nav_button-width": "1.5rem",
  "--rdp-months-gap": "1rem",
} as React.CSSProperties;

/** One button that opens a calendar: pick a preset, or click a start day and then an end day. */
export function DateRangePicker({ value, onChange }: { value: DateRange; onChange: (range: DateRange) => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  const [month, setMonth] = useState(() => new Date());
  const [months, setMonths] = useState(2);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  function toggle() {
    if (!open) {
      // Start from what is applied; unapplied clicks from last time are dropped.
      setDraft(value);
      setMonths(window.innerWidth >= 1024 ? 2 : 1);
      setMonth(value.from ? fromIso(value.from)! : new Date());
    }
    setOpen(!open);
  }

  function apply(range: DateRange) {
    onChange(range);
    setOpen(false);
    trigger.current?.focus();
  }

  function pick(day: Date) {
    const clicked = toIso(day);
    // First click (or a click after a full range) starts again; the second click closes the range.
    if (!draft.from || draft.to) setDraft({ from: clicked, to: "" });
    else if (clicked < draft.from) setDraft({ from: clicked, to: draft.from });
    else setDraft({ from: draft.from, to: clicked });
  }

  const active = matchPreset(draft);
  const years = new Date().getFullYear();

  return (
    <div ref={root} className="relative">
      <button
        ref={trigger}
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-haspopup="dialog"
        className={buttonVariants({ variant: "outline", className: "font-normal" })}
      >
        <CalendarIcon className="size-4 text-teal-700" aria-hidden />
        <span className="sr-only">Date range: </span>
        {rangeLabel(value)}
        <AltArrowDownIcon className="size-4 text-slate-400" aria-hidden />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Choose dates"
          className="absolute left-0 top-full sm:left-auto sm:right-0 z-20 mt-2 flex w-max max-w-[calc(100vw-2rem)] flex-col rounded-xl border border-slate-200 bg-white shadow-xl sm:flex-row"
        >
          <div className="flex flex-wrap gap-1 border-b border-slate-100 p-2 sm:w-28 sm:flex-col sm:flex-nowrap sm:border-b-0 sm:border-r">
            {(Object.keys(PRESETS) as Preset[]).map((key) => (
              <button
                key={key}
                type="button"
                aria-pressed={active === key}
                onClick={() => apply(presetRange(key))}
                className={cn(
                  "rounded-md px-2 py-1 text-left text-xs",
                  active === key ? "bg-teal-50 font-medium text-teal-800" : "text-slate-600 hover:bg-slate-100",
                )}
              >
                {PRESETS[key]}
              </button>
            ))}
          </div>
          <div className="p-2">
            <div className="text-xs">
              <DayPicker
                mode="range"
                style={CALENDAR_THEME}
                numberOfMonths={months}
                month={month}
                onMonthChange={setMonth}
                captionLayout="dropdown"
                startMonth={new Date(years - 10, 0)}
                endMonth={new Date(years + 1, 11)}
                weekStartsOn={1}
                showOutsideDays={false}
                selected={{ from: fromIso(draft.from), to: fromIso(draft.to || draft.from) }}
                onSelect={(_range, day) => pick(day)}
              />
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2">
              <p aria-live="polite" className="text-xs text-slate-500">
                {draft.from && !draft.to ? "Now click the end date, or apply for one day." : rangeLabel(draft)}
              </p>
              <div className="flex gap-2">
                <Button variant="outline" className="px-3 py-1 text-xs" onClick={() => apply({ from: "", to: "" })}>
                  Clear
                </Button>
                <Button className="px-3 py-1 text-xs" onClick={() => apply({ from: draft.from, to: draft.to || draft.from })}>Apply</Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
