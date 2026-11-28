/* Guided tour with a highlighter pen, cursor and captions.
   Loaded only when the page is opened with ?tour (used to record the demo video).
   Sets window.__tourDone = true when the tour has finished. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (fn, timeout = 90000, step = 150) => {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) { if (fn()) return true; await sleep(step); }
    return false;
  };

  const css = document.createElement("style");
  css.textContent = `
    html{scrollbar-width:none} ::-webkit-scrollbar{display:none}
    #t-cap{position:fixed;left:50%;bottom:30px;transform:translate(-50%,20px);z-index:9998;max-width:min(1000px,92vw);
      background:rgba(6,9,13,.92);border:1px solid rgba(94,234,212,.45);border-radius:14px;padding:14px 26px;
      font:600 25px/1.35 system-ui,"Segoe UI",sans-serif;color:#fff;text-align:center;opacity:0;transition:opacity .4s,transform .4s;
      box-shadow:0 18px 50px -10px rgba(0,0,0,.8);backdrop-filter:blur(8px)}
    #t-cap.on{opacity:1;transform:translate(-50%,0)}
    #t-cap b{color:#5eead4}
    .t-mark{position:absolute;z-index:9990;pointer-events:none;border-radius:5px;
      background:linear-gradient(180deg,rgba(255,226,74,.20),rgba(255,214,10,.42) 55%,rgba(255,226,74,.26));
      box-shadow:0 0 22px rgba(255,214,10,.35);clip-path:inset(0 100% 0 0);transition:clip-path .55s cubic-bezier(.5,0,.2,1),opacity .5s}
    .t-mark.on{clip-path:inset(0 0 0 0)} .t-mark.off{opacity:0}
    .t-box{position:absolute;z-index:9990;pointer-events:none;border-radius:16px;border:3px solid #ffd60a;
      box-shadow:0 0 0 6px rgba(255,214,10,.16),0 0 36px rgba(255,214,10,.45);opacity:0;transform:scale(1.02);transition:opacity .4s,transform .4s}
    .t-box.on{opacity:1;transform:none} .t-box.off{opacity:0}
    #t-cur{position:fixed;left:0;top:0;z-index:9999;width:26px;height:26px;margin:-4px 0 0 -4px;pointer-events:none;
      transition:transform .85s cubic-bezier(.45,0,.2,1);filter:drop-shadow(0 3px 6px rgba(0,0,0,.6))}
    #t-ring{position:fixed;z-index:9997;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;border:3px solid #5eead4;pointer-events:none;opacity:0}
    #t-ring.go{animation:tring .55s ease-out}
    @keyframes tring{0%{opacity:.95;transform:scale(.3)}100%{opacity:0;transform:scale(1.5)}}
    #t-card{position:fixed;inset:0;z-index:10000;display:grid;place-items:center;text-align:center;padding:30px;
      background:radial-gradient(900px 500px at 50% 35%,#0f2a2a,#080b10 70%);opacity:0;pointer-events:none;transition:opacity .7s}
    #t-card.on{opacity:1}
    #t-card h1{font:800 clamp(38px,5.4vw,76px)/1.08 system-ui,"Segoe UI",sans-serif;letter-spacing:-.03em;margin:0 0 18px;color:#fff}
    #t-card h1 em{font-style:normal;background:linear-gradient(90deg,#5eead4,#7dd3fc,#a78bfa);-webkit-background-clip:text;background-clip:text;color:transparent}
    #t-card p{font:500 clamp(18px,2.2vw,28px)/1.4 system-ui,"Segoe UI",sans-serif;color:#9fb1c8;margin:6px 0}
    #t-card .u{font:700 clamp(20px,2.6vw,34px) ui-monospace,Consolas,monospace;color:#5eead4;margin-top:26px}
  `;
  document.head.appendChild(css);

  const cap = Object.assign(document.createElement("div"), { id: "t-cap" });
  const cur = document.createElement("div"); cur.id = "t-cur";
  cur.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26"><path d="M4 2l15 9-6.5 1.6L9.6 19z" fill="#fff" stroke="#0a0e13" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  const ring = Object.assign(document.createElement("div"), { id: "t-ring" });
  const card = Object.assign(document.createElement("div"), { id: "t-card" });
  document.body.append(cap, cur, ring, card);
  cur.style.transform = "translate(-60px,-60px)";

  const say = async (html, ms = 0) => { cap.classList.remove("on"); await sleep(180); cap.innerHTML = html; cap.classList.add("on"); if (ms) await sleep(ms); };
  const hush = () => cap.classList.remove("on");
  const showCard = async (html, ms) => { card.innerHTML = html; card.classList.add("on"); await sleep(ms); };
  const hideCard = async () => { card.classList.remove("on"); await sleep(750); };

  const scrollToEl = async (el, block = "center", ms = 1300) => { el.scrollIntoView({ behavior: "smooth", block }); await sleep(ms); };

  const docRect = (r) => ({ left: r.left + window.scrollX, top: r.top + window.scrollY, width: r.width, height: r.height });
  const place = (node, r, pad = 0) => {
    const d = docRect(r);
    Object.assign(node.style, { left: d.left - pad + "px", top: d.top - pad + "px", width: d.width + pad * 2 + "px", height: d.height + pad * 2 + "px" });
  };
  const fade = (nodes, delay = 600) => { nodes.forEach((n) => n.classList.add("off")); setTimeout(() => nodes.forEach((n) => n.remove()), delay); };

  // Highlighter pen across the text lines of an element.
  async function mark(el, hold = 2000) {
    const range = document.createRange(); range.selectNodeContents(el);
    const rects = [...range.getClientRects()].filter((r) => r.width > 4 && r.height > 6);
    const nodes = rects.map((r) => { const n = document.createElement("div"); n.className = "t-mark"; place(n, r, 3); document.body.appendChild(n); return n; });
    await sleep(60);
    for (const n of nodes) { n.classList.add("on"); await sleep(260); }
    await sleep(hold); fade(nodes);
  }
  // Glowing yellow frame around a block.
  async function box(el, hold = 2200, pad = 8) {
    const n = document.createElement("div"); n.className = "t-box"; place(n, el.getBoundingClientRect(), pad); document.body.appendChild(n);
    await sleep(60); n.classList.add("on"); await sleep(hold); fade([n]);
  }
  // Both at once for several blocks, one after the other, without blocking the caller.
  const boxMany = async (els, each = 900) => { for (const e of els) await box(e, each, 6); };

  async function moveTo(el, dx = 0.5, dy = 0.5) {
    const r = el.getBoundingClientRect();
    cur.style.transform = `translate(${r.left + r.width * dx}px, ${r.top + r.height * dy}px)`;
    await sleep(950);
  }
  async function click(el, dx, dy) {
    await moveTo(el, dx, dy);
    const r = el.getBoundingClientRect();
    Object.assign(ring.style, { left: r.left + r.width * (dx ?? 0.5) + "px", top: r.top + r.height * (dy ?? 0.5) + "px" });
    ring.classList.remove("go"); void ring.offsetWidth; ring.classList.add("go");
    await sleep(220); el.click(); await sleep(350);
  }

  async function run() {
    scrollTo(0, 0);
    await sleep(500);
    await showCard('<div><h1>Database <em>Promotion</em> Pipeline</h1><p>Schema changes, proven safe before they ship</p><p>GitHub Actions · Flyway · PostgreSQL</p></div>', 3200);
    await hideCard();

    // 1. Hero
    await say("One SQL file in a pull request. <b>Promoted safely</b> from dev to production.");
    await mark($(".hero h1"), 1400);
    await say("Watch a migration travel through each environment and <b>wait at the approval gate</b>.");
    await box($(".stage"), 5200, 10);
    await scrollToEl($(".facts"), "center");
    await say("<b>17</b> guard tests · <b>3</b> CI gates · <b>3</b> environments · <b>1</b> human approval");
    await boxMany([...document.querySelectorAll(".fact")], 800);

    // 2. Interactive demo, risky change
    await scrollTo({ top: $("#try").offsetTop - 40, behavior: "smooth" }); await sleep(1400);
    await say("Try it: open a pull request and watch what the pipeline does");
    await mark($("#try h2"), 900);
    await scrollTo({ top: $(".toolbar").getBoundingClientRect().top + window.scrollY - 84, behavior: "smooth" }); await sleep(1300);
    await say("<b>Case 1</b> · a risky change: <b>DROP TABLE orders</b>");
    await click($("#tab-bad"));
    await box($(".file"), 1300);
    await click($("#run"));
    await until(() => !$("#reset").disabled, 60000);
    await say("<b>Blocked at Gate 1.</b> The destructive statement never reaches any database.");
    const err = [...document.querySelectorAll("#term .tx.err")].find((e) => /DESTRUCTIVE/.test(e.textContent));
    if (err) await mark(err, 1200);
    await box($("#verdict"), 2000);

    // 3. Safe change, full promotion
    await click($("#reset"));
    await say("<b>Case 2</b> · a safe change: <b>ADD COLUMN notes</b>");
    await click($("#tab-good"));
    await click($("#speedSeg [data-s=\"2\"]"));
    await click($("#run"));
    await say("Gate 1–3: <b>guard</b>, <b>fresh install + tests</b>, <b>upgrade path</b>");
    await until(() => $("#st-dev").classList.contains("st-run") || $("#st-dev").classList.contains("st-pass"), 60000);
    await say("Dev and staging deploy <b>automatically</b> with detailed, timestamped logs");
    await box($("#steps"), 1500);
    await until(() => $("#approveRow").style.display === "block", 90000);
    await say("<b>Production waits for a human reviewer</b>");
    await box($("#approveRow"), 1700, 10);
    await click($("#approve"));
    await say("Approved → <b>schema backup</b> → migrate → validate → smoke check");
    await until(() => $("#verdict").classList.contains("show"), 90000);
    await say("<b>Shipped.</b> Proven, rehearsed, approved, backed up and validated.");
    await box($("#verdict"), 1800);
    await say("Every stage is a <b>collapsible log</b>. Click a stage to jump to it.");
    await click($("#st-staging"));
    await sleep(900);
    const gh = $("#term .grp .gh"); if (gh) { await click(gh); await sleep(500); await click(gh); }
    await click($("#copy"));
    hush();

    // 4. Live GitHub status
    await scrollTo({ top: $("#live").offsetTop - 30, behavior: "smooth" }); await sleep(1500);
    await say("<b>Live integration</b> · real runs pulled from the GitHub API, right now");
    await mark($("#live h2"), 700);
    await box($("#badge"), 1200, 6);
    await scrollTo({ top: $("#stats").getBoundingClientRect().top + window.scrollY - 160, behavior: "smooth" }); await sleep(1200);
    await box($("#stats"), 1700, 8);
    await box($(".run"), 1500, 6);
    const jobs = [...document.querySelectorAll(".job")];
    if (jobs[2] || jobs[1]) {
      await say("Each job expands into its <b>real steps</b> with measured timings");
      await click((jobs[2] || jobs[1]).querySelector("summary"));
      await box(jobs[2] || jobs[1], 2400, 6);
    }

    // 5. How it works
    await scrollTo({ top: $("#how").offsetTop - 20, behavior: "smooth" }); await sleep(1400);
    await say("The whole promotion is <b>declared as code</b>");
    const wins = [...document.querySelectorAll("#how .codewin")];
    await box(wins[0], 2400, 8);
    await say("A tested <b>guard</b> blocks destructive SQL before anything runs");
    await box(wins[1], 2400, 8);

    // 6. Safety
    await scrollTo({ top: $("#safety").offsetTop - 20, behavior: "smooth" }); await sleep(1400);
    await say("<b>Six layers</b> of protection");
    await boxMany([...document.querySelectorAll("#safety .card")], 650);
    await scrollTo({ top: $(".duo").getBoundingClientRect().top + window.scrollY - 150, behavior: "smooth" }); await sleep(1300);
    await say("One-click <b>rollback</b> of the latest migration");
    await click($("#rb")); await sleep(1700);
    await say("Nightly <b>drift check</b> catches manual changes");
    await click($("#dr")); await sleep(1700);
    await box($("#drStatus"), 1300, 8);

    // 7. Scope
    await scrollTo({ top: $("#scope").offsetTop - 20, behavior: "smooth" }); await sleep(1400);
    await say("Honest scope: what it <b>covers</b>, and what it <b>does not</b>");
    await boxMany([...document.querySelectorAll("#scope .panel")], 1500);
    hush(); await sleep(400);

    // 8. End card
    await showCard('<div><h1>See it <em>live</em></h1><p>Interactive demo · live GitHub Actions status</p><div class="u">cloudops-devyani.github.io/db-promotion-pipeline</div><p>github.com/cloudops-devyani/db-promotion-pipeline</p></div>', 4200);
    window.__tourDone = true;
  }

  addEventListener("load", () => setTimeout(run, 1200));
})();
