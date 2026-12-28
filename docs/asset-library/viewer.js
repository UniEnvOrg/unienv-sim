// Asset Library cards: renderer tabs, lazy motion previews and snippet copy.
(function () {
  const hover = window.matchMedia("(hover: hover)");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

  function activeVideo(media) {
    const panel = media.querySelector(".av-frame:not([hidden])");
    return panel && panel.querySelector("video");
  }

  function play(video) {
    if (!video || reduced.matches) return;
    if (!video.src) {
      video.poster = video.dataset.poster;
      video.src = video.dataset.src;
    }
    video.play().catch(() => {});
  }

  function pause(media) {
    media.querySelectorAll("video").forEach((video) => video.pause());
  }

  function select(media, tab) {
    const tabs = [...media.querySelectorAll('[role="tab"]')];
    tabs.forEach((other) => {
      const on = other === tab;
      other.setAttribute("aria-selected", on);
      other.tabIndex = on ? 0 : -1;
      document.getElementById(other.getAttribute("aria-controls")).hidden = !on;
    });
    pause(media);
    if (media.dataset.visible === "1" || media.matches(":hover, :focus-within")) play(activeVideo(media));
  }

  function mountMedia(media, observer) {
    if (media.dataset.avMounted) return;
    media.dataset.avMounted = "1";
    const tabs = [...media.querySelectorAll('[role="tab"]')];
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(media, tab));
      tab.addEventListener("keydown", (event) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        const index = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
          : step ? (i + step + tabs.length) % tabs.length : null;
        if (index === null) return;
        event.preventDefault();
        const next = tabs[index];
        next.focus();
        select(media, next);
      });
    });
    media.querySelectorAll("video").forEach((video) => {
      video.addEventListener("playing", () => video.classList.add("is-playing"));
    });
    media.addEventListener("mouseenter", () => play(activeVideo(media)));
    media.addEventListener("mouseleave", () => { if (media.dataset.visible !== "1" || reduced.matches) pause(media); });
    media.addEventListener("focusin", () => play(activeVideo(media)));
    media.addEventListener("focusout", () => { if (media.dataset.visible !== "1" && !media.matches(":hover")) pause(media); });
    observer.observe(media);
  }

  function mountCopy(button) {
    if (button.dataset.avMounted) return;
    button.dataset.avMounted = "1";
    button.addEventListener("click", async () => {
      const source = button.closest("[data-av-card]").querySelector(".av-snippet code");
      const label = button.getAttribute("aria-label"), text = button.textContent;
      const code = source.textContent;
      try {
        await navigator.clipboard.writeText(code);
        button.classList.add("is-copied");
        button.setAttribute("aria-label", "Copied");
        button.textContent = "Copied";
        setTimeout(() => {
          button.classList.remove("is-copied"); button.setAttribute("aria-label", label); button.textContent = text;
        }, 1600);
      } catch (error) {
        source.closest(".av-more").open = true;
        const range = document.createRange();
        range.selectNodeContents(source);
        getSelection().removeAllRanges();
        getSelection().addRange(range);
      }
    });
  }

  const observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
    const media = entry.target;
    // A grid shows many cards at once: with a mouse, clips play on hover or focus; on touch, when in view.
    media.dataset.visible = !hover.matches && entry.intersectionRatio >= 0.6 ? "1" : "0";
    if (media.dataset.visible === "1") play(activeVideo(media)); else pause(media);
  }), { threshold: [0, 0.6] });
  const observed = new Set();
  function mount() {
    for (const media of observed) {
      if (!media.isConnected) { observer.unobserve(media); observed.delete(media); }
    }
    document.querySelectorAll("[data-av-media]").forEach((media) => { mountMedia(media, observer); observed.add(media); });
    document.querySelectorAll("[data-av-copy]").forEach(mountCopy);
  }
  document.addEventListener('unienv:catalogue-mounted', mount);
  reduced.addEventListener("change", () => { if (reduced.matches) document.querySelectorAll("[data-av-media]").forEach(pause); });
  if (typeof document$ !== "undefined") document$.subscribe(mount);  // Material instant navigation
  else document.addEventListener("DOMContentLoaded", mount);
})();
