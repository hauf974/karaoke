export type RemoteTab = "search" | "playback" | "options";

const TABS: { id: RemoteTab; label: string; icon: JSX.Element }[] = [
  { id: "search", label: "Recherche", icon: <SearchIcon /> },
  { id: "playback", label: "Lecture", icon: <PlayIcon /> },
  { id: "options", label: "Options", icon: <GearIcon /> },
];

export function tabPanelId(tab: RemoteTab): string {
  return `remote-panel-${tab}`;
}

interface Props {
  active: RemoteTab;
  onChange: (tab: RemoteTab) => void;
}

/** Barre de trois onglets fixée en bas, à portée du pouce (section 8). */
export function TabBar({ active, onChange }: Props) {
  return (
    <nav className="tab-bar" role="tablist" aria-label="Onglets de la télécommande">
      {TABS.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          className="tab-bar__tab"
          aria-selected={tab.id === active}
          aria-controls={tabPanelId(tab.id)}
          onClick={() => onChange(tab.id)}
        >
          {tab.icon}
          <span>{tab.label}</span>
        </button>
      ))}
    </nav>
  );
}

// Icônes dessinées à la main, en `currentColor` : la couleur suit l'onglet
// actif sans bibliothèque d'icônes.
function SearchIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor">
      <circle cx="10" cy="10" r="6.5" strokeWidth="2.5" />
      <line x1="15" y1="15" x2="21" y2="21" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

function PlayIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d="M6 3.5 21 12 6 20.5Z" />
    </svg>
  );
}

function GearIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      {[0, 45, 90, 135, 180, 225, 270, 315].map((angle) => (
        <rect
          key={angle}
          x="10"
          y="1.5"
          width="4"
          height="5"
          rx="1"
          transform={`rotate(${angle} 12 12)`}
        />
      ))}
      <circle cx="12" cy="12" r="5.75" fill="none" stroke="currentColor" strokeWidth="3.5" />
    </svg>
  );
}
