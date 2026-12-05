import { useEffect, useRef, useState } from "react";

export interface PlaybackState {
  track_id: number | null;
  playing: boolean;
  position_seconds: number;
  vocal_volume: number;
  semitones: number;
  speed: number;
  audio_effects_enabled: boolean;
  revision: number;
}

export type PlaybackCommand =
  | { type: "load"; track_id: number }
  | { type: "play" }
  | { type: "pause" }
  | { type: "seek"; position_seconds: number }
  | { type: "settings"; vocal_volume?: number; semitones?: number; speed?: number }
  | { type: "progress"; position_seconds: number }
  | { type: "stop" };

export interface UsePlaybackResult {
  state: PlaybackState | null;
  /** Faux juste après une coupure, en attendant la reconnexion automatique. */
  connected: boolean;
  /** Vrai seulement après une coupure (ou un premier essai manqué), jusqu'à
   * la reconnexion : rien à signaler pendant la toute première connexion. */
  lost: boolean;
  send: (command: PlaybackCommand) => void;
}

const RECONNECT_MIN_MS = 1000;
const RECONNECT_MAX_MS = 10000;

function socketUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  return `${protocol}://${window.location.host}/api/playback/ws`;
}

/** Connexion WebSocket à l'état de lecture partagé, avec reconnexion automatique
 * à attente croissante. Les actions faites pendant une coupure ne sont pas
 * rejouées (section 12 du cahier des charges) : on affiche juste l'état courant. */
export function usePlayback(): UsePlaybackResult {
  const [state, setState] = useState<PlaybackState | null>(null);
  const [link, setLink] = useState<"connecting" | "online" | "lost">("connecting");
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let cancelled = false;
    let attempt = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const connect = () => {
      if (cancelled) {
        return;
      }
      const socket = new WebSocket(socketUrl());
      socketRef.current = socket;

      socket.addEventListener("open", () => {
        attempt = 0;
        setLink("online");
      });
      socket.addEventListener("message", (event) => {
        try {
          setState(JSON.parse(event.data as string) as PlaybackState);
        } catch {
          // message mal formé : ignoré, la connexion reste ouverte.
        }
      });
      socket.addEventListener("close", () => {
        if (cancelled) {
          return;
        }
        setLink("lost");
        attempt += 1;
        const delay = Math.min(RECONNECT_MIN_MS * 2 ** attempt, RECONNECT_MAX_MS);
        timer = setTimeout(connect, delay);
      });
      socket.addEventListener("error", () => socket.close());
    };

    connect();

    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
      socketRef.current?.close();
    };
  }, []);

  const send = (command: PlaybackCommand) => {
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify(command));
    }
  };

  return { state, connected: link === "online", lost: link === "lost", send };
}
