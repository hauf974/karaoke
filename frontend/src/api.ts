export type Space = "admin" | "remote";

export interface Me {
  role: Space;
}

export type ImportStatus =
  | "pending"
  | "running"
  | "done"
  | "error"
  | "lyrics_missing"
  | "to_check"
  | "blocked";

export type SongRequestChannel = "admin" | "animator" | "client" | "batch";

export interface ImportJob {
  id: number;
  youtube_url: string | null;
  artist: string | null;
  title: string | null;
  status: ImportStatus;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  track_id: number | null;
  channel: SongRequestChannel;
  assigned_agent_id: string | null;
  locked_until: string | null;
  attempts: number;
}

export interface ImportRequest {
  youtube_url?: string;
  artist?: string;
  title?: string;
  channel?: SongRequestChannel;
}

export interface LocalAgent {
  id: string;
  name: string;
  first_seen: string;
  last_seen: string;
  online: boolean;
}

export type TrackStatus = "ready" | "lyrics_missing" | "to_check";

export interface TrackSummary {
  id: number;
  artist: string;
  title: string;
  duration_seconds: number;
  status: TrackStatus;
  has_lyrics: boolean;
}

export type TrackSource = "server_pipeline" | "local_bundle";

export interface AdminTrack {
  id: number;
  artist: string;
  title: string;
  duration_seconds: number;
  vocal_path: string;
  instrumental_path: string;
  lyrics_path: string | null;
  status: TrackStatus;
  source: TrackSource;
  created_at: string;
}

export interface AdminTrackUpdate {
  artist?: string;
  title?: string;
  status?: TrackStatus;
}

export interface ClientState {
  autonomous_mode: boolean;
  evening_open: boolean;
  accepting: boolean;
  registered: boolean;
  singer_name: string | null;
}

export interface ClientQueueEntry {
  id: number;
  status: QueueEntryStatus;
  track_id: number;
  artist: string;
  title: string;
  duration_seconds: number;
}

export interface ClientRequest {
  id: number;
  artist: string | null;
  title: string | null;
}

export interface ClientMine {
  queue: ClientQueueEntry[];
  requests: ClientRequest[];
}

export interface LyricsWord {
  text: string;
  start: number;
  end: number;
}

export interface LyricsLine {
  time: number;
  text: string;
  /** Minutage au mot, seulement si le serveur en a un valable pour ces paroles. */
  words?: LyricsWord[] | null;
}

export interface LyricsResponse {
  lines: LyricsLine[];
  offset_ms: number;
}

export type ProcessingLocation = "server" | "local";

export type QueueSortAlgorithm = "equite_jamais_chante";

export interface AdminSettings {
  processing_location: ProcessingLocation;
  audio_effects_enabled: boolean;
  queue_sort_algorithm: QueueSortAlgorithm;
  queue_limit_per_singer: number;
  queue_auto_sort_on_add: boolean;
  inter_song_wait_seconds: number;
  banner_enabled: boolean;
  announcement_display_seconds: number;
  announcement_pause_seconds: number;
  next_singer_lead_seconds: number;
  waiting_screen_enabled: boolean;
  autonomous_mode: boolean;
  alert_channel: AlertChannel;
}

export type AlertChannel = "none" | "email" | "telegram";

export interface AdminSettingsUpdate {
  processing_location?: ProcessingLocation;
  audio_effects_enabled?: boolean;
  queue_sort_algorithm?: QueueSortAlgorithm;
  queue_limit_per_singer?: number;
  queue_auto_sort_on_add?: boolean;
  inter_song_wait_seconds?: number;
  banner_enabled?: boolean;
  announcement_display_seconds?: number;
  announcement_pause_seconds?: number;
  next_singer_lead_seconds?: number;
  waiting_screen_enabled?: boolean;
  autonomous_mode?: boolean;
  alert_channel?: AlertChannel;
}

export interface DisplaySettings {
  inter_song_wait_seconds: number;
  banner_enabled: boolean;
  announcement_display_seconds: number;
  announcement_pause_seconds: number;
  next_singer_lead_seconds: number;
  waiting_screen_enabled: boolean;
  autonomous_mode: boolean;
  session_code: string | null;
}

export interface Announcement {
  id: number;
  text: string;
  active: boolean;
  starts_at: string | null;
  ends_at: string | null;
  created_at: string;
}

export interface AnnouncementCreate {
  text: string;
  active?: boolean;
  starts_at?: string | null;
  ends_at?: string | null;
}

export interface AnnouncementUpdate {
  text?: string;
  active?: boolean;
  starts_at?: string | null;
  ends_at?: string | null;
}

export interface AnnouncementPublic {
  id: number;
  text: string;
}

export interface EveningState {
  id: number;
  session_code: string;
  opened_at: string;
  end_time: string | null;
  stop_after_current: boolean;
  estimated_queue_end: string;
  accepting: boolean;
  queue_length: number;
}

export interface SingerSummary {
  id: number;
  name: string;
}

export type QueueEntryStatus = "waiting" | "on_hold" | "playing" | "done" | "removed";

export interface QueueEntry {
  id: number;
  status: QueueEntryStatus;
  pinned: boolean;
  requested_at: string;
  singer_id: number;
  singer_name: string;
  track_id: number;
  artist: string;
  title: string;
  duration_seconds: number;
}

export interface AdvanceResult {
  track_id: number | null;
  queue_entry_id: number | null;
}

export interface AdvancePayload {
  respect_stop_flag?: boolean;
  expected_entry_id?: number | null;
  // Sans chanson en cours : 409 si une chanson a démarré entre-temps.
  expect_idle?: boolean;
}

/** Épinglage retiré par « Trier automatiquement », à renvoyer pour annuler. */
export interface QueuePin {
  entry_id: number;
  position: number;
}

export interface AutoSortResult {
  previous_pins: QueuePin[];
  queue: QueueEntry[];
}

export interface NextUp {
  queue_entry_id: number;
  track_id: number;
  artist: string;
  title: string;
  singer_name: string;
}

export const INVALID_INPUT_MESSAGE = "Saisie invalide.";

/** Lit le corps d'une réponse en erreur de FastAPI. Les routes client
 * (jalon 5) renvoient {"detail": {"code": "...", ...}}, pour que le front
 * choisisse le message exact du cahier des charges ; les autres renvoient
 * {"detail": "texte"}, affiché tel quel plutôt que le JSON brut ; un tableau
 * est l'erreur de validation de FastAPI (422), illisible telle quelle. */
export function parseErrorBody(
  text: string,
  fallback: string,
): { message: string; detail?: ApiErrorDetail } {
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    if (typeof parsed.detail === "string") {
      return { message: parsed.detail };
    }
    if (Array.isArray(parsed.detail)) {
      return { message: INVALID_INPUT_MESSAGE };
    }
    if (parsed.detail && typeof parsed.detail === "object") {
      return { message: text, detail: parsed.detail as ApiErrorDetail };
    }
  } catch {
    // Corps non JSON (page d'erreur d'un mandataire) : texte brut.
  }
  return { message: text || fallback };
}

async function throwForErrorResponse(response: Response): Promise<never> {
  const { message, detail } = parseErrorBody(await response.text(), response.statusText);
  throw new ApiError(response.status, message, detail);
}

async function request<T>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "include",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    await throwForErrorResponse(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

// Envoi d'un fichier (bundle local, section 9) : FormData, jamais de
// Content-Type manuel (le navigateur pose la frontière multipart lui-même).
async function requestFile<T>(method: "POST", path: string, file: File, field: string): Promise<T> {
  const formData = new FormData();
  formData.append(field, file);
  const response = await fetch(path, { method, credentials: "include", body: formData });
  if (!response.ok) {
    await throwForErrorResponse(response);
  }
  return (await response.json()) as T;
}

export interface ApiErrorDetail {
  code?: string;
  [key: string]: unknown;
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: ApiErrorDetail) {
    super(message);
  }

  get code(): string | undefined {
    return this.detail?.code;
  }
}

export const api = {
  me(space: Space): Promise<Me> {
    return request<Me>("GET", `/api/${space}/me`);
  },
  login(space: Space, password: string): Promise<Me> {
    return request<Me>("POST", `/api/${space}/login`, { password });
  },
  logout(space: Space): Promise<{ ok: boolean }> {
    return request<{ ok: boolean }>("POST", `/api/${space}/logout`);
  },
  listImports(filters?: { status?: ImportStatus; channel?: SongRequestChannel }): Promise<
    ImportJob[]
  > {
    const params = new URLSearchParams({ limit: "30" });
    if (filters?.status) {
      params.set("status", filters.status);
    }
    if (filters?.channel) {
      params.set("channel", filters.channel);
    }
    return request<ImportJob[]>("GET", `/api/admin/imports?${params.toString()}`);
  },
  createImport(payload: ImportRequest): Promise<ImportJob> {
    return request<ImportJob>("POST", "/api/admin/imports", {
      channel: "admin",
      ...payload,
    });
  },
  createImportBatch(items: ImportRequest[]): Promise<ImportJob[]> {
    return request<ImportJob[]>("POST", "/api/admin/imports/batch", { items });
  },
  retryImport(id: number): Promise<ImportJob> {
    return request<ImportJob>("POST", `/api/admin/imports/${id}/retry`);
  },
  blockImport(id: number): Promise<ImportJob> {
    return request<ImportJob>("POST", `/api/admin/imports/${id}/block`);
  },
  unblockImport(id: number): Promise<ImportJob> {
    return request<ImportJob>("POST", `/api/admin/imports/${id}/unblock`);
  },
  deleteImport(id: number): Promise<void> {
    return request<void>("DELETE", `/api/admin/imports/${id}`);
  },
  listAgents(): Promise<LocalAgent[]> {
    return request<LocalAgent[]>("GET", "/api/admin/local-agents");
  },
  listAdminTracks(): Promise<AdminTrack[]> {
    return request<AdminTrack[]>("GET", "/api/admin/library");
  },
  updateTrack(trackId: number, payload: AdminTrackUpdate): Promise<AdminTrack> {
    return request<AdminTrack>("PUT", `/api/admin/library/tracks/${trackId}`, payload);
  },
  deleteTrack(trackId: number): Promise<void> {
    return request<void>("DELETE", `/api/admin/library/tracks/${trackId}`);
  },
  replaceTrack(trackId: number, file: File): Promise<AdminTrack> {
    return requestFile<AdminTrack>(
      "POST",
      `/api/admin/library/tracks/${trackId}/replace`,
      file,
      "bundle",
    );
  },
  getLyricsContent(trackId: number): Promise<{ content: string }> {
    return request<{ content: string }>("GET", `/api/admin/library/tracks/${trackId}/lyrics`);
  },
  updateLyricsContent(trackId: number, content: string): Promise<AdminTrack> {
    return request<AdminTrack>("PUT", `/api/admin/library/tracks/${trackId}/lyrics`, { content });
  },
  getTrack(trackId: number): Promise<TrackSummary> {
    return request<TrackSummary>("GET", `/api/library/tracks/${trackId}`);
  },
  getLyrics(trackId: number): Promise<LyricsResponse> {
    return request<LyricsResponse>("GET", `/api/library/tracks/${trackId}/lyrics`);
  },
  searchTracks(query: string): Promise<TrackSummary[]> {
    // Limite maximale de la route : toute la liste doit pouvoir défiler.
    const params = new URLSearchParams({ q: query, limit: "200" });
    return request<TrackSummary[]>("GET", `/api/library/tracks?${params.toString()}`);
  },
  mostPlayed(): Promise<TrackSummary[]> {
    return request<TrackSummary[]>("GET", "/api/library/most-played?limit=20");
  },
  searchLyrics(query: string): Promise<TrackSummary[]> {
    const params = new URLSearchParams({ q: query, limit: "20" });
    return request<TrackSummary[]>("GET", `/api/library/lyrics-search?${params.toString()}`);
  },
  createRemoteRequest(artist: string, title: string): Promise<ClientRequest> {
    return request<ClientRequest>("POST", "/api/remote/requests", { artist, title });
  },
  setLyricsOffset(trackId: number, offsetMs: number): Promise<TrackSummary> {
    return request<TrackSummary>("PUT", `/api/library/tracks/${trackId}/lyrics-offset`, {
      offset_ms: offsetMs,
    });
  },
  getSettings(): Promise<AdminSettings> {
    return request<AdminSettings>("GET", "/api/admin/settings");
  },
  updateSettings(payload: AdminSettingsUpdate): Promise<AdminSettings> {
    return request<AdminSettings>("PUT", "/api/admin/settings", payload);
  },
  getEvening(): Promise<EveningState> {
    return request<EveningState>("GET", "/api/remote/evening");
  },
  openEvening(endTime: string | null): Promise<EveningState> {
    return request<EveningState>("POST", "/api/remote/evening/open", {
      end_time: endTime,
    });
  },
  closeEvening(): Promise<EveningState> {
    return request<EveningState>("POST", "/api/remote/evening/close");
  },
  setEveningEndTime(endTime: string | null): Promise<EveningState> {
    return request<EveningState>("PUT", "/api/remote/evening/end-time", {
      end_time: endTime,
    });
  },
  setStopAfterCurrent(enabled: boolean): Promise<EveningState> {
    return request<EveningState>("POST", "/api/remote/evening/stop-after-current", {
      enabled,
    });
  },
  getSingers(): Promise<SingerSummary[]> {
    return request<SingerSummary[]>("GET", "/api/remote/singers");
  },
  getQueue(): Promise<QueueEntry[]> {
    return request<QueueEntry[]>("GET", "/api/remote/queue");
  },
  addToQueue(trackId: number, singerName: string): Promise<QueueEntry> {
    return request<QueueEntry>("POST", "/api/remote/queue", {
      track_id: trackId,
      singer_name: singerName,
    });
  },
  removeQueueEntry(entryId: number): Promise<void> {
    return request<void>("DELETE", `/api/remote/queue/${entryId}`);
  },
  holdQueueEntry(entryId: number): Promise<QueueEntry> {
    return request<QueueEntry>("POST", `/api/remote/queue/${entryId}/hold`);
  },
  resumeQueueEntry(entryId: number): Promise<QueueEntry> {
    return request<QueueEntry>("POST", `/api/remote/queue/${entryId}/resume`);
  },
  postponeQueueEntry(entryId: number): Promise<QueueEntry> {
    return request<QueueEntry>("POST", `/api/remote/queue/${entryId}/postpone`);
  },
  reportQueueEntry(entryId: number): Promise<void> {
    return request<void>("POST", `/api/remote/queue/${entryId}/report`);
  },
  reorderQueue(expectedIds: number[], pins: QueuePin[]): Promise<QueueEntry[]> {
    return request<QueueEntry[]>("PUT", "/api/remote/queue/order", {
      expected_ids: expectedIds,
      pins,
    });
  },
  advanceQueue(payload?: AdvancePayload): Promise<AdvanceResult> {
    return request<AdvanceResult>("POST", "/api/remote/queue/advance", payload);
  },
  waitCurrent(expectedEntryId: number): Promise<AdvanceResult> {
    return request<AdvanceResult>("POST", "/api/remote/queue/wait", {
      expected_entry_id: expectedEntryId,
    });
  },
  getCurrentEntry(): Promise<QueueEntry | null> {
    return request<QueueEntry | null>("GET", "/api/remote/queue/current");
  },
  changeEntrySinger(entryId: number, singerName: string): Promise<QueueEntry> {
    return request<QueueEntry>("PUT", `/api/remote/queue/${entryId}/singer`, {
      singer_name: singerName,
    });
  },
  autoSortQueue(): Promise<AutoSortResult> {
    return request<AutoSortResult>("POST", "/api/remote/queue/auto-sort");
  },
  undoAutoSort(pins: QueuePin[]): Promise<QueueEntry[]> {
    return request<QueueEntry[]>("POST", "/api/remote/queue/auto-sort/undo", { pins });
  },
  getNextUp(): Promise<NextUp | null> {
    return request<NextUp | null>("GET", "/api/remote/queue/next");
  },
  listAnnouncements(): Promise<Announcement[]> {
    return request<Announcement[]>("GET", "/api/admin/announcements");
  },
  createAnnouncement(payload: AnnouncementCreate): Promise<Announcement> {
    return request<Announcement>("POST", "/api/admin/announcements", payload);
  },
  updateAnnouncement(id: number, payload: AnnouncementUpdate): Promise<Announcement> {
    return request<Announcement>("PUT", `/api/admin/announcements/${id}`, payload);
  },
  deleteAnnouncement(id: number): Promise<void> {
    return request<void>("DELETE", `/api/admin/announcements/${id}`);
  },
  getDisplaySettings(): Promise<DisplaySettings> {
    return request<DisplaySettings>("GET", "/api/remote/display-settings");
  },
  getActiveAnnouncements(): Promise<AnnouncementPublic[]> {
    return request<AnnouncementPublic[]>("GET", "/api/remote/announcements");
  },
  getClientState(): Promise<ClientState> {
    return request<ClientState>("GET", "/api/client/state");
  },
  joinClient(code: string, name: string): Promise<ClientState> {
    return request<ClientState>("POST", "/api/client/join", { code, name });
  },
  searchClientTracks(query: string): Promise<TrackSummary[]> {
    const params = new URLSearchParams({ q: query, limit: "20" });
    return request<TrackSummary[]>("GET", `/api/client/tracks?${params.toString()}`);
  },
  clientMostPlayed(): Promise<TrackSummary[]> {
    return request<TrackSummary[]>("GET", "/api/client/most-played?limit=20");
  },
  addToClientQueue(trackId: number): Promise<ClientQueueEntry> {
    return request<ClientQueueEntry>("POST", "/api/client/queue", { track_id: trackId });
  },
  createClientRequest(artist: string, title: string): Promise<ClientRequest> {
    return request<ClientRequest>("POST", "/api/client/requests", { artist, title });
  },
  getClientMine(): Promise<ClientMine> {
    return request<ClientMine>("GET", "/api/client/mine");
  },
};
