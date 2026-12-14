// 핀 아래 주소: 지도가 멈추고 잠시 뒤 /reverse를 부른다. 앞 요청은 취소한다.
import { useEffect, useState } from "react";
import { api, type LatLon, type ReverseBody } from "./api";

export type ReverseState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "done"; body: ReverseBody }
  | { kind: "error"; message: string };

const DEBOUNCE_MS = 250;

export function useReverse(center: LatLon, accuracy: number, active: boolean, moving: boolean): ReverseState {
  const [st, setSt] = useState<ReverseState>({ kind: "idle" });
  useEffect(() => {
    if (!active || moving) return;
    const ctl = new AbortController();
    setSt({ kind: "loading" });
    const t = setTimeout(() => {
      api.reverse(center, accuracy, ctl.signal)
        .then((body) => setSt({ kind: "done", body }))
        .catch((e: Error) => { if (e.name !== "AbortError") setSt({ kind: "error", message: e.message }); });
    }, DEBOUNCE_MS);
    return () => { clearTimeout(t); ctl.abort(); };
  }, [center.lat, center.lon, accuracy, active, moving]);
  return st;
}
