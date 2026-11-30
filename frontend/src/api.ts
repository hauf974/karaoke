export type Space = "admin" | "remote";

export interface Me {
  user: string;
  role: Space;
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
  login(space: Space, username: string, password: string): Promise<Me> {
    return request<Me>("POST", `/api/${space}/login`, { username, password });
  },
  logout(space: Space): Promise<{ ok: boolean }> {
    return request<{ ok: boolean }>("POST", `/api/${space}/logout`);
  },
};
