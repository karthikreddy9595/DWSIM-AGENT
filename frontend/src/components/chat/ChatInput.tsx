"use client";

import { useState, useRef, useEffect, KeyboardEvent, ChangeEvent } from "react";
import { cn } from "@/lib/utils";
import { Send, Square, Loader2, Paperclip, X, File } from "lucide-react";
import { filesApi } from "@/lib/api";

interface UploadedFile {
  file_id: string;
  filename: string;
  uploading?: boolean;
  error?: string;
}

interface ChatInputProps {
  onSend: (message: string, fileIds?: string[]) => void;
  onCancel: () => void;
  isLoading: boolean;
  disabled?: boolean;
  placeholder?: string;
}

export function ChatInput({
  onSend,
  onCancel,
  isLoading,
  disabled,
  placeholder = "Ask me to create a simulation, analyze results, or answer questions...",
}: ChatInputProps) {
  const [message, setMessage] = useState("");
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Auto-resize textarea
  useEffect(() => {
    const textarea = textareaRef.current;
    if (textarea) {
      textarea.style.height = "auto";
      textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
    }
  }, [message]);

  const handleFileSelect = async (e: ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    for (const file of Array.from(files)) {
      // Check file extension
      const ext = file.name.split(".").pop()?.toLowerCase();
      if (!["dwxmz", "dwxml", "dwsim"].includes(ext || "")) {
        setUploadedFiles((prev) => [
          ...prev,
          { file_id: "", filename: file.name, error: "Invalid file type" },
        ]);
        continue;
      }

      // Add file with uploading state
      const tempId = `temp_${Date.now()}`;
      setUploadedFiles((prev) => [
        ...prev,
        { file_id: tempId, filename: file.name, uploading: true },
      ]);

      try {
        const result = await filesApi.upload(file);
        setUploadedFiles((prev) =>
          prev.map((f) =>
            f.file_id === tempId
              ? { file_id: result.file_id, filename: result.filename }
              : f
          )
        );
      } catch (err) {
        setUploadedFiles((prev) =>
          prev.map((f) =>
            f.file_id === tempId
              ? { ...f, uploading: false, error: "Upload failed" }
              : f
          )
        );
      }
    }

    // Reset input
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const removeFile = (fileId: string) => {
    setUploadedFiles((prev) => prev.filter((f) => f.file_id !== fileId));
  };

  const handleSubmit = () => {
    const trimmed = message.trim();
    const validFileIds = uploadedFiles
      .filter((f) => !f.uploading && !f.error)
      .map((f) => f.file_id);

    if ((trimmed || validFileIds.length > 0) && !isLoading && !disabled) {
      onSend(trimmed, validFileIds.length > 0 ? validFileIds : undefined);
      setMessage("");
      setUploadedFiles([]);
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Submit on Enter (without Shift)
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="border-t bg-background p-4">
      <div className="mx-auto max-w-3xl">
        {/* Uploaded files display */}
        {uploadedFiles.length > 0 && (
          <div className="mb-2 flex flex-wrap gap-2">
            {uploadedFiles.map((file) => (
              <div
                key={file.file_id}
                className={cn(
                  "flex items-center gap-2 rounded-md border px-2 py-1 text-xs",
                  file.error
                    ? "border-destructive/50 bg-destructive/10 text-destructive"
                    : file.uploading
                    ? "border-muted bg-muted/50"
                    : "border-primary/50 bg-primary/10"
                )}
              >
                {file.uploading ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <File className="h-3 w-3" />
                )}
                <span className="max-w-[150px] truncate">{file.filename}</span>
                {file.error && <span className="text-destructive">{file.error}</span>}
                <button
                  onClick={() => removeFile(file.file_id)}
                  className="ml-1 rounded-full p-0.5 hover:bg-muted"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        <div
          className={cn(
            "flex items-end gap-2 rounded-lg border bg-muted/30 p-2",
            disabled && "opacity-50"
          )}
        >
          {/* File upload button */}
          <input
            ref={fileInputRef}
            type="file"
            accept=".dwxmz,.dwxml,.dwsim"
            onChange={handleFileSelect}
            className="hidden"
            multiple
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled || isLoading}
            className="flex h-9 w-9 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground transition-colors disabled:opacity-50"
            title="Upload simulation file"
          >
            <Paperclip className="h-4 w-4" />
          </button>

          <textarea
            ref={textareaRef}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            disabled={disabled || isLoading}
            rows={1}
            className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
          />

          {isLoading ? (
            <button
              onClick={onCancel}
              className="flex h-9 w-9 items-center justify-center rounded-md bg-destructive text-destructive-foreground hover:bg-destructive/90"
              title="Cancel"
            >
              <Square className="h-4 w-4" />
            </button>
          ) : (
            <button
              onClick={handleSubmit}
              disabled={(!message.trim() && uploadedFiles.filter(f => !f.uploading && !f.error).length === 0) || disabled}
              className={cn(
                "flex h-9 w-9 items-center justify-center rounded-md transition-colors",
                (message.trim() || uploadedFiles.filter(f => !f.uploading && !f.error).length > 0) && !disabled
                  ? "bg-primary text-primary-foreground hover:bg-primary/90"
                  : "bg-muted text-muted-foreground"
              )}
              title="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Helper text */}
        <p className="mt-2 text-center text-xs text-muted-foreground">
          Press Enter to send, Shift+Enter for new line. Attach .dwxmz, .dwxml, or .dwsim files.
        </p>
      </div>
    </div>
  );
}
