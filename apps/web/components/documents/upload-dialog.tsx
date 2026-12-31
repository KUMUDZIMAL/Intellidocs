"use client";

import { useRef, useState } from "react";
import { FileText, Loader2, UploadCloud, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/layout/empty-state";
import { formatBytes, uploadDocument } from "@/lib/documents/client";

const MAX_BYTES = 100 * 1024 * 1024;

type UploadDialogProps = {
  workspaceId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onUploaded: () => void;
};

export function UploadDialog({ workspaceId, open, onOpenChange, onUploaded }: UploadDialogProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [progress, setProgress] = useState<Record<string, number>>({});
  const [uploading, setUploading] = useState(false);

  function addFiles(incoming: FileList | null) {
    if (!incoming) return;
    const accepted: File[] = [];
    for (const file of Array.from(incoming)) {
      if (!file.name.toLowerCase().endsWith(".pdf")) {
        toast.error(`${file.name} is not a PDF`);
        continue;
      }
      if (file.size > MAX_BYTES) {
        toast.error(`${file.name} exceeds 100 MB`);
        continue;
      }
      accepted.push(file);
    }
    setFiles((current) => {
      const seen = new Set(current.map((file) => `${file.name}:${file.size}`));
      return [...current, ...accepted.filter((file) => !seen.has(`${file.name}:${file.size}`))];
    });
  }

  function reset() {
    setFiles([]);
    setProgress({});
    setUploading(false);
  }

  async function startUpload() {
    if (!workspaceId || files.length === 0) return;
    setUploading(true);
    let succeeded = 0;
    for (const file of files) {
      try {
        await uploadDocument(workspaceId, file, (percent) =>
          setProgress((current) => ({ ...current, [file.name]: percent })),
        );
        succeeded += 1;
      } catch (error) {
        toast.error(`${file.name}: ${error instanceof Error ? error.message : "upload failed"}`);
      }
    }
    if (succeeded > 0) {
      toast.success(`${succeeded} document${succeeded === 1 ? "" : "s"} uploaded`);
      onUploaded();
    }
    reset();
    onOpenChange(false);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!uploading) {
          onOpenChange(next);
          if (!next) reset();
        }
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Upload study documents</DialogTitle>
          <DialogDescription>
            Research papers, lecture notes, book chapters, assignments and project reports. Files go
            directly to private storage; max 100 MB per PDF.
          </DialogDescription>
        </DialogHeader>

        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            addFiles(event.dataTransfer.files);
          }}
          disabled={uploading}
          className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed bg-muted/20 px-4 py-10 text-center transition-colors hover:bg-muted/40 disabled:opacity-60"
        >
          <UploadCloud className="size-6 text-muted-foreground" />
          <span className="text-sm font-medium">Drop PDFs here or click to browse</span>
          <span className="text-xs text-muted-foreground">PDF only · up to 100 MB</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          className="hidden"
          onChange={(event) => {
            addFiles(event.target.files);
            event.target.value = "";
          }}
        />

        {files.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No files selected"
            description="Queued files appear here before upload starts."
            className="py-6"
          />
        ) : (
          <ul className="space-y-2">
            {files.map((file) => (
              <li
                key={`${file.name}:${file.size}`}
                className="flex items-center gap-3 rounded-md border p-2"
              >
                <FileText className="size-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">{file.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {formatBytes(file.size)}
                    {progress[file.name] !== undefined ? ` · ${progress[file.name]}%` : ""}
                  </p>
                </div>
                {uploading ? (
                  <Loader2 className="size-4 animate-spin text-muted-foreground" />
                ) : (
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => setFiles((current) => current.filter((item) => item !== file))}
                    aria-label={`Remove ${file.name}`}
                  >
                    <X className="size-4" />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            disabled={uploading}
            onClick={() => onOpenChange(false)}
          >
            Cancel
          </Button>
          <Button
            type="button"
            disabled={uploading || files.length === 0 || !workspaceId}
            onClick={() => void startUpload()}
          >
            {uploading ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <UploadCloud className="size-4" />
            )}
            Upload {files.length > 0 ? `${files.length} file${files.length === 1 ? "" : "s"}` : ""}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
