const $ = selector => document.querySelector(selector);
const audioInput = $("#audioFile");
const uploadPanel = $("#uploadPanel");
const processing = $("#processing");
const results = $("#results");
let currentResult;
let showingFindings = false;
let audioUrl = null;
let audioPlayer = null;
let stopAt = null;
let bookmarks = [];

// One local service supports calls, meetings, briefings, and decision-making sessions.
function applyMeetingBranding() {
  document.title = "\uD654\uC131\uC2DC AI \uD1B5\uD654\u00B7\uD68C\uC758\uBE44\uC11C";
  const brand = document.querySelector(".brand strong");
  if (brand) brand.textContent = "AI \uD1B5\uD654\u00B7\uD68C\uC758\uBE44\uC11C";
  const heroTitle = document.querySelector(".hero h1");
  if (heroTitle) heroTitle.innerHTML = "\uD1B5\uD654\u00B7\uD68C\uC758 \uD55C \uBC88\uC73C\uB85C,<br><em>\uAE30\uB85D\uBD80\uD130 \uC758\uC0AC\uACB0\uC815 \uC9C0\uC6D0\uAE4C\uC9C0.</em>";
  const heroCopy = document.querySelector(".hero-copy");
  if (heroCopy) heroCopy.textContent = "\uD1B5\uD654\uB85D\uCDE8, \uD68C\uC758, \uAC04\uB2F4\uD68C \uB4F1\uC758 \uC74C\uC131\uC744 \uB0B4 PC\uC640 \uD589\uC815\uB9DD \uD658\uACBD\uC5D0\uC11C \uBD84\uC11D\uD569\uB2C8\uB2E4.";
  const uploadHeading = document.querySelector(".upload-panel h2");
  if (uploadHeading) uploadHeading.textContent = "\uD1B5\uD654\u00B7\uD68C\uC758 \uB179\uCDE8 \uD30C\uC77C\uC744 \uC62C\uB824 \uC8FC\uC138\uC694";
  const security = document.querySelector(".security-card div");
  if (security) security.innerHTML = "<strong>\uD589\uC815\uB9DD\u00B7\uB0B4 PC \uAE30\uBC18 \uBCF4\uC548 \uBD84\uC11D</strong><br><small>\uC74C\uC131\uACFC \uBD84\uC11D \uACB0\uACFC\uB294 \uC678\uBD80 \uC11C\uBC84\uB85C \uC804\uC1A1\uD558\uC9C0 \uC54A\uC2B5\uB2C8\uB2E4.</small>";
}
applyMeetingBranding();

function setWorkflow(stage) {
  document.querySelectorAll(".workflow .step").forEach((step, index) => {
    step.classList.toggle("current", index + 1 === stage);
    step.classList.toggle("done", index + 1 < stage);
  });
}

function ensureAssistantTools() {
  if ($("#assistantTools")) return;
  const panel = document.createElement("section");
  panel.id = "assistantTools";
  panel.className = "assistant-tools";
  panel.innerHTML = `<div class="assistant-tool-head"><div><small>LOCAL RECORD ASSISTANT</small><h3>\uB179\uCDE8 \uD1B5\uD569 \uAC80\uC0C9\u00B7\uC9C8\uBB38</h3></div><span>\uB0B4 PC \uB179\uCDE8 \uB0B4\uC6A9\uB9CC \uAC80\uC0C9</span></div><div class="assistant-search"><input id="recordQuestion" placeholder="\uC608: CCTV \uC0AC\uC5C5\uACFC \uAD00\uB828\uB41C \uC5B8\uAE09\uC744 \uCC3E\uC544\uC918" /><button id="askRecord">\uAC80\uC0C9\u00B7\uC9C8\uBB38</button></div><div id="answerBox" class="answer-box">\uC9C8\uBB38\uC5B4\uB97C \uC785\uB825\uD558\uBA74 \uB179\uCDE8 \uC804\uBB38\uC758 \uAD00\uB828 \uBC1C\uC5B8\uACFC \uC2DC\uC810\uC744 \uC81C\uC2DC\uD569\uB2C8\uB2E4.</div><div class="bookmark-row"><strong>\uC911\uC694 \uBC1C\uC5B8 \uBD81\uB9C8\uD06C</strong><span id="bookmarkSummary">\uC800\uC7A5\uB41C \uBC1C\uC5B8\uC774 \uC5C6\uC2B5\uB2C8\uB2E4.</span></div>`;
  $("#transcript").before(panel);
  $("#askRecord").onclick = searchRecord;
}

function searchRecord() {
  const query = $("#recordQuestion").value.trim();
  const box = $("#answerBox");
  if (!query) { box.textContent = "\uAC80\uC0C9\uD560 \uB2E8\uC5B4\uB098 \uC9C8\uBB38\uC744 \uC785\uB825\uD574 \uC8FC\uC138\uC694."; return; }
  const terms = query.replace(/[?!.]/g, " ").split(/\s+/).filter(word => word.length > 1 && !["\uAD00\uB828", "\uB0B4\uC6A9", "\uCC3E\uC544", "\uC54C\uB824"].includes(word));
  const matched = currentResult.transcript.filter(row => terms.some(term => row.text.includes(term))).slice(0, 5);
  box.innerHTML = matched.length ? `<strong>\uAD00\uB828 \uBC1C\uC5B8 ${matched.length}\uAC74</strong>${matched.map(row => `<button class="answer-hit" data-start="${row.start ?? 0}" data-end="${row.end ?? 0}">[${escapeHtml(row.time)} · ${escapeHtml(row.speaker)}] ${escapeHtml(row.text)}</button>`).join("")}` : "\uC77C\uCE58\uD558\uB294 \uBC1C\uC5B8\uC774 \uC5C6\uC2B5\uB2C8\uB2E4. \uB2E4\uB978 \uD575\uC2EC\uC5B4\uB85C \uAC80\uC0C9\uD574 \uBCF4\uC138\uC694.";
  box.querySelectorAll(".answer-hit").forEach(button => button.onclick = () => playSegment(Number(button.dataset.start), Number(button.dataset.end)));
}

function playSegment(start, end) {
  if (!audioPlayer) { alert("\uC774 \uBC18\uC5D0\uC11C \uC5C5\uB85C\uB4DC\uD55C \uC74C\uC6D0\uC744 \uBA3C\uC800 \uBD84\uC11D\uD574 \uC8FC\uC138\uC694."); return; }
  audioPlayer.currentTime = Math.max(0, start);
  stopAt = end || start + 12;
  audioPlayer.play();
}

function updateBookmarks() {
  const node = $("#bookmarkSummary");
  if (node) node.textContent = bookmarks.length ? `\uC800\uC7A5\uB41C \uBC1C\uC5B8 ${bookmarks.length}\uAC74 · \uD589\uC744 \uB204\uB974\uBA74 \uD574\uB2F9 \uAD6C\uAC04\uC744 \uC7AC\uC0DD\uD569\uB2C8\uB2E4.` : "\uC800\uC7A5\uB41C \uBC1C\uC5B8\uC774 \uC5C6\uC2B5\uB2C8\uB2E4.";
}

function renderReviewWorkspace(data) {
  let workspace = $("#noteWorkspace");
  if (!workspace) {
    workspace = document.createElement("section");
    workspace.id = "noteWorkspace";
    $("#results").prepend(workspace);
  }
  const palette = ["#27b6df", "#ff914d", "#a879e6", "#42b883", "#e56d91"];
  const speakers = [...new Set(data.transcript.map(row => row.speaker || "\uCC38\uC11D\uC790"))];
  const color = speaker => palette[Math.max(0, speakers.indexOf(speaker)) % palette.length];
  const transcript = data.transcript.map(row => `<article class="note-turn"><i style="background:${color(row.speaker || "\uCC38\uC11D\uC790")}">${escapeHtml((row.speaker || "\uCC38\uC11D\uC790").replace(/[^0-9]/g, "").slice(-1) || "•")}</i><div><button class="note-speaker" data-start="${row.start ?? 0}" data-end="${row.end ?? 0}">${escapeHtml(row.speaker || "\uCC38\uC11D\uC790")} <time>${escapeHtml(row.time)}</time></button><p>${markReview(row.text)}</p></div></article>`).join("");
  const actions = data.requests.length ? data.requests.map(item => `<li>${escapeHtml(item)}</li>`).join("") : "<li>\uC790\uB3D9 \uCD94\uCD9C\uB41C \uC694\uCCAD\u00B7\uACB0\uC815 \uC0AC\uD56D\uC774 \uC5C6\uC2B5\uB2C8\uB2E4.</li>";
  const flags = data.findings.length ? data.findings.slice(0, 5).map(item => `<button class="note-flag" data-start="${item.start ?? 0}" data-end="${item.end ?? 0}">[${escapeHtml(item.time)}] ${escapeHtml(item.label)} · ${escapeHtml(item.text)}</button>`).join("") : "<p class=\"note-muted\">\uD2B9\uC774\uD45C\uD604\uC774 \uBC1C\uACAC\uB418\uC9C0 \uC54A\uC558\uC2B5\uB2C8\uB2E4.</p>";
  workspace.innerHTML = `<header class="note-top"><div><small>LOCAL SECURE RECORD REVIEW</small><h2>${escapeHtml(data.title)}</h2><p>${escapeHtml(data.filename)} · ${escapeHtml(data.duration)} · ${speakers.length}명 화자</p></div><div class="note-actions"><button id="noteExport">\uD55C\uAE00 \uBCF4\uACE0\uC11C</button><button id="noteCopy">\uB179\uCDE8 \uBCF5\uC0AC</button></div></header><div class="note-body"><div class="note-transcript"><div class="note-section-head"><strong>\uC74C\uC131 \uAE30\uB85D</strong><span>\uD654\uC790 \uB610\uB294 \uC2DC\uAC04\uC744 \uB204\uB974\uBA74 \uAD6C\uAC04 \uC7AC\uC0DD</span></div><div class="note-scroll">${transcript}</div></div><aside class="note-summary"><div class="note-tab">AI \uB9DE\uCDA4 \uC694\uC57D</div><p class="note-disclaimer">AI \uBD84\uC11D \uACB0\uACFC\uB294 \uC6D0\uC74C \uB179\uCDE8\uC640 \uD568\uAED8 \uAC80\uD1A0\uD574 \uC8FC\uC138\uC694.</p><h3>\uD575\uC2EC \uC694\uC57D</h3><p>${escapeHtml(data.summary)}</p><h3>\uC694\uCCAD\u00B7\uACB0\uC815 \uC0AC\uD56D</h3><ul>${actions}</ul><h3>\uAC80\uD1A0 \uC2DC\uADF8\uB110</h3>${flags}<div class="note-keywords">${data.keywords.slice(0, 7).map(word => `<span>${escapeHtml(word)}</span>`).join("")}</div></aside></div><footer class="note-player"><button id="noteRewind">↺ 5</button><button class="note-play" id="notePlay">▶</button><button id="noteForward">5 ↻</button><span id="notePlaybackTime">00:00</span><div class="note-wave"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><span>${escapeHtml(data.duration)}</span></footer>`;
  workspace.querySelectorAll("[data-start]").forEach(button => button.onclick = () => playSegment(Number(button.dataset.start), Number(button.dataset.end)));
  $("#noteExport").onclick = downloadDocxReport;
  $("#noteCopy").onclick = () => navigator.clipboard.writeText(data.transcript.map(row => `[${row.time}] ${row.speaker}: ${row.text}`).join("\n"));
  $("#notePlay").onclick = () => { if (audioPlayer?.paused) { stopAt = null; audioPlayer.play(); } else audioPlayer?.pause(); };
  $("#noteRewind").onclick = () => { if (audioPlayer) audioPlayer.currentTime = Math.max(0, audioPlayer.currentTime - 5); };
  $("#noteForward").onclick = () => { if (audioPlayer) audioPlayer.currentTime += 5; };
  if (audioPlayer) audioPlayer.ontimeupdate = () => { if (stopAt !== null && audioPlayer.currentTime >= stopAt) { audioPlayer.pause(); stopAt = null; } const elapsed = Math.floor(audioPlayer.currentTime); const display = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`; const target = $("#notePlaybackTime"); if (target) target.textContent = display; };
}

const escapeHtml = value => String(value).replace(/[&<>'"]/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[char]);
const markReview = value => escapeHtml(value).replace(/(가만두지 않겠습니다|고소|신고|몇 번을|계속 이런 식으로|답답)/g, '<span class="highlight">$1</span>');
const findingKey = item => `${item.time}|${item.text}`;

audioInput.onchange = async () => {
  const file = audioInput.files[0];
  if (!file) return;
  if (audioUrl) URL.revokeObjectURL(audioUrl);
  audioUrl = URL.createObjectURL(file);
  audioPlayer = new Audio(audioUrl);
  audioPlayer.addEventListener("timeupdate", () => { if (stopAt !== null && audioPlayer.currentTime >= stopAt) { audioPlayer.pause(); stopAt = null; } });
  bookmarks = [];
  uploadPanel.classList.add("hidden");
  processing.classList.remove("hidden");
  setWorkflow(2);
  $("#fileName").textContent = file.name;
  $("#fileSize").textContent = `${(file.size / 1024 / 1024).toFixed(1)} MB · 음성 파일`;
  try {
    const form = new FormData();
    form.append("audio", file);
    const response = await fetch("/api/queue", { method: "POST", body: form });
    const raw = await response.text();
    let data;
    try {
      data = JSON.parse(raw);
    } catch {
      throw new Error("분석 서버가 예상하지 못한 응답을 보냈습니다. 잠시 후 다시 시도해 주세요.");
    }
    if (!response.ok) throw new Error(data.error || "분석 중 오류가 발생했습니다.");
    const jobId = data.job_id;
    while (data.status === "processing") {
      await new Promise(resolve => setTimeout(resolve, 2000));
      const statusResponse = await fetch(`/api/queue/${jobId}`);
      const statusRaw = await statusResponse.text();
      try {
        data = JSON.parse(statusRaw);
      } catch {
        throw new Error("분석 상태를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.");
      }
      if (!statusResponse.ok) throw new Error(data.error || "분석 상태 확인 중 오류가 발생했습니다.");
    }
    if (data.status === "failed") throw new Error(data.error || "분석 중 오류가 발생했습니다.");
    show(data.result);
  } catch (error) {
    alert(error.message);
    processing.classList.add("hidden");
    uploadPanel.classList.remove("hidden");
    setWorkflow(1);
    audioInput.value = "";
  }
};

function renderTranscript() {
  const transcript = showingFindings
    ? currentResult.transcript.filter(item => currentResult.findings.some(finding => findingKey(finding) === findingKey(item)))
    : currentResult.transcript;
  $("#transcriptText").innerHTML = transcript.length
    ? transcript.map(item => { const saved = bookmarks.some(bookmark => bookmark.time === item.time && bookmark.text === item.text); return `<p><time>${escapeHtml(item.time)}</time><b>${escapeHtml(item.speaker || "화자 미분리")}</b><span>${markReview(item.text)}</span><button class="segment-play" data-start="${item.start ?? 0}" data-end="${item.end ?? 0}">▶</button><button class="bookmark-toggle" data-time="${escapeHtml(item.time)}" data-text="${escapeHtml(item.text)}">${saved ? "★" : "☆"}</button></p>`; }).join("")
    : "<p class=\"no-findings\">검토 표현으로 분류된 발언이 없습니다.</p>";
  $("#showAll").classList.toggle("active", !showingFindings);
  $("#showFindings").classList.toggle("active", showingFindings);
  $("#transcriptText").querySelectorAll(".segment-play").forEach(button => button.onclick = () => playSegment(Number(button.dataset.start), Number(button.dataset.end)));
  $("#transcriptText").querySelectorAll(".bookmark-toggle").forEach(button => button.onclick = () => { const item = currentResult.transcript.find(row => row.time === button.dataset.time && row.text === button.dataset.text); if (!item) return; const index = bookmarks.findIndex(bookmark => bookmark.time === item.time && bookmark.text === item.text); if (index >= 0) bookmarks.splice(index, 1); else bookmarks.push(item); updateBookmarks(); renderTranscript(); });
}

function renderChart(findings) {
  const labels = ["욕설·모욕 표현", "성적 발언 의심", "위협성 표현", "법적 조치 언급", "반복 민원", "격앙·폭언 의심"];
  const counts = Object.fromEntries(labels.map(label => [label, 0]));
  findings.forEach(item => { if (item.label in counts) counts[item.label] += 1; });
  const max = Math.max(1, ...Object.values(counts));
  $("#findingChart").innerHTML = labels.map(label => {
    const count = counts[label];
    return `<div class="chart-row"><span>${escapeHtml(label)}</span><div class="chart-track"><i style="width:${(count / max) * 100}%"></i></div><strong>${count}건</strong></div>`;
  }).join("");
}

function show(data) {
  currentResult = data;
  showingFindings = false;
  processing.classList.add("hidden");
  results.classList.remove("hidden");
  setWorkflow(4);
  ensureAssistantTools();
  updateBookmarks();
  const cards = document.querySelectorAll(".summary-card");
  cards[0].querySelector("h3").textContent = data.title;
  $("#summaryText").textContent = data.summary;
  cards[0].querySelector(".tags").innerHTML = data.keywords.slice(0, 4).map(word => `<span>${escapeHtml(word)}</span>`).join("");
  const requests = data.requests.length ? data.requests : ["별도로 추출된 요청사항이 없습니다."];
  cards[1].querySelector(".request-list").innerHTML = requests.map((item, index) => `<li><span>${String(index + 1).padStart(2, "0")}</span>${escapeHtml(item)}</li>`).join("");

  const reviewPanel = $(".analytics-grid .panel");
  $("#dashboardFindingCount").textContent = `${data.findings.length}건`;
  reviewPanel.querySelector(".badge").textContent = `${data.findings.length}건`;
  reviewPanel.querySelectorAll(".finding, .no-findings").forEach(element => element.remove());
  const reviewHtml = data.findings.length
    ? data.findings.map(item => `<div class="finding ${item.label === "위협성 표현" ? "critical" : ""}"><time>${escapeHtml(item.time)}</time><div><strong>${escapeHtml(item.label)}</strong><small class="finding-speaker">발언자: ${escapeHtml(item.speaker || "화자 미분리")}</small><p>${markReview(item.text)}</p>${item.corrections?.length ? `<small class="correction">AI 문맥 보정 후보: ${escapeHtml(item.corrections.join(", "))} <em>(원문 음성 확인 필요)</em></small>` : ""}</div></div>`).join("")
    : '<p class="no-findings">규칙 기반 분석에서 검토 표현이 발견되지 않았습니다.</p>';
  reviewPanel.querySelector("#viewAll").insertAdjacentHTML("beforebegin", reviewHtml);
  $(".word-cloud").innerHTML = data.keywords.map((word, index) => `<span class="w${(index % 9) + 1}">${escapeHtml(word)}</span>`).join("");
  $(".result-title p:last-child").textContent = `통화 길이 ${data.duration} · ${data.filename}`;
  const alert = $(".alert");
  alert.classList.toggle("hidden", !data.findings.length);
  alert.querySelector("strong").textContent = `검토가 필요한 표현이 ${data.findings.length}건 발견되었습니다.`;
  renderChart(data.findings);
  renderTranscript();
  results.scrollIntoView({ behavior: "smooth" });
}

$("#cancelBtn").onclick = () => { processing.classList.add("hidden"); uploadPanel.classList.remove("hidden"); audioInput.value = ""; setWorkflow(1); };
$("#newBtn").onclick = () => { results.classList.add("hidden"); uploadPanel.classList.remove("hidden"); audioInput.value = ""; setWorkflow(1); };
$("#alertGo").onclick = () => $(".analytics-grid").scrollIntoView({ behavior: "smooth" });
$("#viewAll").onclick = () => $("#transcript").scrollIntoView({ behavior: "smooth" });
$("#showAll").onclick = () => { showingFindings = false; renderTranscript(); };
$("#showFindings").onclick = () => { showingFindings = true; renderTranscript(); };

document.querySelectorAll("[data-copy]").forEach(button => {
  button.onclick = async () => {
    await navigator.clipboard.writeText($("#" + button.dataset.copy).innerText);
    $("#toast").classList.add("show");
    setTimeout(() => $("#toast").classList.remove("show"), 1800);
  };
});

function reportHtml() {
  const rows = currentResult.transcript.map(item => `<tr><td>${escapeHtml(item.time)}</td><td>${escapeHtml(item.speaker || "화자 미분리")}</td><td>${escapeHtml(item.text)}</td></tr>`).join("");
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>통화 분석 보고서</title><style>body{font-family:'Malgun Gothic',sans-serif;line-height:1.65;padding:32px;color:#15283c}h1{font-size:22px}h2{font-size:16px;margin-top:28px}table{width:100%;border-collapse:collapse}td,th{border:1px solid #b8c2cb;padding:8px;text-align:left;font-size:11pt}th{background:#eaf4ff}.note{color:#6b7280;font-size:10pt}</style></head><body><h1>${escapeHtml(currentResult.title)}</h1><p>통화 길이: ${escapeHtml(currentResult.duration)}</p><h2>AI 통화 요약</h2><p>${escapeHtml(currentResult.summary)}</p><h2>민원 요청사항</h2><ul>${currentResult.requests.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul><h2>검토 표현</h2><ul>${currentResult.findings.map(item => `<li>[${escapeHtml(item.time)} · ${escapeHtml(item.speaker || "화자 미분리")}] ${escapeHtml(item.label)} — ${escapeHtml(item.text)}</li>`).join("") || "<li>발견되지 않음</li>"}</ul><h2>통화 전문</h2><table><thead><tr><th>시간</th><th>화자</th><th>발언</th></tr></thead><tbody>${rows}</tbody></table><p class="note">화자 표기는 화자 분리 엔진이 분석한 결과일 뿐, 신원이나 성별을 의미하지 않습니다.</p></body></html>`;
}

function downloadReport() {
  if (!currentResult) return;
  const blob = new Blob([reportHtml()], { type: "application/msword;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${currentResult.title.replace(/[\\/:*?"<>|]/g, "_")}_통화분석보고서.doc`;
  link.click();
  URL.revokeObjectURL(link.href);
}

async function downloadDocxReport() {
  if (!currentResult) return;
  const button = $("#exportBtn");
  const originalLabel = button.textContent;
  button.textContent = "보고서 생성 중…";
  button.disabled = true;
  try {
    const response = await fetch("/api/export/hwpx", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(currentResult) });
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data.error || "보고서를 만들지 못했습니다.");
    }
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "화성시_AI_통화분석보고서.hwpx";
    link.click();
    URL.revokeObjectURL(link.href);
  } catch (error) { alert(error.message); }
  finally { button.textContent = originalLabel; button.disabled = false; }
}

$("#exportBtn").onclick = downloadDocxReport;
$("#downloadTranscript").onclick = downloadDocxReport;

$("#sampleBtn").onclick = () => show({
  filename: "샘플_주차장_소음_민원.mp3", duration: "16:40", title: "주차장 소음 관련 통화",
  summary: "신청인은 공영주차장 인근의 야간 소음으로 불편을 겪고 있다며 현장 확인과 개선 조치, 처리 일정 안내를 요청했습니다.",
  keywords: ["주차장", "소음", "야간", "현장", "조치", "관리", "불편", "주민", "요청"],
  requests: ["야간 소음 발생 여부 현장 확인", "관리 주체의 개선 조치 요청", "처리 일정 및 결과 회신"],
  findings: [{ time: "07:32", label: "위협성 표현", text: "계속 이런 식으로 처리하면 가만두지 않겠습니다." }, { time: "11:08", label: "반복 민원", text: "제가 몇 번을 말씀드려야 합니까?" }, { time: "14:56", label: "격앙·폭언 의심", text: "정말 너무 답답하네요." }],
  transcript: [{ time: "00:08", speaker: "화자 1", text: "동탄 공영주차장 근처에 사는데 밤마다 소음이 너무 심합니다." }, { time: "00:22", speaker: "화자 2", text: "불편을 드려 죄송합니다. 정확한 위치를 말씀해 주시겠습니까?" }, { time: "07:32", speaker: "화자 1", text: "계속 이런 식으로 처리하면 가만두지 않겠습니다." }, { time: "11:08", speaker: "화자 1", text: "제가 몇 번을 말씀드려야 합니까? 빨리 처리해 주세요." }, { time: "16:40", speaker: "화자 2", text: "현장 확인 후 처리 일정과 결과를 안내드리겠습니다." }],
});

const tokenModal = $("#tokenModal");
$("#speakerSetup").onclick = () => { tokenModal.classList.remove("hidden"); $("#hfToken").focus(); };
$("#closeTokenModal").onclick = () => tokenModal.classList.add("hidden");
tokenModal.onclick = event => { if (event.target === tokenModal) tokenModal.classList.add("hidden"); };
$("#saveToken").onclick = async () => {
  const token = $("#hfToken").value.trim();
  const message = $("#tokenMessage");
  message.textContent = "저장 중입니다…";
  try {
    const response = await fetch("/api/settings/hf-token", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    $("#hfToken").value = "";
    message.textContent = "저장되었습니다. 다음 음성 분석 때 화자 모델을 준비합니다.";
    setTimeout(() => tokenModal.classList.add("hidden"), 1300);
  } catch (error) { message.textContent = error.message || "토큰을 저장하지 못했습니다."; }
};

if (window.location.pathname === "/setup") tokenModal.classList.remove("hidden");
