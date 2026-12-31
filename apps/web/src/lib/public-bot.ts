import { ApiError, callApi, type PublicBot } from "./api";

/** What anyone may know about a published bot. Fails with 404 or, if unpublished, 403. */
export const fetchPublicBot = (publicId: string) =>
  callApi<PublicBot>(null, `/public/v1/bots/${encodeURIComponent(publicId)}`);

export const isMissing = (error: unknown) => error instanceof ApiError && error.status === 404;
export const isNotLive = (error: unknown) => error instanceof ApiError && error.status === 403;
