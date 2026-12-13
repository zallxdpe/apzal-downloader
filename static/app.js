const $ = (id) => document.getElementById(id);
const QUALITIES = [360, 480, 720, 1080];
let currentUrl = "";
let heights = null;
let session = 0; // naik tiap ada link baru, supaya polling lama berhenti

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").className = isError ? "error" : "";
}

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : undefined;
  let res;
  try {
    res = await fetch(path, options);
  } catch {
    throw new Error("Tidak bisa menghubungi server.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Server error (${res.status}).`);
  return data;
}

function resetDownload() {
  session++;
  $("bar").hidden = true;
  $("save").hidden = true;
  $("download").disabled = false;
}

function goHome() {
  resetDownload();
  $("result").hidden = true;
  $("form").hidden = false;
  say("");
}

// Kualitas terbaik yang benar-benar ada di sumber (tidak di-upscale).
function bestQuality() {
  if (!heights) return "1080"; // sumber tanpa metadata (mis. Videy): semua opsi dibuka
  const avail = QUALITIES.filter((q) => heights.includes(q) || heights.some((h) => h > q));
  return String(Math.max(360, ...avail));
}

function buildChips() {
  const wrap = $("chips");
  wrap.innerHTML = "";
  const missing = [];
  const best = bestQuality();
  QUALITIES.forEach((q) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = q + "p";
    const ok = !heights || heights.includes(q) || heights.some((h) => h > q);
    if (!ok) {
      chip.disabled = true;
      missing.push(q + "p");
    } else if (String(q) === best) {
      chip.classList.add("on");
    }
    chip.addEventListener("click", () => {
      if (chip.disabled) return;
      wrap.querySelectorAll(".chip.on").forEach((c) => c.classList.remove("on"));
      chip.classList.add("on");
      resetDownload();
      say("");
    });
    wrap.appendChild(chip);
  });
  $("qualNote").hidden = missing.length === 0;
  if (missing.length) {
    $("qualNote").textContent = "Tidak tersedia dari sumber: " + missing.join(", ");
  }
}

function showResult(info, url) {
  currentUrl = url;
  heights = Array.isArray(info.heights) && info.heights.length ? info.heights : null;
  $("title").textContent = info.title;
  const d = info.duration || 0;
  const m = Math.floor(d / 60);
  const s = String(d % 60).padStart(2, "0");
  $("meta").textContent =
    info.platform + (d ? ` · ${m}:${s}` : "") + (info.fps ? ` · hingga ${info.fps} fps` : "");
  $("thumb").hidden = !info.thumbnail;
  if (info.thumbnail) $("thumb").src = info.thumbnail;
  const spotify = Boolean(info.metadata_only);
  $("dlMenu").hidden = spotify;
  $("download").hidden = spotify;
  $("openSrc").hidden = !info.official_url;
  if (info.official_url) {
    $("openSrc").href = info.official_url;
    $("openSrc").textContent = "Buka di Spotify";
  }
  buildChips();
  $("form").hidden = true;
  $("result").hidden = false;
  if (spotify) {
    say("Unduhan lagu Spotify tidak didukung (DRM). Gunakan tombol di atas untuk memutar resmi di Spotify.");
  } else {
    say("");
  }
}

$("paste").addEventListener("click", async () => {
  try {
    $("url").value = (await navigator.clipboard.readText()).trim();
  } catch {
    say("Browser menolak akses clipboard. Tempel manual ya.", true);
  }
});

$("back").addEventListener("click", goHome);

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  resetDownload();
  const mine = session;
  const url = $("url").value.trim();
  $("check").disabled = true;
  say("Mengecek link…");
  try {
    const info = await api("api/info", { url });
    if (mine !== session) return;
    showResult(info, url);
  } catch (error) {
    if (mine === session) say(error.message, true);
  } finally {
    $("check").disabled = false;
  }
});

$("thumb").addEventListener("error", () => { $("thumb").hidden = true; });

document.querySelectorAll("input[name=kind]").forEach((radio) =>
  radio.addEventListener("change", () => {
    const audio = radio.value === "audio";
    $("qualityRow").hidden = audio;
    $("bitrateRow").hidden = !audio;
    resetDownload();
    say("");
  }));
$("bitrate").addEventListener("change", () => { resetDownload(); say(""); });

function selectedQuality() {
  const on = document.querySelector(".chip.on");
  return on ? on.textContent.slice(0, -1) : "1080";
}

$("download").addEventListener("click", async () => {
  resetDownload();
  const mine = session;
  $("download").disabled = true;
  $("bar").hidden = false;
  $("bar").value = 0;
  say("Memproses di server…");
  try {
    const kind = document.querySelector("input[name=kind]:checked").value;
    const body = { url: currentUrl, kind, quality: selectedQuality() };
    if (kind === "audio") body.bitrate = Number($("bitrate").value);
    const { id } = await api("api/jobs", body);
    while (mine === session) {
      const job = await api(`api/jobs/${id}`);
      if (mine !== session) return;
      $("bar").value = job.progress;
      if (job.status === "error") throw new Error(job.error);
      if (job.status === "done") {
        $("save").href = `api/jobs/${id}/file`;
        $("save").hidden = false;
        if (kind === "audio" && job.audio_bitrate) {
          say(`Selesai. Bitrate MP3 efektif: ${job.audio_bitrate} kbps. Tekan Simpan file.`);
        } else {
          say("Selesai. Tekan Simpan file.");
        }
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
  } catch (error) {
    if (mine === session) say(error.message, true);
  }
  if (mine === session) {
    $("bar").hidden = true;
    $("download").disabled = false;
  }
});
