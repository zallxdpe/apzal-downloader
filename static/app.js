const $ = (id) => document.getElementById(id);
let currentUrl = "";
let spotifyOnly = false;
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

$("paste").addEventListener("click", async () => {
  try {
    $("url").value = (await navigator.clipboard.readText()).trim();
  } catch {
    say("Browser menolak akses clipboard. Tempel manual ya.", true);
  }
});

$("url").addEventListener("input", () => {
  resetDownload();
  $("result").hidden = true;
  $("openSrc").hidden = true;
  spotifyOnly = false;
  say("");
});

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  resetDownload();
  const mine = session;
  const url = $("url").value.trim();
  $("result").hidden = true;
  $("check").disabled = true;
  say("Mengecek link…");
  try {
    const info = await api("api/info", { url });
    if (mine !== session) return;
    currentUrl = url;
    spotifyOnly = Boolean(info.metadata_only);
    $("openSrc").hidden = !info.official_url;
    if (info.official_url) $("openSrc").href = info.official_url;
    $("title").textContent = info.title;
    const m = Math.floor(info.duration / 60);
    const s = String(info.duration % 60).padStart(2, "0");
    $("meta").textContent = info.platform + (info.duration ? ` · ${m}:${s}` : "");
    $("thumb").hidden = !info.thumbnail;
    if (info.thumbnail) $("thumb").src = info.thumbnail;
    $("result").hidden = false;
    say(spotifyOnly
      ? "Spotify: hanya metadata dan tautan resmi. Unduhan tidak tersedia karena lagu dilindungi DRM."
      : "");
  } catch (error) {
    if (mine === session) say(error.message, true);
  } finally {
    $("check").disabled = false;
  }
});

$("thumb").addEventListener("error", () => { $("thumb").hidden = true; });

document.querySelectorAll("input[name=kind]").forEach((radio) =>
  radio.addEventListener("change", () => {
    $("qualityRow").hidden = radio.value === "audio";
    resetDownload();
    say("");
  }));
$("quality").addEventListener("change", () => { resetDownload(); say(""); });

$("download").addEventListener("click", async () => {
  if (spotifyOnly) {
    say("Unduhan Spotify tidak didukung (DRM). Gunakan tombol Buka di aplikasi resmi.", true);
    return;
  }
  resetDownload();
  const mine = session;
  $("download").disabled = true;
  $("bar").hidden = false;
  $("bar").value = 0;
  say("Memproses di server…");
  try {
    const kind = document.querySelector("input[name=kind]:checked").value;
    const { id } = await api("api/jobs", { url: currentUrl, kind, quality: $("quality").value });
    while (mine === session) {
      const job = await api(`api/jobs/${id}`);
      if (mine !== session) return;
      $("bar").value = job.progress;
      if (job.status === "error") throw new Error(job.error);
      if (job.status === "done") {
        $("save").href = `api/jobs/${id}/file`;
        $("save").hidden = false;
        say("Selesai. Tekan Simpan file.");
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
