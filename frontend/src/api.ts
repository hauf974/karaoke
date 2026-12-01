export type Space = "admin" | "remote";

export interface Me {
  role: Space;
}

export type ImportStatus = "pending" | "running" | "done" | "error" | "lyrics_missing";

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

export interface LyricsLine {
  time: number;
  text: string;
}

export interface LyricsResponse {
  lines: LyricsLine[];
  offset_ms: number;
}

async function request<T>(
  method: "GET" | "POST",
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
    const detail = await response.text();
    throw new ApiError(response.status, detail || response.statusText);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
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
  listImports(): Promise<ImportJob[]> {
    return request<ImportJob[]>("GET", "/api/admin/imports?limit=30");
  },
  createImport(payload: ImportRequest): Promise<ImportJob> {
    return request<ImportJob>("POST", "/api/admin/imports", {
      channel: "admin",
      ...payload,
    });
  },
  listAgents(): Promise<LocalAgent[]> {
    return request<LocalAgent[]>("GET", "/api/admin/local-agents");
  },
  getTrack(trackId: number): Promise<TrackSummary> {
    return request<TrackSummary>("GET", `/api/library/tracks/${trackId}`);
  },
  getLyrics(trackId: number): Promise<LyricsResponse> {
    return request<LyricsResponse>("GET", `/api/library/tracks/${trackId}/lyrics`);
  },
};
