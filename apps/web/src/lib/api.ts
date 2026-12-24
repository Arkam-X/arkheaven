const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export async function isApiHealthy(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/healthz`, {
      cache: "no-store",
      signal: AbortSignal.timeout(6000),
    });
    return response.ok;
  } catch {
    return false;
  }
}
