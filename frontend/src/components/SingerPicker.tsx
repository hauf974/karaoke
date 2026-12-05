import { useEffect, useState } from "react";
import { SingerSummary, api } from "../api";

interface Props {
  value: string;
  onChange: (name: string) => void;
}

/** Choix d'un chanteur : un des prénoms déjà utilisés dans la soirée, en
 * boutons faciles à toucher, ou un nouveau nom (section 2, mode animateur).
 * Sert à l'ajout d'un titre et à la modification du chanteur d'une entrée. */
export function SingerPicker({ value, onChange }: Props) {
  const [singers, setSingers] = useState<SingerSummary[]>([]);

  useEffect(() => {
    api
      .getSingers()
      .then(setSingers)
      .catch(() => setSingers([]));
  }, []);

  return (
    <>
      {singers.length > 0 && (
        <div className="singer-choices" role="group" aria-label="Chanteurs de la soirée">
          {singers.map((singer) => (
            <button
              key={singer.id}
              type="button"
              className="singer-choice"
              aria-pressed={singer.name === value.trim()}
              onClick={() => onChange(singer.name)}
            >
              {singer.name}
            </button>
          ))}
        </div>
      )}
      <label>
        {singers.length > 0 ? "Ou un nouveau chanteur" : "Chanteur"}
        <input
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Prénom…"
          autoComplete="off"
          enterKeyHint="done"
        />
      </label>
    </>
  );
}
