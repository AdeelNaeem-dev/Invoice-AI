"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Fetch a path, and keep polling while `pollWhile` says the data is still changing. */
export function useApi<T>(path: string, pollWhile?: (data: T) => boolean) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    let stale = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const result = await api<T>(path);
        if (stale) return;
        setData(result);
        setError(null);
        if (pollWhile?.(result)) timer = setTimeout(load, 1500);
      } catch (e) {
        if (!stale) setError((e as Error).message);
      }
    };
    load();
    return () => {
      stale = true;
      clearTimeout(timer);
    };
    // pollWhile is a pure predicate; re-running on its identity would loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, version]);

  return { data, error, reload, setData };
}
