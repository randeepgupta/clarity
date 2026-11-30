import { useState } from "react";
import { DigestView } from "./DigestView";
import { OutstandingView } from "./OutstandingView";

interface Props {
  refreshKey: number;
  onOpenNote: (id: string) => void;
  onVaultChanged: () => void;
}

export function TodayView({ refreshKey, onOpenNote, onVaultChanged }: Props) {
  const [subtab, setSubtab] = useState<"action" | "digest">("action");

  return (
    <div>
      <div
        className="page-container"
        style={{ paddingBottom: 0, display: "flex", justifyContent: "flex-end" }}
      >
        <div className="segmented-control">
          <button
            className={`segmented-btn ${subtab === "action" ? "active" : ""}`}
            onClick={() => setSubtab("action")}
          >
            Action &amp; Due Now
          </button>
          <button
            className={`segmented-btn ${subtab === "digest" ? "active" : ""}`}
            onClick={() => setSubtab("digest")}
          >
            Weekly &amp; Prep
          </button>
        </div>
      </div>

      {subtab === "action" ? (
        <OutstandingView
          refreshKey={refreshKey}
          onOpenNote={onOpenNote}
          onVaultChanged={onVaultChanged}
        />
      ) : (
        <DigestView refreshKey={refreshKey} onOpenNote={onOpenNote} />
      )}
    </div>
  );
}
