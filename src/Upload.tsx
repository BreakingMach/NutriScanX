import * as Dialog from "@radix-ui/react-dialog";
import { Camera, ImagePlus, ScanLine, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import "./widgets.css";

type Mode = "meal" | "label";
interface Props {
  initialMode?: Mode;
  initialFile?: File;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAnalyze: (file: File, mode: Mode) => Promise<void>;
}
const formats = ["image/jpeg", "image/png", "image/webp"];

export default function Upload({
  initialMode,
  open,
  onOpenChange,
  onAnalyze,
  initialFile,
}: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="nl-overlay" />
        <UploadContent
          initialMode={initialMode}
          initialFile={initialFile}
          onOpenChange={onOpenChange}
          onAnalyze={onAnalyze}
        />
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function UploadContent({
  initialMode,
  onOpenChange,
  onAnalyze,
  initialFile,
}: Omit<Props, "open">) {
  const picker = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<Mode>(initialMode ?? "meal");
  const [file, setFile] = useState<File>();
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    if (initialFile) select(initialFile);
  }, [initialFile]);
  useEffect(() => {
    if (!file) {
      setUrl("");
      return;
    }
    const preview = URL.createObjectURL(file);
    setUrl(preview);
    return () => URL.revokeObjectURL(preview);
  }, [file]);
  function select(candidate?: File) {
    if (!candidate || busy) return;
    const problem = !formats.includes(candidate.type)
      ? "Select a JPEG, PNG or WebP image."
      : candidate.size > 10 * 1024 * 1024
        ? "Select an image up to 10 MB."
        : "";
    setError(problem);
    setFile(problem ? undefined : candidate);
  }
  async function submit() {
    if (!file || busy) return;
    setBusy(true);
    setError("");
    try {
      await onAnalyze(file, mode);
      onOpenChange(false);
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Unable to analyze this photo. Try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog.Content
      className="nl-upload"
      onEscapeKeyDown={(e) => busy && e.preventDefault()}
      onInteractOutside={(e) => busy && e.preventDefault()}
    >
      <Dialog.Title>New analysis</Dialog.Title>
      <Dialog.Close
        className="nl-close"
        aria-label="Close upload"
        disabled={busy}
      >
        <X size={20} />
      </Dialog.Close>
      <Dialog.Description>
        {mode === "meal"
          ? "Include the full meal in a clear, well-lit photo."
          : "Include the nutrition facts and serving size in grams."}
      </Dialog.Description>
      <div className="nl-modes" role="group" aria-label="Photo type">
        {(["meal", "label"] as const).map((m) => (
          <button
            key={m}
            disabled={busy}
            aria-pressed={mode === m}
            onClick={() => {
              setMode(m);
              setError("");
            }}
          >
            {m === "meal" ? "Meal photo" : "Nutrition label"}
          </button>
        ))}
      </div>
      {[picker, camera].map((ref, i) => (
        <input
          ref={ref}
          key={i}
          type="file"
          hidden
          accept={formats.join(",")}
          capture={i ? "environment" : undefined}
          onChange={(e) => {
            select(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      ))}
      <button
        className="nl-drop"
        data-dragging={dragging}
        disabled={busy}
        onClick={() => picker.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          select(e.dataTransfer.files[0]);
        }}
      >
        {url ? (
          <>
            <img
              src={url}
              alt="Selected photo"
              onError={() => {
                setFile(undefined);
                setError("Cannot read this image.");
              }}
            />
            Change photo
          </>
        ) : (
          <>
            <ImagePlus size={30} />
            Drop a photo or browse files
            <small>JPEG, PNG or WebP · Up to 10 MB</small>
          </>
        )}
      </button>
      <button
        className="nl-camera"
        onClick={() => camera.current?.click()}
        disabled={busy}
      >
        <Camera size={17} /> Take a photo
      </button>
      {error && <p role="alert">{error}</p>}
      <small>
        Photos are sent to the configured AI provider. NutriScanX saves results
        only.
      </small>
      <button
        className="nl-submit"
        onClick={submit}
        disabled={!file || busy}
        aria-live="polite"
      >
        <ScanLine size={18} />{" "}
        {busy
          ? "Analyzing photo…"
          : mode === "meal"
            ? "Analyze meal"
            : "Read label"}
      </button>
    </Dialog.Content>
  );
}
