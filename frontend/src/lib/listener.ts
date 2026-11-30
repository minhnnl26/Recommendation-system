"use client";

import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import type { Song } from "@/types/catalog";

let auth: SupabaseClient | null = null;

export function listenerAuth(): SupabaseClient | null {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) return null;
  auth ??= createClient(url, key);
  return auth;
}

export type Playlist = { id: string; name: string; song_ids: string[] };
export type Library = { liked_song_ids: string[]; playlists: Playlist[] };
export type Source = "catalog" | "search" | "recommendation" | "playlist";
export type ListenerEvent = {
  song_id: string;
  event_type: "select" | "play" | "pause" | "seek" | "skip" | "complete" | "like";
  position_ms?: number;
  listened_ms?: number;
  duration_ms?: number;
};
export type Recommendation = {
  song: Song;
  score: number;
  reason: "session_artist" | "liked_artist" | "recent_trend" | "popularity" | "catalog";
};

export function listenerSession(userId: string): string {
  const key = `music-listener-session:${userId}`;
  const previous = sessionStorage.getItem(key);
  if (previous) return previous;
  const id = crypto.randomUUID();
  sessionStorage.setItem(key, id);
  return id;
}

export async function listenerRequest<T>(
  token: string,
  path: string,
  options: { method?: string; body?: object; signal?: AbortSignal; keepalive?: boolean } = {},
): Promise<T> {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");
  if (!base) throw new Error("Ứng dụng chưa kết nối API.");
  const response = await fetch(`${base}/api/v1/listener${path}`, {
    method: options.method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(options.body ? { "Content-Type": "application/json" } : {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
    keepalive: options.keepalive,
  });
  if (!response.ok) {
    throw new Error(response.status === 401 ? "Phiên đăng nhập đã hết hạn." : `Không thể hoàn tất thao tác (${response.status}).`);
  }
  return response.status === 204 ? undefined as T : await response.json() as T;
}
