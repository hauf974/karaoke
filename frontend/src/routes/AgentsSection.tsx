import { useCallback, useEffect, useState } from "react";
import { LocalAgent, api } from "../api";

const POLL_INTERVAL_MS = 10000;

function relativeTime(value: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - new Date(value).getTime()) / 1000));
  if (seconds < 60) {
    return `il y a ${seconds} s`;
  }
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) {
    return `il y a ${minutes} min`;
  }
  const hours = Math.floor(minutes / 60);
  return `il y a ${hours} h`;
}

function startCommandBash(): string {
  return `ADMIN_PASSWORD=... python tools/local_worker.py --server ${window.location.origin}`;
}

// PowerShell n'accepte pas la syntaxe `VAR=valeur commande` : la variable
// d'environnement se définit sur une ligne séparée.
function startCommandPowerShell(): string {
  return (
    `$env:ADMIN_PASSWORD = "..."\n` +
    `python tools/local_worker.py --server ${window.location.origin}`
  );
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Hors contexte sécurisé (HTTP sur le réseau local), le presse-papier moderne est absent.
    const field = document.createElement("textarea");
    field.value = text;
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    try {
      return document.execCommand("copy");
    } finally {
      document.body.removeChild(field);
    }
  }
}

export function AgentsSection() {
  const [agents, setAgents] = useState<LocalAgent[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [copied, setCopied] = useState<Record<"bash" | "powershell", boolean | null>>({
    bash: null,
    powershell: null,
  });

  const refresh = useCallback(async () => {
    try {
      setAgents(await api.listAgents());
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const copy = async (shell: "bash" | "powershell") => {
    const text = shell === "bash" ? startCommandBash() : startCommandPowerShell();
    const ok = await copyToClipboard(text);
    setCopied((previous) => ({ ...previous, [shell]: ok }));
  };

  return (
    <section className="import-section">
      <h2>Agents de traitement local</h2>
      <p className="hint">
        À lancer dans un terminal du PC d'administration, à la racine du dépôt. Remplacer les
        points de suspension par le mot de passe d'administration.
      </p>

      <p className="hint">macOS, Linux (bash) :</p>
      <pre className="command">{startCommandBash()}</pre>
      <button type="button" onClick={() => void copy("bash")}>
        Copier la commande (bash)
      </button>
      {copied.bash === true && <span className="hint"> Commande copiée.</span>}
      {copied.bash === false && (
        <span className="hint"> Copie impossible, sélectionner la commande ci-dessus.</span>
      )}

      <p className="hint">Windows (PowerShell) :</p>
      <pre className="command">{startCommandPowerShell()}</pre>
      <button type="button" onClick={() => void copy("powershell")}>
        Copier la commande (PowerShell)
      </button>
      {copied.powershell === true && <span className="hint"> Commande copiée.</span>}
      {copied.powershell === false && (
        <span className="hint"> Copie impossible, sélectionner la commande ci-dessus.</span>
      )}
      {loadError && <div className="error">Impossible de charger la liste des agents.</div>}
      {agents.length === 0 ? (
        <p className="hint">Aucun agent connecté : les demandes restent en attente.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Nom</th>
                <th>Statut</th>
                <th>Dernier signe de vie</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((agent) => (
                <tr key={agent.id}>
                  <td>{agent.name}</td>
                  <td>
                    <span className={`status ${agent.online ? "status-done" : "status-offline"}`}>
                      {agent.online ? "En ligne" : "Hors ligne"}
                    </span>
                  </td>
                  <td>{relativeTime(agent.last_seen, now)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
