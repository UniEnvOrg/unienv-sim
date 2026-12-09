// Asset Library cards: renderer tabs, lazy motion previews, snippet copy and filters.
(function () {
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
    if (media.dataset.visible === "1" || media.matches(":hover")) play(activeVideo(media));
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
    observer.observe(media);
  }

  function mountCopy(button) {
    if (button.dataset.avMounted) return;
    button.dataset.avMounted = "1";
    button.addEventListener("click", async () => {
      const code = button.parentElement.querySelector("code").innerText;
      try {
        await navigator.clipboard.writeText(code);
        button.classList.add("is-copied");
        button.setAttribute("aria-label", "Copied");
        setTimeout(() => { button.classList.remove("is-copied"); button.setAttribute("aria-label", "Copy snippet"); }, 1600);
      } catch (error) {
        const range = document.createRange();
        range.selectNodeContents(button.parentElement.querySelector("code"));
        getSelection().removeAllRanges();
        getSelection().addRange(range);
      }
    });
  }

  function mountFilters(toolbar) {
    if (toolbar.dataset.avMounted) return;
    toolbar.dataset.avMounted = "1";
    const buttons = [...toolbar.querySelectorAll("[data-av-filter]")];
    const search = toolbar.querySelector("[data-av-search]");
    let kind = "all";
    const apply = () => {
      const text = search.value.trim().toLowerCase();
      document.querySelectorAll(".av-grid").forEach((grid) => {
        let shown = 0;
        grid.querySelectorAll("[data-av-card]").forEach((card) => {
          const visible = (kind === "all" || card.dataset.kind === kind) && (!text || card.dataset.search.includes(text));
          card.hidden = !visible;
          shown += visible;
        });
        grid.hidden = !shown;
        const heading = document.querySelector(`h2[data-av-section="${grid.dataset.avSection}"]`);
        if (heading) {
          heading.hidden = !shown;
          let blurb = heading.nextElementSibling;
          if (blurb && blurb.tagName === "P") blurb.hidden = !shown;
        }
      });
    };
    buttons.forEach((button) => button.addEventListener("click", () => {
      kind = button.dataset.avFilter;
      buttons.forEach((other) => other.setAttribute("aria-pressed", other === button));
      apply();
    }));
    search.addEventListener("input", apply);
  }

  function mount() {
    const observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
      const media = entry.target;
      media.dataset.visible = entry.intersectionRatio >= 0.6 ? "1" : "0";
      if (media.dataset.visible === "1") play(activeVideo(media)); else pause(media);
    }), { threshold: [0, 0.6] });
    document.querySelectorAll("[data-av-media]").forEach((media) => mountMedia(media, observer));
    document.querySelectorAll("[data-av-copy]").forEach(mountCopy);
    document.querySelectorAll("[data-av-toolbar]").forEach(mountFilters);
  }

  reduced.addEventListener("change", () => { if (reduced.matches) document.querySelectorAll("[data-av-media]").forEach(pause); });
  if (typeof document$ !== "undefined") document$.subscribe(mount);  // Material instant navigation
  else document.addEventListener("DOMContentLoaded", mount);
})();
