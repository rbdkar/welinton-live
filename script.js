"use strict";

const button = document.getElementById("copy-email");
const status = document.getElementById("status");
const emailLink = document.querySelector(".email-actions a[href^='mailto:']");

if (button && status && emailLink) {
  const email = emailLink.getAttribute("href").slice(7);
  const label = button.querySelector("span");
  const copyIcon = button.querySelector("use");
  let resetTimer;
  button.hidden = false;

  async function copyEmail() {
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(email);
        return;
      } catch (_) { /* Try the legacy fallback only when necessary. */ }
    }
    const field = document.createElement("textarea");
    field.value = email;
    field.setAttribute("readonly", "");
    field.style.cssText = "position:fixed;left:0;top:0;opacity:0;pointer-events:none";
    document.body.append(field);
    try {
      field.select();
      if (!document.execCommand("copy")) throw new Error("Copy unavailable");
    } finally {
      field.remove();
    }
  }

  button.addEventListener("click", async () => {
    clearTimeout(resetTimer);
    button.disabled = true;
    status.textContent = "";
    button.classList.remove("is-copied");
    copyIcon?.setAttribute("href", "#copy");
    try {
      await copyEmail();
      label.textContent = "Copiado!";
      button.classList.add("is-copied");
      copyIcon?.setAttribute("href", "#check");
      status.textContent = "E-mail copiado.";
    } catch (_) {
      label.textContent = "Não copiado";
      status.textContent = "Não foi possível copiar. Selecione o endereço de e-mail manualmente.";
    } finally {
      button.disabled = false;
      resetTimer = setTimeout(() => { label.textContent = "Copiar"; button.classList.remove("is-copied"); copyIcon?.setAttribute("href", "#copy"); }, 2500);
    }
  });
}


// Reading progress and active section. One render per animation frame.
const progress = document.querySelector(".scroll-progress");
const sectionLinks = [...document.querySelectorAll(".nav nav a[href^='#']")];
const sections = sectionLinks.map(link => ({ link, section: document.getElementById(link.hash.slice(1)) })).filter(item => item.section);
let framePending = false;
function updateScrollUI() {
  framePending = false;
  document.querySelector(".header")?.classList.toggle("is-scrolled", window.scrollY > 12);
  const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
  if (progress) progress.style.transform = `scaleX(${maxScroll ? Math.min(1, Math.max(0, window.scrollY / maxScroll)) : 0})`;
  let active = null;
  const marker = Math.min(window.innerHeight * .32, 180);
  for (const item of sections) if (item.section.getBoundingClientRect().top <= marker) active = item;
  if (maxScroll > 0 && window.scrollY >= maxScroll - 2) active = sections.at(-1);
  for (const item of sections) {
    if (item === active) item.link.setAttribute("aria-current", "location");
    else item.link.removeAttribute("aria-current");
  }
}
function requestScrollUI() {
  if (!framePending) { framePending = true; requestAnimationFrame(updateScrollUI); }
}
window.addEventListener("scroll", requestScrollUI, { passive: true });
window.addEventListener("resize", requestScrollUI);
window.addEventListener("load", requestScrollUI, { once: true });
requestScrollUI();

// Content remains visible without JS and when reduced motion is requested.
if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      // Do not replay entrance animations on already visible content.
      entry.target.classList.add("motion-enter");
      observer.unobserve(entry.target);
    }
  }, { threshold: .12 });
  for (const group of document.querySelectorAll(".video-grid, .reel-grid")) {
    [...group.children].forEach((card, i) => {
      card.style.setProperty("--motion-delay", `${i * 65}ms`);
      observer.observe(card);
    });
  }
  document.querySelectorAll(".section-head, .contact").forEach(el => observer.observe(el));
}


// Animate the supplied statistics once, when the statistics become visible.
const motionPreference = matchMedia("(prefers-reduced-motion: reduce)");
const statNumbers = [...document.querySelectorAll(".stat-number")];
const statGroup = document.querySelector(".stats-duo");
const statsFormatters = statNumbers.map(el => new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: Number(el.dataset.decimals),
  maximumFractionDigits: Number(el.dataset.decimals)
}));
function renderStats(fraction) {
  statNumbers.forEach((el, i) => {
    el.textContent = "+" + statsFormatters[i].format(Number(el.dataset.count) * fraction) + el.dataset.suffix;
  });
}
let statsStarted = false;
let statsFrame = 0;
let statsObserver;
function finishStats() {
  cancelAnimationFrame(statsFrame);
  statsObserver?.disconnect();
  statsStarted = true;
  renderStats(1);
}
function startStats() {
  if (statsStarted) return;
  statsStarted = true;
  statsObserver?.disconnect();
  if (motionPreference.matches) { finishStats(); return; }
  const start = performance.now() + 320;
  const duration = 2250;
  function countFrame(now) {
    if (motionPreference.matches) { finishStats(); return; }
    const fraction = Math.max(0, Math.min(1, (now - start) / duration));
    // Ease out, slowly reaching the final value without overshooting.
    renderStats(1 - Math.pow(1 - fraction, 2));
    if (fraction < 1) statsFrame = requestAnimationFrame(countFrame);
    else renderStats(1);
  }
  statsFrame = requestAnimationFrame(countFrame);
}
if (statNumbers.length && !motionPreference.matches) {
  renderStats(0);
  if (statGroup && "IntersectionObserver" in window) {
    statsObserver = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) startStats();
    }, { threshold: .25 });
    statsObserver.observe(statGroup);
  } else startStats();
  motionPreference.addEventListener("change", event => {
    if (event.matches) finishStats();
  });
}

// One-time section-divider transitions, without hiding any content.
if ("IntersectionObserver" in window && !motionPreference.matches) {
  const sectionObserver = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      entry.target.classList.add("section-arrive");
      sectionObserver.unobserve(entry.target);
    }
  }, {threshold:0.08});
  document.querySelectorAll("main > .section").forEach(section => sectionObserver.observe(section));
}

// Subtle scroll parallax, max 3px. Desktop only; no layout changes.
const cover = document.querySelector(".hero .cover");
const wideScreen = matchMedia("(min-width: 901px) and (pointer: fine)");
let coverPending = false;
function updateCover() {
  coverPending = false;
  if (!cover) return;
  if (motionPreference.matches || !wideScreen.matches) {
    cover.classList.remove("parallax-ready");
    cover.style.removeProperty("--cover-shift");
    return;
  }
  const rect = cover.getBoundingClientRect();
  const shift = Math.max(-3, Math.min(3, window.scrollY * .012));
  if (rect.bottom > 0 && rect.top < innerHeight) cover.style.setProperty("--cover-shift", `${shift.toFixed(2)}px`);
  cover.classList.add("parallax-ready");
}
function requestCover() {
  if (!coverPending) { coverPending = true; requestAnimationFrame(updateCover); }
}
if (cover) {
  window.addEventListener("scroll", requestCover, {passive:true});
  window.addEventListener("resize", requestCover, {passive:true});
  motionPreference.addEventListener("change", requestCover);
  wideScreen.addEventListener("change", requestCover);
  requestCover();
}


// Sticky header offset, including responsive wrapping and font changes.
const header = document.querySelector(".header");
function syncHeaderHeight() {
  if (header) document.documentElement.style.setProperty("--header-height", `${header.offsetHeight}px`);
}
syncHeaderHeight();
if (header && "ResizeObserver" in window) new ResizeObserver(syncHeaderHeight).observe(header);
else window.addEventListener("resize", syncHeaderHeight);
// Native fragment navigation preserves the back button and keyboard behavior.
// The logo and footer should reach the actual top even with a sticky header.
document.querySelectorAll('a[href="#topo"]').forEach(link => link.addEventListener("click", event => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (location.hash !== "#topo") history.pushState(null, "", "#topo");
  window.scrollTo({top: 0, behavior: motionPreference.matches ? "auto" : "smooth"});
}));

// Pointer light: a small, non-interactive highlight over the existing artwork.
if (cover) {
  cover.addEventListener("pointermove", event => {
    if (motionPreference.matches || event.pointerType !== "mouse") return;
    const rect = cover.getBoundingClientRect();
    cover.style.setProperty("--light-x", `${(event.clientX - rect.left) / rect.width * 100}%`);
    cover.style.setProperty("--light-y", `${(event.clientY - rect.top) / rect.height * 100}%`);
    cover.classList.add("light-active");
  }, {passive: true});
  cover.addEventListener("pointerleave", () => cover.classList.remove("light-active"));
  motionPreference.addEventListener("change", () => cover.classList.remove("light-active"));
}

// Short brand reveal, only once per browser tab. No blocking of content or media.
let introSeen = false;
try { introSeen = sessionStorage.getItem("welinton-intro-v1") === "1"; } catch (_) {}
if (!introSeen && !motionPreference.matches && !location.hash) {
  try { sessionStorage.setItem("welinton-intro-v1", "1"); } catch (_) {}
  const intro = document.createElement("div");
  intro.className = "site-intro";
  intro.setAttribute("aria-hidden", "true");
  intro.innerHTML = '<div class="intro-brand">welinton<span>.</span></div>';
  document.body.append(intro);
  const dismiss = () => intro.remove();
  intro.addEventListener("animationend", event => { if (event.target === intro) dismiss(); });
  window.addEventListener("keydown", dismiss, {once:true});
  window.addEventListener("pointerdown", dismiss, {once:true});
  setTimeout(dismiss, 700);
}
const year = document.getElementById("footer-year");
if (year) { const current = String(new Date().getFullYear()); year.textContent = current; year.dateTime = current; }

// Share current published page, not local file paths. Native sharing where supported.
const feedback = document.querySelector(".feedback-toast");
let feedbackTimer;
function announceFeedback(message) {
  if (!feedback) return;
  clearTimeout(feedbackTimer);
  feedback.textContent = message;
  feedback.classList.add("is-visible");
  feedbackTimer = setTimeout(() => feedback.classList.remove("is-visible"), 3500);
}
async function copyShareLink(url) {
  if (navigator.clipboard && isSecureContext) {
    try { await navigator.clipboard.writeText(url); return true; } catch (_) {}
  }
  const field = document.createElement("textarea");
  field.value = url;
  field.setAttribute("readonly", "");
  field.style.cssText = "position:fixed;left:0;top:0;opacity:0;pointer-events:none";
  document.body.append(field);
  try { field.select(); return document.execCommand("copy"); }
  catch (_) { return false; }
  finally { field.remove(); }
}
document.querySelectorAll(".share-trigger").forEach(trigger => {
  trigger.hidden = false;
  trigger.addEventListener("click", async () => {
    const current = new URL(location.href);
    if (!/^https?:$/.test(current.protocol) || ["localhost", "127.0.0.1", "[::1]"].includes(current.hostname)) {
      announceFeedback("O link de compartilhamento estará disponível após a publicação do site.");
      return;
    }
    current.hash = ""; current.search = "";
    current.pathname = current.pathname.replace(/index\.html$/, "");
    const url = document.querySelector('link[rel="canonical"]')?.href || current.href;
    if (typeof navigator.share === "function") {
      try { await navigator.share({ title: "Welinton Live", text: "Lives, gameplays e dicas de GTA VI", url }); return; }
      catch (error) { if (error.name === "AbortError") return; }
    }
    if (await copyShareLink(url)) announceFeedback("Link copiado. Pronto para compartilhar!");
    else announceFeedback("Não foi possível copiar. Use o endereço da página.");
  });
});

// Never keep displaying an old live announcement or old API figures indefinitely.
function expireApiData() {
  document.querySelectorAll('[data-api-expires]').forEach(el => {
    if (Date.now() >= Date.parse(el.dataset.apiExpires)) el.hidden = true;
  });
}
expireApiData();
setInterval(expireApiData, 60000);
