// 택시 호출 데모 (localhost 전용). 우리 API만 부른다: /reverse, /geocode, /address, /app-config.
// 화면 글자에는 좌표를 쓰지 않는다(주소·이름표·거리만). 좌표는 지도 위 점으로만 보인다.
"use strict";

const START = [37.5665, 126.9780];        // 처음 지도 가운데(서울시청 부근, 공개된 일반 위치)
const START_ZOOM = 17;
const DEBOUNCE_MS = 300;                  // 지도가 멈추고 이만큼 뒤에 역지오코딩
const SHOW_CANDIDATES = 5;                // 후보 목록에 보여 줄 수

const FLAG_TEXT = {
  TYPO: "오타를 고쳐 읽었어요", ADMIN_DONG: "행정동을 법정동으로 읽었어요", RANGE: "지번 범위의 첫 번호로 읽었어요",
  BRAND: "아파트 브랜드 이름으로 읽었어요", MISSING_RO: "'로·길'이 빠진 것으로 읽었어요", OLD_REGION: "옛 지역 이름으로 읽었어요",
  UNDERGROUND: "지하 주소로 읽었어요", DETAIL_IGNORED: "동·층·호는 빼고 찾았어요",
};

const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
};
const meters = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1)}km` : `${Math.round(m)}m`);

// ---------------------------------------------------------------- 상태
const state = {
  step: "origin",          // origin → dest → summary
  origin: null,            // {mgmt_no, label, road_addr, pickup: LatLng|null}
  dest: null,              // {label, road_addr, point: LatLng}
  skipNextReverse: false,  // 코드가 지도를 옮길 때(검색·후보 선택) 핀 역지오코딩을 한 번 건너뛴다
  accuracy: 0,             // 현재 위치로 왔을 때의 정확도(m). 손으로 지도를 옮기면 0
  pending: null,           // 진행 중인 /reverse 요청(AbortController)
};

// ---------------------------------------------------------------- 지도
const map = L.map("map", { minZoom: 6, maxZoom: 19, zoomControl: true }).setView(START, START_ZOOM);
map.attributionControl.setPrefix(false);
let accCircle = null, pickupMarker = null, destMarker = null;

async function setupTiles() {
  const cfg = await (await fetch("/app-config")).json();
  if (!cfg.vworld_key) {
    map.attributionControl.addAttribution("배경지도 없음: .env에 VWORLD_API_KEY가 없습니다");
    return;
  }
  // 브이월드 WMTS(배경지도 Base, 확대 6~19). 약관상 브이월드 지도로 만든 것임을 표기한다.
  L.tileLayer(`https://api.vworld.kr/req/wmts/1.0.0/${cfg.vworld_key}/Base/{z}/{y}/{x}.png`, {
    minZoom: 6, maxZoom: 19,
    attribution: "배경지도 © 브이월드(국토교통부) | 주소: 행정안전부 주소DB·도로명주소 전자지도",
  }).addTo(map);
}

function moveQuietly(latlng, zoom) {
  // 코드가 지도를 옮길 때: 핀 역지오코딩을 건너뛴다. 이미 그 자리라 moveend가 안 오면 표시를 바로 지운다.
  state.skipNextReverse = true;
  map.setView(latlng, zoom);
  setTimeout(() => { state.skipNextReverse = false; }, 800);
}

function placePin() {
  // 고정 핀의 끝(아래 꼭짓점)이 지도 가운데에 오게
  const r = $("#map").getBoundingClientRect();
  const pin = $("#pin");
  pin.style.left = `${r.left + r.width / 2}px`;
  pin.style.top = `${r.top + r.height / 2 - 30}px`;
  $("#locate").style.top = `${r.top + 12}px`;
}

// ---------------------------------------------------------------- 카드
function setCard(...kids) { $("#card").replaceChildren(...kids.filter((k) => k != null)); }

function setStep(step) {
  state.step = step;
  document.querySelectorAll("#steps span").forEach((s) => {
    const order = ["origin", "dest", "summary"];
    s.className = s.dataset.step === step ? "on" : order.indexOf(s.dataset.step) < order.indexOf(step) ? "done" : "";
  });
  $("#q").placeholder = step === "dest" ? "도착지 주소·건물명 검색" : "출발지 주소·건물명 검색";
  $("#pin").classList.toggle("hidden", step !== "origin");
}

function precisionBadge(level, dist) {
  if (level === "BUILDING_INSIDE") return el("span", { class: "badge inside" }, "건물 안");
  if (level === "BUILDING_NEAREST") return el("span", { class: "badge near" }, `건물에서 ${meters(dist)}`);
  if (level === "PARCEL") return el("span", { class: "badge near" }, "건물 없는 땅");
  return null;
}

// ---------------------------------------------------------------- S1·S2: 출발지 (역지오코딩)
async function reverseHere(accuracy = 0) {
  if (state.step !== "origin") return;
  state.pending?.abort();
  const ctl = new AbortController(); state.pending = ctl;
  const c = map.getCenter();
  const params = new URLSearchParams({ lat: c.lat.toFixed(7), lon: c.lng.toFixed(7) });
  if (accuracy > 0) params.set("accuracy_m", Math.min(accuracy, 100));
  setCard(el("p", { class: "muted" }, "주소를 찾는 중…"));
  let body;
  try {
    const r = await fetch(`/reverse?${params}`, { signal: ctl.signal });
    body = await r.json();
    if (!r.ok) throw new Error(body.detail ? "범위 밖의 위치" : `HTTP ${r.status}`);
  } catch (e) {
    if (e.name !== "AbortError") setCard(el("p", { class: "note" }, `찾지 못했어요 (${e.message})`));
    return;
  }
  showReverse(body, accuracy);
}

function showReverse(b, accuracy) {
  if (b.status === "not_found") {
    setCard(el("h2", {}, "여기는 부를 수 없어요"), el("p", { class: "muted" }, b.reason || ""));
    return;
  }
  if (b.status === "ambiguous") return showCandidates(b, accuracy);
  const r = b.result;
  if (b.level === "PARCEL") {
    setCard(el("h2", {}, r.label), el("p", {}, precisionBadge("PARCEL")),
            el("p", { class: "muted" }, "주변 300m 안에 건물이 없어 지번으로 알려 드려요. 핀을 길가로 옮겨 주세요."));
    return;
  }
  setCard(
    el("h2", {}, `${r.label}에서 탈게요`),
    el("p", {}, precisionBadge(b.level, r.dist_m), r.road_addr),
    r.retired ? el("p", { class: "note" }, "폐지된 주소예요") : null,
    accuracy > 0 ? el("p", { class: "muted" }, `현재 위치 정확도 ${meters(accuracy)} 안에 이 주소 하나뿐이에요`) : null,
    el("div", { class: "actions" },
       el("button", { class: "primary", onclick: () => confirmOrigin(r) }, "여기서 탈게요")),
  );
}

function showCandidates(b, accuracy) {
  const s = b.suggestion;
  const pick = (c) => chooseCandidate(c);
  setCard(
    el("h2", {}, "이 중 어디인가요?"),
    el("p", { class: "muted" },
       `현재 위치가 정확하지 않아요(정확도 ${meters(accuracy)}). 주변 주소 ${b.candidate_count}곳 중 하나를 고르거나 핀을 옮겨 주세요.`),
    el("ul", { class: "cands" },
       b.candidates.slice(0, SHOW_CANDIDATES).map((c, i) =>
         el("li", { tabindex: "0", class: c.mgmt_no === s.mgmt_no ? "top" : "", onclick: () => pick(c),
                    onkeydown: (e) => e.key === "Enter" && pick(c) },
            el("strong", {}, c.label), i === 0 ? el("span", { class: "badge inside" }, "추천") : null,
            el("div", { class: "muted" }, `${c.road_addr} · ${c.dist_m === 0 ? "점이 건물 안" : `${meters(c.dist_m)}`}`)))),
    el("div", { class: "actions" },
       el("button", { onclick: () => { clearAccuracy(); reverseHere(0); } }, "핀으로 직접 고를게요")),
  );
}

async function chooseCandidate(c) {
  // 후보를 고르면 그 주소의 대표점으로 지도를 옮기고(역지오코딩은 건너뜀) 출발지 확정 화면으로
  const a = await (await fetch(`/address/${c.mgmt_no}`)).json();
  clearAccuracy();
  if (a.result?.center) moveQuietly([a.result.center.lat, a.result.center.lon], 18);
  setCard(el("h2", {}, `${c.label}에서 탈게요`), el("p", {}, c.road_addr),
          el("div", { class: "actions" },
             el("button", { class: "primary", onclick: () => confirmOrigin(c) }, "여기서 탈게요"),
             el("button", { onclick: () => reverseHere(0) }, "다시 고를게요")));
}

function clearAccuracy() {
  state.accuracy = 0;
  if (accCircle) { map.removeLayer(accCircle); accCircle = null; }
}

function locatedAt(lat, lon, acc) {
  // S2: 현재 위치(또는 가짜 위치)로 지도를 옮기고 정확도를 넘겨 역지오코딩
  setStep("origin");
  moveQuietly([lat, lon], 18);
  clearAccuracy();
  state.accuracy = acc;
  accCircle = L.circle([lat, lon], { radius: acc, color: "#f5b800", weight: 1, fillOpacity: .12 }).addTo(map);
  reverseHere(acc);
}

$("#locate").addEventListener("click", () => {
  if (!navigator.geolocation) return setCard(el("p", { class: "note" }, "이 브라우저는 위치를 지원하지 않아요"));
  setCard(el("p", { class: "muted" }, "현재 위치를 찾는 중…"));
  navigator.geolocation.getCurrentPosition(
    (p) => locatedAt(p.coords.latitude, p.coords.longitude, p.coords.accuracy),
    (e) => setCard(el("p", { class: "note" }, `현재 위치를 못 받았어요 (${e.message}). 개발용 가짜 위치를 써 보세요.`)),
    { enableHighAccuracy: true, timeout: 10000 });
});

$("#fakeform").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const lat = parseFloat(f.get("lat")), lon = parseFloat(f.get("lon")), acc = parseFloat(f.get("acc"));
  if ([lat, lon, acc].some(Number.isNaN)) return;
  locatedAt(lat, lon, Math.max(acc, 0));
});

// ---------------------------------------------------------------- S3: 승차 지점
async function confirmOrigin(r) {
  const a = await (await fetch(`/address/${r.mgmt_no}`)).json();
  const res = a.result || {};
  const p = res.entrance || res.center;
  const pickup = p ? L.latLng(p.lat, p.lon) : null;
  if (pickupMarker) map.removeLayer(pickupMarker);
  if (pickup) {
    pickupMarker = L.marker(pickup, { icon: L.divIcon({ className: "", html: '<span class="pickup-icon">승차</span>' }) }).addTo(map);
  }
  const fromPin = pickup ? map.distance(map.getCenter(), pickup) : null;
  state.origin = { mgmt_no: r.mgmt_no, label: r.label, road_addr: r.road_addr, pickup,
                   pickupKind: res.entrance ? "출입구" : "건물 대표점", fromPin };
  clearAccuracy();
  setStep("dest");
  setCard(
    el("h2", {}, `출발: ${r.label}`),
    el("p", {}, pickup ? `승차 지점은 이 주소의 ${state.origin.pickupKind}예요 (핀에서 ${meters(fromPin)})`
                       : "이 주소는 승차 지점 정보가 없어요"),
    el("p", { class: "muted" }, "이제 위 검색창에 도착지를 입력하세요."),
    el("div", { class: "actions" }, el("button", { onclick: resetAll }, "출발지 다시 고르기")),
  );
  $("#q").value = ""; $("#q").focus();
}

// ---------------------------------------------------------------- S4: 검색 (출발지 단계는 지도 이동, 도착지 단계는 도착지 지정)
$("#search").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim();
  if (!q) return;
  setCard(el("p", { class: "muted" }, "찾는 중…"));
  const b = await (await fetch(`/geocode?${new URLSearchParams({ q })}`)).json();
  const flags = (b.flags || []).map((f) => FLAG_TEXT[f]).filter(Boolean);
  const flagNote = flags.length ? el("p", { class: "note" }, flags.join(" · ")) : null;
  if (b.status === "ok" && b.result?.center) {
    return useGeocoded(b.result, flagNote);
  }
  if (b.status === "ambiguous" && b.candidates?.length) {
    const pick = async (c) => {
      if (!c.mgmt_no) return;
      const a = await (await fetch(`/address/${c.mgmt_no}`)).json();
      useGeocoded(a.result, null);
    };
    setCard(el("h2", {}, "어느 곳인가요?"), flagNote,
            el("p", { class: "muted" }, `‘${q}’로 찾은 곳이 ${b.candidate_count ?? b.candidates.length}곳이에요.`),
            el("ul", { class: "cands" }, b.candidates.slice(0, SHOW_CANDIDATES).map((c) =>
              el("li", { tabindex: "0", onclick: () => pick(c), onkeydown: (e) => e.key === "Enter" && pick(c) },
                 el("strong", {}, c.bldg_nm || c.road_addr || c.lot),
                 el("div", { class: "muted" }, c.road_addr || c.lot || "")))));
    return;
  }
  setCard(el("h2", {}, "찾지 못했어요"), flagNote, el("p", { class: "muted" }, b.reason || "주소를 다시 확인해 주세요."));
});

function useGeocoded(res, flagNote) {
  const center = res.center;
  const name = res.bldg_nm || res.road_addr || res.lot_addr;
  if (state.step === "origin") {
    // 출발지 단계: 핀을 그 주소로 옮기면 역지오코딩이 카드를 채운다(S1과 같은 흐름)
    const before = map.getCenter();
    map.setView([center.lat, center.lon], 18);
    if (map.getCenter().equals(before)) reverseHere(0);   // 이미 그 자리면 moveend가 오지 않는다
    return;
  }
  const point = L.latLng((res.entrance || center).lat, (res.entrance || center).lon);
  if (destMarker) map.removeLayer(destMarker);
  destMarker = L.marker(point, { icon: L.divIcon({ className: "", html: '<span class="dest-icon">도착</span>' }) }).addTo(map);
  state.dest = { label: name, road_addr: res.road_addr || res.lot_addr, point };
  showSummary(flagNote);
}

// ---------------------------------------------------------------- S5: 호출 요약(흉내)
function showSummary(flagNote) {
  setStep("summary");
  const o = state.origin, d = state.dest;
  const dist = o.pickup ? map.distance(o.pickup, d.point) : null;
  const group = L.featureGroup([pickupMarker, destMarker].filter(Boolean));
  if (group.getLayers().length) map.fitBounds(group.getBounds().pad(0.3));
  setCard(
    el("dl", { class: "summary" },
       el("dt", {}, "출발"), el("dd", {}, `${o.label} (${o.pickupKind})`),
       el("dt", {}, "도착"), el("dd", {}, d.label),
       el("dt", {}, "직선거리"), el("dd", {}, dist == null ? "알 수 없음" : meters(dist))),
    flagNote,
    el("div", { class: "actions" },
       el("button", { class: "primary", onclick: () => setCard(
         el("h2", {}, "호출했어요 (흉내)"),
         el("p", {}, `기사님이 ${o.label} ${o.pickupKind}로 가요. 실제 배차는 없습니다.`),
         el("div", { class: "actions" }, el("button", { onclick: resetAll }, "처음으로"))) }, "택시 부르기"),
       el("button", { onclick: () => { state.dest = null; if (destMarker) map.removeLayer(destMarker); setStep("dest");
                                       setCard(el("p", { class: "muted" }, "도착지를 다시 검색하세요.")); } }, "도착지 바꾸기")),
  );
}

function resetAll() {
  state.origin = state.dest = null;
  for (const m of [pickupMarker, destMarker]) if (m) map.removeLayer(m);
  pickupMarker = destMarker = null;
  clearAccuracy();
  setStep("origin");
  reverseHere(0);
}

// ---------------------------------------------------------------- 시작
let timer = null;
map.on("movestart", () => { clearTimeout(timer); });
map.on("moveend", () => {
  clearTimeout(timer);
  if (state.skipNextReverse) { state.skipNextReverse = false; return; }
  if (state.step !== "origin") return;
  clearAccuracy();                         // 손으로 옮기면 핀은 정확하다고 본다
  timer = setTimeout(() => reverseHere(0), DEBOUNCE_MS);
});
window.addEventListener("resize", placePin);
placePin();
setupTiles();
reverseHere(0);
