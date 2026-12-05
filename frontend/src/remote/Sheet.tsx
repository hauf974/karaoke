import { ReactNode } from "react";

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/** Feuille en bas d'écran, générique : ajout d'un titre, demande d'ajout,
 * et au sprint 4 les options d'une tuile de la file. Le parent l'affiche ou
 * la retire ; un appui hors de la feuille la ferme. */
export function Sheet({ title, onClose, children }: Props) {
  return (
    <div className="sheet">
      <div className="sheet__backdrop" onClick={onClose} />
      <section className="sheet__panel" role="dialog" aria-modal="true" aria-label={title}>
        <header className="sheet__header">
          <h2>{title}</h2>
          <button type="button" className="sheet__close" aria-label="Fermer" onClick={onClose}>
            ×
          </button>
        </header>
        {children}
      </section>
    </div>
  );
}
