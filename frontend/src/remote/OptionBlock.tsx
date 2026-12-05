import { ReactNode } from "react";

/** Bloc compact de l'onglet Options, nommé par son titre. */
export function OptionBlock({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="option-block" aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
