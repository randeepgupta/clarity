import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Calendar, ChevronLeft, ChevronRight, X } from "lucide-react";
import { formatDateMDY, parseMDYToIso } from "../utils/dateFormat";

interface Props {
  value: string; // ISO YYYY-MM-DD or ""
  onChange: (iso: string) => void;
  title?: string;
}

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const DOW = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];

function todayParts(): { y: number; m: number; d: number; iso: string } {
  const now = new Date();
  const y = now.getFullYear();
  const m = now.getMonth() + 1;
  const d = now.getDate();
  return {
    y,
    m,
    d,
    iso: `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`,
  };
}

function addDaysToIso(days: number): string {
  const dt = new Date();
  dt.setDate(dt.getDate() + days);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
}

/** Displays and accepts dates strictly in MM/DD/YYYY with a clean dismissible calendar popover & 1-click clear. */
export function DateInputMDY({ value, onChange, title = "Due date (MM/DD/YYYY)" }: Props) {
  const [draft, setDraft] = useState(formatDateMDY(value));
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const popRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 0, left: 0 });

  const initial = value && /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? { y: Number(value.slice(0, 4)), m: Number(value.slice(5, 7)) }
    : { y: todayParts().y, m: todayParts().m };
  const [viewYear, setViewYear] = useState(initial.y);
  const [viewMonth, setViewMonth] = useState(initial.m);

  useEffect(() => {
    setDraft(formatDateMDY(value));
    if (value && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      setViewYear(Number(value.slice(0, 4)));
      setViewMonth(Number(value.slice(5, 7)));
    }
  }, [value]);

  useEffect(() => {
    if (!open) return;
    function handleOutside(e: MouseEvent) {
      const target = e.target as Node;
      if (
        wrapRef.current &&
        !wrapRef.current.contains(target) &&
        popRef.current &&
        !popRef.current.contains(target)
      ) {
        setOpen(false);
      }
    }
    function handleEsc(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [open]);

  function openPopover() {
    if (!wrapRef.current) return;
    const rect = wrapRef.current.getBoundingClientRect();
    const popW = 248;
    const popH = 290;
    const left = Math.max(12, Math.min(window.innerWidth - popW - 12, rect.right - popW));
    const spaceBelow = window.innerHeight - rect.bottom;
    const top = spaceBelow < popH + 16 ? Math.max(12, rect.top - popH - 6) : rect.bottom + 6;
    setPos({ top, left });
    setOpen((prev) => !prev);
  }

  function commit(raw: string) {
    const trimmed = raw.trim();
    if (!trimmed) {
      setDraft("");
      if (value !== "") onChange("");
      return;
    }
    const iso = parseMDYToIso(trimmed);
    if (iso) {
      setDraft(formatDateMDY(iso));
      if (iso !== value) onChange(iso);
    } else {
      setDraft(formatDateMDY(value));
    }
  }

  function pickIso(iso: string) {
    setDraft(formatDateMDY(iso));
    onChange(iso);
    setOpen(false);
  }

  function clearDate(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    setDraft("");
    onChange("");
    setOpen(false);
  }

  function stepMonth(delta: number) {
    let m = viewMonth + delta;
    let y = viewYear;
    if (m < 1) {
      m = 12;
      y -= 1;
    } else if (m > 12) {
      m = 1;
      y += 1;
    }
    setViewMonth(m);
    setViewYear(y);
  }

  const firstDow = new Date(viewYear, viewMonth - 1, 1).getDay();
  const daysInMonth = new Date(viewYear, viewMonth, 0).getDate();
  const todayIso = todayParts().iso;
  const cells: (number | null)[] = [];
  for (let i = 0; i < firstDow; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);

  return (
    <div
      ref={wrapRef}
      className="mdy-date-wrap"
      title={title}
      onClick={(e) => e.stopPropagation()}
    >
      <input
        type="text"
        className="mdy-date-text"
        placeholder="MM/DD/YYYY"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={(e) => commit(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit(draft);
            setOpen(false);
          } else if (e.key === "Escape") {
            setDraft(formatDateMDY(value));
            setOpen(false);
          }
        }}
      />
      {value && (
        <button
          type="button"
          className="mdy-cal-btn"
          onClick={clearDate}
          title="Clear due date"
          aria-label="Clear due date"
        >
          <X size={12} />
        </button>
      )}
      <button
        type="button"
        className="mdy-cal-btn"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          openPopover();
        }}
        title="Open calendar"
        aria-label="Pick date"
      >
        <Calendar size={12} />
      </button>

      {open &&
        createPortal(
          <div
            ref={popRef}
            className="cal-popover"
            style={{ top: pos.top, left: pos.left }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="cal-quick-row">
              <button type="button" className="cal-quick-btn" onClick={() => pickIso(todayIso)}>
                Today
              </button>
              <button type="button" className="cal-quick-btn" onClick={() => pickIso(addDaysToIso(1))}>
                Tomorrow
              </button>
              <button type="button" className="cal-quick-btn" onClick={() => pickIso(addDaysToIso(7))}>
                +7d
              </button>
              {value && (
                <button type="button" className="cal-quick-btn cal-clear-btn" onClick={clearDate}>
                  Clear
                </button>
              )}
            </div>

            <div className="cal-nav">
              <button type="button" className="cal-nav-btn" onClick={() => stepMonth(-1)} aria-label="Previous month">
                <ChevronLeft size={14} />
              </button>
              <span className="cal-month-label">
                {MONTH_NAMES[viewMonth - 1]} {viewYear}
              </span>
              <button type="button" className="cal-nav-btn" onClick={() => stepMonth(1)} aria-label="Next month">
                <ChevronRight size={14} />
              </button>
            </div>

            <div className="cal-grid">
              {DOW.map((d) => (
                <div key={d} className="cal-dow">
                  {d}
                </div>
              ))}
              {cells.map((day, idx) => {
                if (day === null) return <div key={`e_${idx}`} />;
                const iso = `${viewYear}-${String(viewMonth).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
                const isSelected = iso === value;
                const isToday = iso === todayIso;
                return (
                  <button
                    key={iso}
                    type="button"
                    className={`cal-day ${isSelected ? "selected" : ""} ${isToday ? "today" : ""}`}
                    onClick={() => pickIso(iso)}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}
