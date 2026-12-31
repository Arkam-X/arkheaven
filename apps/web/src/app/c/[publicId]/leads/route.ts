import { passToPublicApi } from "@/lib/api";

export const POST = (request: Request) => passToPublicApi(request, "/leads");
