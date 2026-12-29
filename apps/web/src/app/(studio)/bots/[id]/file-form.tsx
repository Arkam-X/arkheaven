"use client";

import { useState } from "react";
import { useSave, type Result } from "@/lib/use-save";
import { uploadFile } from "../../actions";

const MAX_SIZE = 10 * 1024 * 1024;

export function FileForm({ botId }: { botId: string }) {
  const [addedCount, setAddedCount] = useState(0);
  const { submit, saving, error } = useSave(upload, () => setAddedCount((n) => n + 1));

  async function upload(form: FormData): Promise<Result> {
    const file = form.get("file") as File;
    if (file.size > MAX_SIZE) return { error: "This file is larger than 10 MB. Upload a smaller one." };
    return uploadFile(botId, form);
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <label className="block">
        <span className="font-medium">File</span>
        <input
          key={addedCount}
          type="file"
          name="file"
          required
          accept=".pdf,.docx,.txt,.md"
          className="input file:mr-3 file:font-medium"
        />
        <span className="mt-1 block text-neutral-600">
          PDF, Word (.docx) or text, up to 10 MB. We cannot read scans or photos.
        </span>
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button disabled={saving} className="button w-full sm:w-auto">
        {saving ? "Uploading..." : "Upload"}
      </button>
    </form>
  );
}
