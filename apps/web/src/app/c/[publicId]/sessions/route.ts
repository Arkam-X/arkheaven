import { passToPublicApi } from "@/lib/api";

export async function POST(request: Request, { params }: RouteContext<"/c/[publicId]/sessions">) {
  const { publicId } = await params;
  return passToPublicApi(request, `/bots/${encodeURIComponent(publicId)}/sessions`);
}
