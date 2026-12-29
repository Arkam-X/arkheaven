import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import { ApiError, callApi, type Bot } from "./api";
import { createClient } from "./supabase/server";

/** The logged-in owner's API token. It stays on the server. */
export async function getToken(): Promise<string> {
  const supabase = await createClient();
  const { data } = await supabase.auth.getSession();
  if (!data.session) redirect("/login");
  return data.session.access_token;
}

export async function apiGet<T>(path: string): Promise<T> {
  return callApi<T>(await getToken(), path);
}

export const getBot = cache((id: string) => apiGetOrNotFound<Bot>(`/v1/bots/${id}`));

/** Shows the "not found" page if the thing does not exist. */
export async function apiGetOrNotFound<T>(path: string): Promise<T> {
  try {
    return await apiGet<T>(path);
  } catch (error) {
    // 422 means the address does not contain a valid ID.
    if (error instanceof ApiError && [404, 422].includes(error.status)) notFound();
    throw error;
  }
}
