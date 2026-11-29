import { useEffect, useState } from "react";
import { api } from "./api";
import { CatalogView } from "./components/CatalogView";
import { HomeView } from "./components/HomeView";
import { ImportSettingsModal } from "./components/ImportSettingsModal";
import { NoteReader } from "./components/NoteReader";
import { TodayView } from "./components/TodayView";
import type { ViewName } from "./types";

export function App() {
  const [view, setView] = useState<ViewName>("home");
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null);
  const [importsOpen, setImportsOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [inboxCount, setInboxCount] = useState(0);

  function bumpRefresh() {
    setRefreshKey((k) => k + 1);
  }

  useEffect(() => {
    api
      .getOutstanding()
      .then((d) => setInboxCount(d.inbox.length))
      .catch(() => {});
  }, [refreshKey]);

  return (
    <>
      <header className="topbar">
        <div>
          {view !== "home" && (
            <button className="brand-btn" onClick={() => setView("home")}>
              Clarity
            </button>
          )}
        </div>
        <nav className="topnav" aria-label="Primary">
          <button
            className={`nav-link ${view === "today" ? "active" : ""}`}
            onClick={() => setView("today")}
          >
            Today
            {inboxCount > 0 && <span className="nav-dot">{inboxCount}</span>}
          </button>
          <button
            className={`nav-link ${view === "catalog" ? "active" : ""}`}
            onClick={() => setView("catalog")}
          >
            Catalog
          </button>
        </nav>
      </header>

      {view === "home" && (
        <HomeView
          onOpenImports={() => setImportsOpen(true)}
          onOpenNote={(id) => setActiveNoteId(id)}
          onGoToday={() => setView("today")}
          onVaultChanged={bumpRefresh}
        />
      )}

      {view === "today" && (
        <TodayView
          refreshKey={refreshKey}
          onOpenNote={(id) => setActiveNoteId(id)}
          onVaultChanged={bumpRefresh}
        />
      )}

      {view === "catalog" && (
        <CatalogView
          refreshKey={refreshKey}
          onOpenNote={(id) => setActiveNoteId(id)}
        />
      )}

      <NoteReader
        noteId={activeNoteId}
        onClose={() => setActiveNoteId(null)}
        onChanged={bumpRefresh}
      />

      <ImportSettingsModal
        open={importsOpen}
        onClose={() => setImportsOpen(false)}
        onImported={bumpRefresh}
      />
    </>
  );
}
