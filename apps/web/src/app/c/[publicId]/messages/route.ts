import { passToPublicApi } from "@/lib/api";

export const GET = (request: Request) => passToPublicApi(request, "/messages");
export const POST = (request: Request) => passToPublicApi(request, "/messages");
