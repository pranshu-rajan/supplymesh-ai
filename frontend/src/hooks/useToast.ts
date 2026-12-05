import { createContext, useContext } from "react";

export interface ToastContextValue {
  notify: (message: string, tone?: "success" | "error" | "info") => void;
}

export const ToastContext = createContext<ToastContextValue | undefined>(undefined);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    return { notify: () => undefined };
  }
  return ctx;
}
