import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { api } from "./api";
import { CatalogView } from "./components/CatalogView";
import { HomeView } from "./components/HomeView";
import { ImportSettingsModal } from "./components/ImportSettingsModal";
import { NoteReader, type ReaderTab } from "./components/NoteReader";
import { PersistentOmnibox } from "./components/PersistentOmnibox";
import { TodayView } from "./components/TodayView";
import type { ViewName } from "./types";

export function App() {
  const [view, setView] = useState<ViewName>("home");
  const [activeNoteId, setActiveNoteId] = useState<string | null>(null);
  const [activeNoteTab, setActiveNoteTab] = useState<ReaderTab>("clarity");
  const [importsOpen, setImportsOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [inboxCount, setInboxCount] = useState(0);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("clarity-theme");
    return saved === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("clarity-theme", theme);
  }, [theme]);

  function openNote(id: string, tab: ReaderTab = "clarity") {
    setActiveNoteTab(tab);
    setActiveNoteId(id);
  }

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
      <header className={`topbar ${view !== "home" ? "has-omnibox" : ""}`}>
        <div>
          {view !== "home" && (
            <button className="brand-btn" onClick={() => setView("home")}>
              Clarity
            </button>
          )}
        </div>

        {view !== "home" && (
          <PersistentOmnibox
            onOpenImports={() => setImportsOpen(true)}
            onOpenNote={(id) => openNote(id)}
            onVaultChanged={bumpRefresh}
          />
        )}

        <nav className="topnav" aria-label="Primary">
          <button
            className={`nav-link ${view === "focus" ? "active" : ""}`}
            onClick={() => setView("focus")}
          >
            Focus
            {inboxCount > 0 && <span className="nav-dot">{inboxCount}</span>}
          </button>
          <button
            className={`nav-link ${view === "catalog" ? "active" : ""}`}
            onClick={() => setView("catalog")}
          >
            Catalog
          </button>
          <button
            className="theme-toggle"
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
            title={theme === "light" ? "Switch to Dark Mode" : "Switch to Light Mode"}
            aria-label="Toggle theme"
          >
            {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
          </button>
        </nav>
      </header>

      {view === "home" && (
        <HomeView
          onOpenImports={() => setImportsOpen(true)}
          onOpenNote={(id) => openNote(id)}
          onGoFocus={() => setView("focus")}
          onVaultChanged={bumpRefresh}
        />
      )}

      {view === "focus" && (
        <TodayView
          refreshKey={refreshKey}
          onOpenNote={(id) => openNote(id)}
          onVaultChanged={bumpRefresh}
        />
      )}

      {view === "catalog" && (
        <CatalogView
          refreshKey={refreshKey}
          onOpenNote={(id) => openNote(id)}
        />
      )}

      <NoteReader
        noteId={activeNoteId}
        initialTab={activeNoteTab}
        onClose={() => setActiveNoteId(null)}
        onChanged={bumpRefresh}
      />

      <ImportSettingsModal
        open={importsOpen}
        onClose={() => setImportsOpen(false)}
        onImported={bumpRefresh}
        onOpenNote={(id, tab) => openNote(id, tab)}
      />
    </>
  );
}
