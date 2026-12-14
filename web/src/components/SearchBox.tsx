// 검색: 어느 단계에서든 결과를 고르면 핀이 그 자리로 간다(확정은 사용자가 시트에서).
import { useState } from "react";
import { api, FLAG_TEXT, type GeocodeBody, type GeocodeCandidate, type LatLon } from "../api";

type Props = { placeholder: string; onPick: (to: LatLon) => void; onOpenChange: (open: boolean) => void };

type Result =
  | { kind: "loading" }
  | { kind: "list"; items: GeocodeCandidate[]; total: number; notes: string[] }
  | { kind: "message"; text: string; notes: string[] };

const SHOW = 8;

export function SearchBox({ placeholder, onPick, onOpenChange }: Props) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Result | null>(null);

  const close = () => { setRes(null); onOpenChange(false); };
  const show = (r: Result) => { setRes(r); onOpenChange(true); };

  async function search(e: React.FormEvent) {
    e.preventDefault();
    const text = q.trim();
    if (!text) return;
    show({ kind: "loading" });
    let b: GeocodeBody;
    try { b = await api.geocode(text); } catch { return show({ kind: "message", text: "검색하지 못했어요. 서버를 확인해 주세요.", notes: [] }); }
    const notes = (b.flags ?? []).map((f) => FLAG_TEXT[f]).filter(Boolean);
    if (b.status === "ok" && b.result?.center) {
      if (notes.length) show({ kind: "message", text: `‘${b.result.bldg_nm || b.result.road_addr || b.result.lot_addr}’(으)로 옮겼어요`, notes });
      else close();
      onPick(b.result.center);
      return;
    }
    if (b.status === "ambiguous" && b.candidates?.length) {
      return show({ kind: "list", items: b.candidates, total: b.candidate_count ?? b.candidates.length, notes });
    }
    if (b.status === "no_coords") return show({ kind: "message", text: "주소는 찾았지만 위치 정보가 없어요.", notes });
    show({ kind: "message", text: b.reason || "찾지 못했어요. 주소를 다시 확인해 주세요.", notes });
  }

  async function pick(c: GeocodeCandidate) {
    if (!c.mgmt_no) return;
    const a = await api.address(c.mgmt_no);
    close();
    if (a.center) onPick(a.center);
  }

  return (
    <div className="search">
      <form onSubmit={search} role="search">
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder}
               aria-label="주소·건물명 검색" enterKeyHint="search" />
        {res && <button type="button" className="ghost" onClick={close} aria-label="검색 닫기">닫기</button>}
        <button type="submit" className="primary">검색</button>
      </form>
      {res && (
        <div className="search-results" aria-live="polite">
          {res.kind === "loading" && <p className="muted">찾는 중…</p>}
          {res.kind !== "loading" && res.notes.map((n) => <p key={n} className="note">{n}</p>)}
          {res.kind === "message" && <p>{res.text}</p>}
          {res.kind === "list" && (
            <>
              <p className="muted">찾은 곳 {res.total.toLocaleString()}곳{res.total > SHOW ? ` 중 ${SHOW}곳` : ""} · 더 자세히 쓰면 줄어들어요</p>
              <ul className="list">
                {res.items.slice(0, SHOW).map((c, i) => (
                  <li key={c.mgmt_no ?? c.lot ?? i}>
                    <button type="button" className="row" disabled={!c.mgmt_no} onClick={() => pick(c)}>
                      <strong>{c.bldg_nm || c.road_addr || c.lot}</strong>
                      <span className="muted">{c.road_addr || c.lot}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}
