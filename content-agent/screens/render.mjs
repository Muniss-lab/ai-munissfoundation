// Renders an animated "AI screen" (chat, calendar booking, daily report) to an MP4.
//
//   node screens/render.mjs <spec.json> <out.mp4>
//
// The page is drawn frame by frame (window.render(t)) and screenshotted, so the result is sharp
// and identical on every run. Screens are generic and unbranded on purpose: no real app's logo,
// name or look is copied. Needs Node 18+, `npm install` in this folder, and FFmpeg.
import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";

const [specPath, outPath] = process.argv.slice(2);
if (!specPath || !outPath) {
  console.error("usage: node screens/render.mjs <spec.json> <out.mp4>");
  process.exit(2);
}
const spec = JSON.parse(readFileSync(specPath, "utf8"));
const FPS = 30;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const BASE_CSS = `
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 540px; height: 608px; overflow: hidden; }
  body { font-family: Inter, "DejaVu Sans", sans-serif; background: #0b1220; color: #e8edf5; }
  .phone { position: absolute; inset: 0; display: flex; flex-direction: column; }
  .bar { height: 34px; padding: 0 22px; display: flex; align-items: center; justify-content: space-between;
         font-size: 14px; font-weight: 600; color: #cbd5e1; }
  .demo { position: absolute; bottom: 8px; left: 0; right: 0; text-align: center; font-size: 11px;
          color: #64748b; letter-spacing: .08em; }
  .in { transition: none; }
`;

// ---------------------------------------------------------------- chat
function chatPage(s) {
  // Timeline: each AI message is preceded by a typing indicator.
  let t = 0.6;
  const items = [];
  for (const m of s.messages) {
    const words = m.text.split(/\s+/).length;
    if (m.from === "ai") { items.push({ kind: "typing", start: t, end: t + 1.1 }); t += 1.1; }
    items.push({ kind: "msg", from: m.from, text: m.text, start: t });
    t += 0.5 + Math.min(2.8, words * 0.16);
  }
  const duration = t + 1.0;
  const rows = items.map((it, i) => it.kind === "typing"
    ? `<div class="row ai" id="i${i}"><div class="bubble typing"><span></span><span></span><span></span></div></div>`
    : `<div class="row ${it.from}" id="i${i}"><div class="bubble">${esc(it.text)}</div></div>`).join("");
  return {
    duration,
    html: `<style>${BASE_CSS}
      .head { display: flex; align-items: center; gap: 14px; padding: 14px 22px; background: #111a2e; border-bottom: 1px solid #1e293b; }
      .avatar { width: 46px; height: 46px; border-radius: 50%; background: linear-gradient(135deg,#6366f1,#22d3ee);
                display: grid; place-items: center; font-weight: 800; color: white; font-size: 18px; }
      .name { font-size: 19px; font-weight: 700; } .sub { font-size: 13px; color: #34d399; }
      .feed { flex: 1; display: flex; flex-direction: column; justify-content: flex-end; gap: 12px; padding: 14px 18px 30px; overflow: hidden; }
      .row { display: flex; opacity: 0; } .row.ai { justify-content: flex-start; } .row.lead { justify-content: flex-end; }
      .bubble { max-width: 78%; padding: 13px 16px; border-radius: 20px; font-size: 18px; line-height: 1.35; }
      .ai .bubble { background: #1e293b; border-bottom-left-radius: 6px; }
      .lead .bubble { background: #4f46e5; color: white; border-bottom-right-radius: 6px; }
      .typing { display: flex; gap: 6px; padding: 16px 18px; } .typing span { width: 9px; height: 9px; border-radius: 50%; background: #94a3b8; }
      .hidden { display: none; }
    </style>
    <div class="phone">
      <div class="bar"><span>${esc(s.clock || "11:42 PM")}</span><span>●●● 5G</span></div>
      <div class="head"><div class="avatar">AI</div><div><div class="name">${esc(s.title || "AI Sales Assistant")}</div>
        <div class="sub">${esc(s.subtitle || "online · replies instantly")}</div></div></div>
      <div class="feed">${rows}</div>
      <div class="demo">ILLUSTRATIVE DEMO</div>
    </div>
    <script>
      const items = ${JSON.stringify(items)};
      window.render = (t) => items.forEach((it, i) => {
        const el = document.getElementById("i" + i);
        if (it.kind === "typing") {
          const on = t >= it.start && t < it.end;
          el.classList.toggle("hidden", !on); el.style.opacity = on ? 1 : 0;
          el.querySelectorAll("span").forEach((d, k) => d.style.opacity = 0.35 + 0.65 * Math.abs(Math.sin((t * 4) - k * 0.6)));
          return;
        }
        const p = Math.max(0, Math.min(1, (t - it.start) / 0.3));
        el.classList.toggle("hidden", t < it.start);
        el.style.opacity = p; el.style.transform = "translateY(" + (1 - p) * 18 + "px)";
      });
    </script>`,
  };
}

// ---------------------------------------------------------------- calendar booking
function calendarPage(s) {
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri"];
  const hours = ["10:00", "11:00", "12:00", "14:00", "15:00", "16:00"];
  const bookDay = days.indexOf(s.day || "Tue"), bookHour = hours.indexOf(s.hour || "11:00");
  const busy = new Set(["0-1", "0-4", "2-0", "2-3", "3-2", "4-1", "4-5", "1-4"]);
  let cells = "";
  hours.forEach((h, hi) => {
    cells += `<div class="time">${h}</div>`;
    days.forEach((d, di) => {
      const id = `${di}-${hi}`;
      cells += `<div class="cell ${busy.has(id) ? "busy" : ""}" ${di === bookDay && hi === bookHour ? 'id="target"' : ""}></div>`;
    });
  });
  return {
    duration: 6.5,
    html: `<style>${BASE_CSS}
      .title { padding: 10px 22px 2px; font-size: 22px; font-weight: 800; } .week { padding: 0 22px 8px; color: #94a3b8; font-size: 15px; }
      .grid { margin: 0 16px; display: grid; grid-template-columns: 56px repeat(5, 1fr); gap: 6px; }
      .dh { text-align: center; font-size: 14px; color: #94a3b8; font-weight: 700; padding-bottom: 4px; }
      .time { font-size: 12px; color: #64748b; padding-top: 14px; }
      .cell { height: 50px; border-radius: 10px; background: #111a2e; border: 1px solid #1e293b; }
      .cell.busy { background: repeating-linear-gradient(45deg,#1e293b,#1e293b 6px,#172033 6px,#172033 12px); }
      #target { position: relative; }
      .card { position: absolute; left: 16px; right: 16px; bottom: 36px; background: #111a2e; border: 1px solid #334155;
              border-radius: 18px; padding: 20px 22px; opacity: 0; }
      .card .k { font-size: 13px; color: #34d399; font-weight: 700; letter-spacing: .06em; }
      .card .t { font-size: 23px; font-weight: 800; margin: 6px 0 4px; } .card .m { font-size: 16px; color: #cbd5e1; }
      .toast { position: absolute; left: 16px; right: 16px; top: 44px; background: #065f46; color: #d1fae5; border-radius: 16px;
               padding: 14px 18px; font-size: 16px; font-weight: 700; opacity: 0; }
    </style>
    <div class="phone">
      <div class="bar"><span>${esc(s.clock || "9:14 AM")}</span><span>●●● 5G</span></div>
      <div class="title">${esc(s.calendar || "Sales Head · Calendar")}</div><div class="week">This week</div>
      <div class="grid"><div></div>${days.map((d) => `<div class="dh">${d}</div>`).join("")}${cells}</div>
      <div class="card" id="card"><div class="k">✓ BOOKED BY AI ASSISTANT</div>
        <div class="t">${esc(s.title || "Discovery call")}</div>
        <div class="m">${esc(s.with || "Rahul S. · ₹12 Cr consultancy")}<br>${esc(s.day || "Tue")} · ${esc(s.hour || "11:00")} · ${esc(s.length || "30 min")}</div></div>
      <div class="toast" id="toast">🔔 ${esc(s.toast || "New qualified lead booked a call")}</div>
      <div class="demo">ILLUSTRATIVE DEMO</div>
    </div>
    <script>
      const target = document.getElementById("target"), card = document.getElementById("card"), toast = document.getElementById("toast");
      const ease = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
      window.render = (t) => {
        const pulse = t > 1 && t < 2.2 ? 0.5 + 0.5 * Math.sin((t - 1) * 10) : 0;
        target.style.background = t >= 2.2 ? "#4f46e5" : "rgba(99,102,241," + (0.15 + 0.5 * pulse) + ")";
        target.style.borderColor = t >= 1 ? "#818cf8" : "#1e293b";
        const c = ease((t - 2.4) / 0.5); card.style.opacity = c; card.style.transform = "translateY(" + (1 - c) * 40 + "px)";
        const n = ease((t - 3.4) / 0.4); toast.style.opacity = n; toast.style.transform = "translateY(" + (n - 1) * 30 + "px)";
      };
    </script>`,
  };
}

// ---------------------------------------------------------------- daily report
function reportPage(s) {
  const kpis = s.kpis || [{ label: "New leads", value: 38 }, { label: "Replied < 2 min", value: 38 },
    { label: "Qualified", value: 14 }, { label: "Calls booked", value: 6 }];
  const lines = s.lines || ["3 proposals waiting for your approval", "1 client unhappy: call before 12 noon",
    "Cash collected yesterday: ₹4.2 lakh"];
  return {
    duration: 6 + lines.length * 0.6,
    html: `<style>${BASE_CSS}
      .title { padding: 10px 22px 2px; font-size: 23px; font-weight: 800; } .date { padding: 0 22px 12px; color: #94a3b8; font-size: 15px; }
      .kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; padding: 0 16px; }
      .kpi { background: #111a2e; border: 1px solid #1e293b; border-radius: 16px; padding: 12px 16px; opacity: 0; }
      .kpi .v { font-size: 34px; font-weight: 800; color: #a5b4fc; font-variant-numeric: tabular-nums; } .kpi .l { font-size: 15px; color: #94a3b8; }
      .sec { padding: 16px 22px 8px; font-size: 14px; color: #34d399; font-weight: 700; letter-spacing: .06em; }
      .line { margin: 0 16px 8px; background: #111a2e; border-left: 4px solid #6366f1; border-radius: 10px; padding: 11px 16px; font-size: 17px; opacity: 0; }
    </style>
    <div class="phone">
      <div class="bar"><span>${esc(s.clock || "8:00 AM")}</span><span>●●● 5G</span></div>
      <div class="title">${esc(s.title || "Your AI daily report")}</div><div class="date">${esc(s.date || "Prepared by your AI employee")}</div>
      <div class="kpis">${kpis.map((k, i) => `<div class="kpi" id="k${i}"><div class="v" data-v="${Number(k.value) || 0}">0</div><div class="l">${esc(k.label)}</div></div>`).join("")}</div>
      <div class="sec">NEEDS YOU TODAY</div>
      ${lines.map((l, i) => `<div class="line" id="l${i}">${esc(l)}</div>`).join("")}
      <div class="demo">ILLUSTRATIVE DEMO</div>
    </div>
    <script>
      const ease = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
      window.render = (t) => {
        document.querySelectorAll(".kpi").forEach((el, i) => {
          const p = ease((t - 0.4 - i * 0.25) / 0.4); el.style.opacity = p;
          const v = el.querySelector(".v"); v.textContent = Math.round(v.dataset.v * ease((t - 0.6 - i * 0.25) / 1.4));
        });
        document.querySelectorAll(".line").forEach((el, i) => {
          const p = ease((t - 2.8 - i * 0.6) / 0.4); el.style.opacity = p; el.style.transform = "translateX(" + (1 - p) * 30 + "px)";
        });
      };
    </script>`,
  };
}

const builders = { chat: chatPage, calendar: calendarPage, report: reportPage };
if (!builders[spec.type]) {
  console.error(`unknown screen type '${spec.type}' (use: ${Object.keys(builders).join(", ")})`);
  process.exit(2);
}
const { html, duration } = builders[spec.type](spec);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 540, height: 608 }, deviceScaleFactor: 2 });
await page.setContent(`<!doctype html><html><head><meta charset="utf-8"></head><body>${html}</body></html>`);
await page.evaluate(() => document.fonts.ready);

const ff = spawn("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", String(FPS),
  "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", outPath], { stdio: ["pipe", "inherit", "inherit"] });
const frames = Math.ceil(duration * FPS);
for (let f = 0; f < frames; f++) {
  await page.evaluate((t) => window.render(t), f / FPS);
  const buf = await page.screenshot({ type: "jpeg", quality: 92 });
  if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
}
ff.stdin.end();
await new Promise((resolve, reject) => ff.on("close", (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}`)))));
await browser.close();
console.log(`${outPath} (${duration.toFixed(1)}s)`);
