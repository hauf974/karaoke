// Icônes de l'onglet Lecture, dessinées à la main en `currentColor` comme
// celles de la barre d'onglets. Décoratives : le bouton porte le libellé.

export function RestartIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <rect x="4" y="4" width="3" height="16" rx="1" />
      <path d="M20 4.5v15L8.5 12Z" />
    </svg>
  );
}

export function PlayIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d="M7 4v16l13-8Z" />
    </svg>
  );
}

export function PauseIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <rect x="5.5" y="4" width="4.5" height="16" rx="1" />
      <rect x="14" y="4" width="4.5" height="16" rx="1" />
    </svg>
  );
}

export function NextIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d="M4 4.5v15L15.5 12Z" />
      <rect x="17" y="4" width="3" height="16" rx="1" />
    </svg>
  );
}

/** Sablier : la chanson en cours attend son tour, juste après la suivante. */
export function WaitIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round">
      <path d="M5 3h14M5 21h14" strokeLinecap="round" />
      <path d="M7 3h10l-5 9 5 9H7l5-9Z" />
    </svg>
  );
}

/** Poignée de glisser-déposer : deux colonnes de trois points. */
export function GripIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      {[6, 12, 18].map((y) => (
        <g key={y}>
          <circle cx="9" cy={y} r="1.9" />
          <circle cx="15" cy={y} r="1.9" />
        </g>
      ))}
    </svg>
  );
}
