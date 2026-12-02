import { ImportRequest } from "../api";

export interface BatchParseResult {
  items: ImportRequest[];
  errors: string[];
}

/** Une entrée par ligne (section 9, lots de demandes hors soirée) : soit une

 * adresse http(s), soit « Artiste - Titre ». Les lignes vides sont ignorées,
 * les lignes mal formées sont rapportées sans bloquer les autres. */
export function parseBatchImportText(text: string): BatchParseResult {
  const items: ImportRequest[] = [];
  const errors: string[] = [];

  text.split("\n").forEach((rawLine, index) => {
    const line = rawLine.trim();
    if (!line) {
      return;
    }
    if (line.startsWith("http://") || line.startsWith("https://")) {
      items.push({ youtube_url: line });
      return;
    }
    const separator = line.indexOf(" - ");
    if (separator === -1) {
      errors.push(`Ligne ${index + 1} : indiquer une adresse, ou « Artiste - Titre ».`);
      return;
    }
    // L'artiste et le titre sont garantis non vides à ce stade : `line` est
    // déjà réduite par le `trim()` ci-dessus, donc ni le texte avant le
    // séparateur (position 0) ni celui après ne peuvent être uniquement fait
    // d'espaces sans que `indexOf(" - ")` échoue déjà.
    const artist = line.slice(0, separator);
    const title = line.slice(separator + 3).trim();
    items.push({ artist, title });
  });

  return { items, errors };
}
