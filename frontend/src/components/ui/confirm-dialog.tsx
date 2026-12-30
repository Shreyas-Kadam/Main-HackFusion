"use client";

import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/ui/button";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  loading = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      const rv = dialog.returnValue;
      dialog.returnValue = "";
      if (rv === "confirm") {
        onConfirm();
      } else {
        onCancel();
      }
    };

    const handleCancel = (e: Event) => {
      e.preventDefault();
      dialog.returnValue = "cancel";
      dialog.close();
    };

    dialog.addEventListener("close", handleClose);
    dialog.addEventListener("cancel", handleCancel);
    return () => {
      dialog.removeEventListener("close", handleClose);
      dialog.removeEventListener("cancel", handleCancel);
    };
  }, [onConfirm, onCancel]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="m-auto w-full max-w-md rounded-xl border border-border bg-card p-6 text-card-foreground shadow-lg"
    >
      <h1 id={titleId} className="text-lg font-semibold text-foreground">
        {title}
      </h1>
      <p className="mt-2 text-sm text-muted-foreground">{description}</p>
      <form method="dialog" className="mt-6 flex justify-end gap-3">
        <Button
          type="submit"
          value="cancel"
          variant="outline"
          autoFocus
          disabled={loading}
        >
          {cancelLabel}
        </Button>
        <Button
          type="submit"
          value="confirm"
          variant={destructive ? "destructive" : "default"}
          disabled={loading}
        >
          {loading ? "Processing..." : confirmLabel}
        </Button>
      </form>
    </dialog>
  );
}
