"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";
import { ApiError, callApi, type Bot } from "@/lib/api";
import { getToken } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";
import type { Result } from "@/lib/use-save";

/** Calls the API and updates the page. Returns the API's message if it refuses. */
async function save(method: string, path: string, body?: unknown, seconds?: number): Promise<Result> {
  try {
    await callApi(await getToken(), path, { method, body, seconds });
  } catch (error) {
    return { error: messageFor(error) };
  }
  refresh();
  return {};
}

function messageFor(error: unknown): string {
  if (!(error instanceof ApiError)) throw error;
  // The API describes these for developers, not for owners.
  return error.status === 422 ? "Please check what you typed and try again." : error.message;
}

export async function createBot(form: FormData): Promise<Result> {
  const body = { name: form.get("name"), template: form.get("template") };
  let bot: Bot;
  try {
    bot = await callApi<Bot>(await getToken(), "/v1/bots", { method: "POST", body });
  } catch (error) {
    return { error: messageFor(error) };
  }
  redirect(`/bots/${bot.id}`);
}

export async function saveBehaviour(botId: string, form: FormData): Promise<Result> {
  const languages = form.getAll("languages");
  if (!languages.length) return { error: "Choose at least one language." };
  const model = String(form.get("model"));
  return save("PATCH", `/v1/bots/${botId}`, {
    name: form.get("name"),
    welcome_message: form.get("welcome_message"),
    tone: form.get("tone"),
    colour: form.get("colour"),
    instructions: form.get("instructions"),
    languages,
    model: model ? JSON.parse(model) : null,
  });
}

export async function saveWebsites(botId: string, form: FormData): Promise<Result> {
  const allowed_domains = String(form.get("websites")).split(/[\s,]+/).filter(Boolean);
  const result = await save("PATCH", `/v1/bots/${botId}`, { allowed_domains });
  return result.error ? { error: "Write each website like www.example.com, up to 20." } : result;
}

export async function publishBot(id: string): Promise<Result> {
  return save("POST", `/v1/bots/${id}/publish`);
}

export async function rollBackBot(id: string, number: number): Promise<Result> {
  return save("POST", `/v1/bots/${id}/rollback`, { number });
}

export async function unpublishBot(id: string): Promise<Result> {
  return save("POST", `/v1/bots/${id}/unpublish`);
}

export async function addDocument(botId: string, form: FormData): Promise<Result> {
  return save("POST", `/v1/bots/${botId}/documents`, {
    source_type: form.get("source_type"),
    title: form.get("title"),
    content: form.get("content"),
  });
}

export async function updateDocument(
  botId: string,
  documentId: string,
  form: FormData,
): Promise<Result> {
  const body = { title: form.get("title"), content: form.get("content") };
  const result = await save("PUT", `/v1/documents/${documentId}`, body);
  if (result.error) return result;
  redirect(`/bots/${botId}`);
}

export async function uploadFile(botId: string, form: FormData): Promise<Result> {
  const file = form.get("file") as File;
  const path = `/v1/bots/${botId}/files?name=${encodeURIComponent(file.name)}`;
  return save("POST", path, file, 60);
}

export async function startImport(botId: string, form: FormData): Promise<Result> {
  return save("POST", `/v1/bots/${botId}/imports`, { url: form.get("url") });
}

export async function dismissImport(id: string): Promise<Result> {
  return save("DELETE", `/v1/imports/${id}`);
}

export async function addPages(importId: string, urls: string[]): Promise<Result> {
  return save("POST", `/v1/imports/${importId}/documents`, { urls });
}

export async function deleteAllPages(botId: string): Promise<Result> {
  return save("DELETE", `/v1/bots/${botId}/pages`);
}

export async function retryDocument(id: string): Promise<Result> {
  return save("POST", `/v1/documents/${id}/retry`);
}

export async function deleteDocument(id: string): Promise<Result> {
  return save("DELETE", `/v1/documents/${id}`);
}

export async function saveKey(form: FormData): Promise<Result> {
  // The API tries the key with the provider first, which can take a while.
  const body = { provider: form.get("provider"), key: String(form.get("key")).trim() };
  return save("POST", "/v1/credentials", body, 70);
}

export async function deleteKey(id: string): Promise<Result> {
  return save("DELETE", `/v1/credentials/${id}`);
}

export async function logOut() {
  const supabase = await createClient();
  await supabase.auth.signOut({ scope: "local" });
  redirect("/login");
}
