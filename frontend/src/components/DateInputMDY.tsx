import { useEffect, useRef, useState } from "react";
import { Calendar } from "lucide-react";
import { formatDateMDY, parseMDYToIso } from "../utils/dateFormat";

interface Props {
  value: string; // ISO YYYY-MM-DD or ""
  onChange: (iso: string) => void;
  title?: string;
}

/** Displays and accepts dates strictly in MM/DD/YYYY while storing ISO YYYY-MM-DD. */
export function DateInputMDY({ value, onChange, title = "Due date (MM/DD/YYYY)" }: Props) {
  const [draft, setDraft] = useState(formatDateMDY(value));
  const nativeRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    setDraft(formatDateMDY(value));
  }, [value]);

  function commit(raw: string) {
    const trimmed = raw.trim();
    if (!trimmed) {
      if (value !== "") onChange("");
      return;
    }
    const iso = parseMDYToIso(trimmed);
    if (iso) {
      setDraft(formatDateMDY(iso));
      if (iso !== value) onChange(iso);
    } else {
      // Revert to last valid value
      setDraft(formatDateMDY(value));
    }
  }

  return (
    <div className="mdy-date-wrap" title={title}>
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
          }
        }}
      />
      <button
        type="button"
        className="mdy-cal-btn"
        onClick={() => {
          const el = nativeRef.current;
          if (!el) return;
          if (typeof el.showPicker === "function") el.showPicker();
          else el.focus();
        }}
        aria-label="Pick date"
      >
        <Calendar size={12} />
      </button>
      <input
        ref={nativeRef}
        type="date"
        tabIndex={-1}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        style={{
          position: "absolute",
          opacity: 0,
          pointerEvents: "none",
          width: 0,
          height: 0,
        }}
      />
    </div>
  );
}
