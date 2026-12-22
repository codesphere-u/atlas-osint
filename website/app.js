(function () {
  const THEME_KEY = "atlas-osint-theme";
  const themeBtn = document.getElementById("theme-toggle");

  function setTheme(t) {
    if (t === "light") document.documentElement.setAttribute("data-theme", "light");
    else document.documentElement.removeAttribute("data-theme");
    if (themeBtn) themeBtn.textContent = t === "light" ? "Dark" : "Light";
  }
  setTheme(localStorage.getItem(THEME_KEY) || "dark");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      localStorage.setItem(THEME_KEY, next);
      setTheme(next);
    });
  }

  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(btn.getAttribute("data-copy") || "");
        const prev = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(() => (btn.textContent = prev), 1600);
      } catch {}
    });
  });

  const inputEl = document.getElementById("planner-input");
  const typeEl = document.getElementById("planner-type");
  const chipsEl = document.getElementById("planner-chips");
  const outEl = document.getElementById("planner-output");

  function classifyIdentifier(raw) {
    const v = (raw || "").trim();
    if (!v) return null;
    if (/^\+?[1-9]\d{7,14}$/.test(v.replace(/[\s()-]/g, ""))) {
      return {
        type: "phone",
        kind: "individual",
        consent_required: true,
        tlp: "TLP:AMBER",
        adapters: ["libphonenumber", "numverify (optional)"],
        guardrails: ["Never identifies private subscriber", "Subject consent required"]
      };
    }
    if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) && !v.startsWith("@")) {
      return {
        type: "email",
        kind: "individual",
        consent_required: true,
        tlp: "TLP:AMBER",
        adapters: ["email_syntax", "email_domain_dns", "hibp (consent + key)"],
        guardrails: ["No mailbox probing", "Organisational-domain pivot only"]
      };
    }
    if (/^(\d{1,3}\.){3}\d{1,3}$/.test(v)) {
      return {
        type: "ip",
        kind: "infrastructure",
        consent_required: false,
        tlp: "TLP:GREEN",
        adapters: ["shodan_internetdb", "bgp_asn", "rdap_ip", "reverse_dns"],
        guardrails: ["Passive intelligence only", "Monitoring & change webhooks supported"]
      };
    }
    if (/^@?[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(v)) {
      return {
        type: "username (fediverse)",
        kind: "individual",
        consent_required: true,
        tlp: "TLP:AMBER",
        adapters: ["mastodon (direct instance lookup)", "bluesky", "github", "keybase", "devto"],
        guardrails: ["Direct user@instance lookup", "Verified rel=me links highlighted"]
      };
    }
    if (/^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(v)) {
      return {
        type: "domain",
        kind: "infrastructure",
        consent_required: false,
        tlp: "TLP:GREEN",
        adapters: ["dns_records", "rdap_domain (PSL)", "crt_sh", "certspotter", "email_security", "wayback_cdx", "security_txt", "lookalikes"],
        guardrails: ["PSL multi-label RDAP resolution", "Exposure scorecard (A-F) + STIX 2.1 export"]
      };
    }
    return {
      type: "name / organisation",
      kind: "organisation_or_individual",
      consent_required: true,
      tlp: "TLP:AMBER",
      adapters: ["gleif", "sec_edgar", "companies_house", "opensanctions", "openalex_authors", "orcid", "crossref", "arxiv", "wikidata", "gdelt"],
      guardrails: ["Never merges entities on name alone", "Exact author matching on Crossref & arXiv"]
    };
  }

  function renderPlan() {
    if (!inputEl) return;
    const plan = classifyIdentifier(inputEl.value);
    if (!plan) return;
    if (typeEl) typeEl.textContent = plan.type.toUpperCase();
    if (chipsEl) {
      chipsEl.innerHTML = [
        `<span class="chip ${plan.consent_required ? "chip-warn" : "chip-ok"}">${plan.consent_required ? "CONSENT REQUIRED" : "INFRASTRUCTURE"}</span>`,
        `<span class="chip">${plan.tlp}</span>`,
        ...plan.adapters.map((a) => `<span class="chip">${a}</span>`)
      ].join("");
    }
    if (outEl) {
      outEl.textContent = JSON.stringify({
        identifier: inputEl.value.trim(),
        detected_type: plan.type,
        subject_kind: plan.kind,
        consent_gate: plan.consent_required,
        tlp_marking: plan.tlp,
        planned_adapters: plan.adapters,
        guardrails: plan.guardrails,
        exports: ["PDF (TLP)", "HTML", "JSON", "CSV", "STIX 2.1"]
      }, null, 2);
    }
  }

  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-preset]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      if (inputEl) inputEl.value = btn.getAttribute("data-preset") || "";
      renderPlan();
    });
  });

  if (inputEl) {
    inputEl.addEventListener("input", renderPlan);
    renderPlan();
  }
})();
