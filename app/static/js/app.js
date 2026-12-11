/* Gather — small progressive enhancements.
   Everything here is optional: the site works without JavaScript. */
(function () {
  "use strict";

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  ready(function () {
    /* Sticky header shadow on scroll */
    var header = document.getElementById("siteHeader");
    if (header) {
      var onScroll = function () {
        header.classList.toggle("is-scrolled", window.scrollY > 8);
      };
      onScroll();
      window.addEventListener("scroll", onScroll, { passive: true });
    }

    /* Public mobile navigation */
    var navToggle = document.getElementById("navToggle");
    var mobileNav = document.getElementById("mobileNav");
    if (navToggle && mobileNav) {
      navToggle.addEventListener("click", function () {
        var open = mobileNav.classList.toggle("is-open");
        navToggle.setAttribute("aria-expanded", open ? "true" : "false");
      });
    }

    /* Portal sidebar on small screens */
    var sidebar = document.getElementById("appSidebar");
    var overlay = document.getElementById("sidebarOverlay");
    var topbarToggle = document.getElementById("topbarToggle");
    function setSidebar(open) {
      if (!sidebar) return;
      sidebar.classList.toggle("is-open", open);
      if (overlay) overlay.classList.toggle("is-open", open);
      if (topbarToggle) topbarToggle.setAttribute("aria-expanded", open ? "true" : "false");
      document.body.style.overflow = open && window.innerWidth < 992 ? "hidden" : "";
    }
    if (topbarToggle) {
      topbarToggle.addEventListener("click", function () {
        setSidebar(!sidebar.classList.contains("is-open"));
      });
    }
    if (overlay) overlay.addEventListener("click", function () { setSidebar(false); });
    window.addEventListener("keydown", function (e) {
      if (e.key === "Escape") setSidebar(false);
    });
    window.addEventListener("resize", function () {
      if (window.innerWidth >= 992) setSidebar(false);
    });

    /* Password reveal */
    document.querySelectorAll("[data-password-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var input = document.getElementById(btn.getAttribute("data-password-toggle"));
        if (!input) return;
        var show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
        btn.classList.toggle("is-on", show);
      });
    });

    /* Reveal-on-scroll, skipped when the user prefers reduced motion */
    var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var animated = document.querySelectorAll(".reveal, .reveal-stagger");
    if (animated.length) {
      if (reduceMotion || !("IntersectionObserver" in window)) {
        animated.forEach(function (el) { el.classList.add("is-visible"); });
      } else {
        var observer = new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        }, { threshold: 0.12 });
        animated.forEach(function (el) { observer.observe(el); });
      }
    }

    /* Count KPI numbers up from zero.  The final value is already in the HTML,
       so the page is correct without JavaScript and for reduced-motion users. */
    if (!reduceMotion) {
      document.querySelectorAll(".kpi-value").forEach(function (el) {
        var target = parseInt((el.textContent || "").replace(/[^0-9-]/g, ""), 10);
        if (isNaN(target) || target <= 0) return;
        var started = null;
        var duration = 850;
        el.textContent = "0";
        function tick(timestamp) {
          if (started === null) started = timestamp;
          var progress = Math.min((timestamp - started) / duration, 1);
          var eased = 1 - Math.pow(1 - progress, 3);
          el.textContent = Math.round(target * eased).toLocaleString();
          if (progress < 1) {
            window.requestAnimationFrame(tick);
          } else {
            el.textContent = target.toLocaleString();
          }
        }
        window.requestAnimationFrame(tick);
      });
    }

    /* Chart skeletons are a brief loading state; Chart.js draws over them. */
    function clearChartSkeletons() {
      document.querySelectorAll(".chart-box .chart-skeleton").forEach(function (el) {
        el.remove();
      });
    }
    if (document.readyState === "complete") {
      clearChartSkeletons();
    } else {
      window.addEventListener("load", clearChartSkeletons);
    }
    window.setTimeout(clearChartSkeletons, 1600);

    /* Keep event media honest if the image is already cached */
    document.querySelectorAll(".event-media img").forEach(function (img) {
      if (img.complete && img.naturalWidth > 0) img.classList.add("is-loaded");
    });

    /* Turn server-rendered flash alerts into tidy toasts after a moment */
    var toasts = document.querySelectorAll(".flash-stack .alert");
    toasts.forEach(function (toast) {
      window.setTimeout(function () {
        if (!toast.parentNode) return;
        toast.classList.add("is-leaving");
        window.setTimeout(function () { toast.remove(); }, 260);
      }, 7000);
    });

    /* File input label reflects the chosen filename */
    document.querySelectorAll("[data-file-zone]").forEach(function (zone) {
      var input = zone.querySelector("input[type=file]");
      var label = zone.querySelector("[data-file-name]");
      if (!input || !label) return;
      input.addEventListener("change", function () {
        label.textContent = input.files && input.files.length
          ? input.files[0].name
          : "Choose a CSV file or drop it here";
        zone.classList.add("has-file");
      });
      ["dragenter", "dragover"].forEach(function (evt) {
        zone.addEventListener(evt, function (e) {
          e.preventDefault();
          zone.classList.add("is-dragover");
        });
      });
      ["dragleave", "drop"].forEach(function (evt) {
        zone.addEventListener(evt, function (e) {
          e.preventDefault();
          zone.classList.remove("is-dragover");
        });
      });
    });

    /* Confirmation dialog for destructive forms (archive, delete, remove) */
    var backdrop = null;
    function buildConfirm() {
      if (backdrop) return backdrop;
      backdrop = document.createElement("div");
      backdrop.className = "confirm-backdrop";
      backdrop.setAttribute("role", "dialog");
      backdrop.setAttribute("aria-modal", "true");
      backdrop.setAttribute("aria-labelledby", "confirmTitle");
      backdrop.innerHTML =
        '<div class="confirm-card">' +
        '<h3 id="confirmTitle">Please confirm</h3>' +
        '<p data-confirm-text></p>' +
        '<div class="confirm-actions">' +
        '<button type="button" class="btn btn-ghost btn-sm" data-confirm-cancel>Cancel</button>' +
        '<button type="button" class="btn btn-danger btn-sm" data-confirm-ok>Confirm</button>' +
        "</div></div>";
      document.body.appendChild(backdrop);
      backdrop.querySelector("[data-confirm-cancel]").addEventListener("click", closeConfirm);
      backdrop.addEventListener("click", function (e) {
        if (e.target === backdrop) closeConfirm();
      });
      window.addEventListener("keydown", function (e) {
        if (e.key === "Escape") closeConfirm();
      });
      return backdrop;
    }
    var pendingForm = null;
    function closeConfirm() {
      if (backdrop) backdrop.classList.remove("is-open");
      pendingForm = null;
    }
    function openConfirm(form, message, onConfirm) {
      buildConfirm();
      backdrop.querySelector("[data-confirm-text]").textContent =
        message || "Are you sure you want to continue?";
      backdrop.classList.add("is-open");
      pendingForm = form;
      backdrop.querySelector("[data-confirm-ok]").onclick = function () {
        var formToSubmit = pendingForm;
        backdrop.classList.remove("is-open");
        pendingForm = null;
        if (onConfirm) onConfirm();
        if (formToSubmit) {
          formToSubmit.dataset.confirmed = "1";
          if (typeof formToSubmit.requestSubmit === "function") {
            formToSubmit.requestSubmit();
          } else {
            formToSubmit.submit();
          }
        }
      };
    }
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        if (form.dataset.confirmed === "1") return;
        e.preventDefault();
        openConfirm(form, form.getAttribute("data-confirm"));
      });
    });

    /* Prevent double submits on ordinary forms */
    document.querySelectorAll("form[data-submit-once]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        if (form.hasAttribute("data-confirm") && form.dataset.confirmed !== "1") return;
        var btn = form.querySelector("button[type=submit]") || e.submitter;
        if (!btn || btn.dataset.loading === "1") return;
        btn.dataset.loading = "1";
        btn.disabled = true;
        var spinner = document.createElement("span");
        spinner.className = "spinner me-1";
        btn.prepend(spinner);
      });
    });
  });
})();
