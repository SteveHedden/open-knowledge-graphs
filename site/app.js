(function () {
  "use strict";

  const DATA_PATHS = {
    ontologies: ["./data/ontologies.json", "../data/ontologies.json"],
    software: ["./data/software.json", "../data/software.json"],
    controlledVocabularies: [
      "./data/controlled_vocabularies.json",
      "../data/controlled_vocabularies.json",
    ],
    pageQids: ["./data/page_qids.json", "../data/page_qids.json"],
    manifest: ["./data/manifest.json", "../data/manifest.json"],
    jobs: ["./data/jobs/jobs.json", "../data/jobs/jobs.json"],
    events: ["./data/catalog-events.json", "../data/catalog-events.json"],
  };

  let homepageHealth = {};
  let historicalResources = {};

  function hasUsableHomepage(item) {
    const qid = (item.wikidataId || "").split("/").pop();
    const historical = historicalResources[qid];
    if (historical && (item.homepage || "").trim() === historical.homepage) return false;
    return Boolean(item.homepage) && homepageHealth[item.homepage.trim()]?.status !== "unavailable";
  }

  let tagIndex = null;
  let tagSelections = {tools: [], activities: [], domains: []};

  const DEFAULT_STATE = {
    tab: "ontologies",
    q: "",
    category: "all",
    softwareType: "all",
    includeUnconfirmed: false,
    page: 1,
  };

  // A posting is unconfirmed when its source has not re-listed it for longer
  // than this. lastSeenAt is the last successful source run that included the
  // posting, so a source that stops refreshing ages its postings out of the
  // default view. Hiding is separate from retiring: the records stay in
  // jobs.json and appear when "Include unconfirmed postings" is on.
  const JOB_UNCONFIRMED_AFTER_DAYS = 14;

  function isUnconfirmedJob(record, now = new Date()) {
    const lastSeen = Date.parse(record.lastSeenAt || "");
    if (!Number.isFinite(lastSeen)) return false;
    return now.getTime() - lastSeen > JOB_UNCONFIRMED_AFTER_DAYS * 86400000;
  }

  let CATEGORY_OPTIONS = [{ id: "all", label: "All" }];
  let CATEGORY_IDS = new Set(["all"]);
  let CATEGORY_ID_TO_LABEL = new Map([["all", "All"]]);

  let SOFTWARE_TYPE_OPTIONS = [{ id: "all", label: "All" }];
  let SOFTWARE_TYPE_IDS = new Set(["all"]);
  let SOFTWARE_TYPE_ID_TO_LABEL = new Map([["all", "All"]]);

  const TAB_DEFAULT_SORT = {
    ontologies: { sort: "documentationScore", order: "desc" },
    software: { sort: "releaseDate", order: "desc" },
    jobs: { sort: "firstSeenAt", order: "desc" },
  };

  const SORT_FIELDS = {
    ontologies: new Set(["title", "types", "licenses", "partOf", "documentationScore", "releaseDate"]),
    software: new Set(["title", "licenses", "latestVersion", "releaseDate"]),
    jobs: new Set(["title", "employer", "location", "remote", "firstSeenAt", "datePosted", "salary"]),
  };

  const TABLE_BODY_IDS = {
    ontologies: "ontologies-table-body",
    software: "software-table-body",
    jobs: "jobs-table-body",
  };

  const CARD_CONTAINER_IDS = {
    ontologies: "ontologies-cards",
    software: "software-cards",
    jobs: "jobs-cards",
  };

  const COLUMN_COUNTS = {
    ontologies: 7,
    software: 6,
    jobs: 8,
  };

  const PANEL_IDS = {
    ontologies: "panel-ontologies",
    software: "panel-software",
    jobs: "panel-jobs",
  };

  const TAB_IDS = {
    ontologies: "tab-ontologies",
    software: "tab-software",
    jobs: "tab-jobs",
  };

  const TAB_ORDER = ["ontologies", "software", "jobs"];
  const PAGE_SIZE = 50;
  const RESPONSIVE_QUERY = "(max-width: 760px)";
  const SEARCH_DEBOUNCE_MS = 180;
  const MAX_TRACKED_QUERY_LENGTH = 64;

  const dom = {
    searchInput: document.getElementById("catalog-search"),
    resultsMeta: document.getElementById("results-meta"),
    pagination: document.getElementById("catalog-pagination"),
    previousPage: document.getElementById("previous-page"),
    nextPage: document.getElementById("next-page"),
    pageStatus: document.getElementById("page-status"),
    freshness: document.getElementById("catalog-freshness"),
    generationId: document.getElementById("generation-id"),
    lastUpdated: document.getElementById("last-updated"),
    tabs: Array.from(document.querySelectorAll('[role="tab"]')),
    panels: Array.from(document.querySelectorAll('[role="tabpanel"]')),
    sortButtons: Array.from(document.querySelectorAll(".sort-button")),
    categoryFilters: document.getElementById("ontology-category-filters"),
    categoryButtons: Array.from(
      document.querySelectorAll("#ontology-category-filters .category-pill")
    ),
    softwareTypeFilters: document.getElementById("software-type-filters"),
    softwareTypeButtons: Array.from(
      document.querySelectorAll("#software-type-filters .category-pill")
    ),
    jobFreshnessFilters: document.getElementById("job-freshness-filters"),
    includeUnconfirmedJobs: document.getElementById("include-unconfirmed-jobs"),
    unconfirmedJobsNote: document.getElementById("unconfirmed-jobs-note"),
    ontologiesTtlLink: document.querySelector('a[href$="ontologies.ttl"]'),
    softwareTtlLink: document.querySelector('a[href$="software.ttl"]'),
  };

  const store = {
    ontologies: [],
    software: [],
    jobs: [],
    loadStatus: { ontologies: "loading", software: "loading", jobs: "loading" },
    pageSlugs: { resource: {}, software: {} },
    manifest: null,
  };

  const responsiveMedia =
    typeof window.matchMedia === "function"
      ? window.matchMedia(RESPONSIVE_QUERY)
      : { matches: false };

  function licenseDisplayName(label) {
    return label === "Expat license" ? "MIT License" : label;
  }

  const CC_TERMS = { Attribution: "BY", ShareAlike: "SA", NonCommercial: "NC", NoDerivatives: "ND", NoDerivs: "ND" };
  const CC_LABEL = /^Creative Commons ((?:Attribution|ShareAlike|NonCommercial|NoDerivatives|NoDerivs)(?:-(?:Attribution|ShareAlike|NonCommercial|NoDerivatives|NoDerivs))*)(?: (\d\.\d))?(?: (?:International|Unported|Generic))?$/;

  // "Creative Commons Attribution 4.0 International" -> "CC BY 4.0". Ported
  // (jurisdiction) and other labels keep their full Wikidata name.
  function shortLicenseName(label) {
    const display = licenseDisplayName(label);
    if (display === "Creative Commons CC0 License") return "CC0";
    const match = CC_LABEL.exec(display);
    if (!match) return display;
    return ["CC", match[1].split("-").map(term => CC_TERMS[term]).join("-"), match[2]].filter(Boolean).join(" ");
  }

  function fillLicenseCell(cell, licenses) {
    cell.textContent = licenses.length ? licenses.map(shortLicenseName).join(", ") : "—";
    const full = licenses.map(licenseDisplayName).join(", ");
    if (full !== cell.textContent && licenses.length) cell.title = full;
  }

  function normalizeVocabularyOptions(rawEntries) {
    const options = [{ id: "all", label: "All" }];
    const seenIds = new Set(["all"]);
    const seenLabels = new Set(["All"]);
    if (!Array.isArray(rawEntries)) {
      return options;
    }
    rawEntries.forEach((entry) => {
      const id = typeof entry?.id === "string" ? entry.id.trim() : "";
      const label = typeof entry?.label === "string" ? entry.label.trim() : "";
      if (!id || !label || seenIds.has(id) || seenLabels.has(label)) {
        return;
      }
      seenIds.add(id);
      seenLabels.add(label);
      options.push({ id, label, iri: entry.iri, broader: entry.broader || [] });
    });
    return options;
  }

  function renderVocabularyButtons(container, options, dataAttribute) {
    const list = container?.querySelector(".category-pill-list");
    if (!list) {
      return [];
    }
    list.replaceChildren();
    const byIri = new Map(options.filter(entry => entry.iri).map(entry => [entry.iri, entry]));
    const children = new Map();
    options.forEach(entry => {
      const parent = entry.broader?.find(iri => byIri.has(iri));
      if (parent) {
        if (!children.has(parent)) children.set(parent, []);
        children.get(parent).push(entry);
      }
    });
    options.forEach(entry => {
      const descendants = children.get(entry.iri) || [];
      const parent = byIri.get(entry.broader?.find(iri => byIri.has(iri)));
      const button = document.createElement("button");
      button.className = `category-pill${entry.id === "all" ? " is-active" : ""}`;
      button.type = "button";
      button.setAttribute("aria-pressed", entry.id === "all" ? "true" : "false");
      button.dataset[dataAttribute] = entry.id;
      button.textContent = entry.label;
      const context = `${entry.label}${descendants.length ? ", including subcategories" : ""}${parent ? `, within ${parent.label}` : ""}`;
      button.setAttribute("aria-label", context);
      button.setAttribute("title", context);
      list.appendChild(button);
    });
    return Array.from(list.querySelectorAll(".category-pill"));
  }

  function configureControlledVocabularies(payload) {
    CATEGORY_OPTIONS = normalizeVocabularyOptions(payload?.categories);
    SOFTWARE_TYPE_OPTIONS = normalizeVocabularyOptions(payload?.softwareTypes);

    CATEGORY_IDS = new Set(CATEGORY_OPTIONS.map((entry) => entry.id));
    CATEGORY_ID_TO_LABEL = new Map(CATEGORY_OPTIONS.map((entry) => [entry.id, entry.label]));
    SOFTWARE_TYPE_IDS = new Set(SOFTWARE_TYPE_OPTIONS.map((entry) => entry.id));
    SOFTWARE_TYPE_ID_TO_LABEL = new Map(
      SOFTWARE_TYPE_OPTIONS.map((entry) => [entry.id, entry.label])
    );

    dom.categoryButtons = renderVocabularyButtons(
      dom.categoryFilters,
      CATEGORY_OPTIONS,
      "category"
    );
    dom.softwareTypeButtons = renderVocabularyButtons(
      dom.softwareTypeFilters,
      SOFTWARE_TYPE_OPTIONS,
      "softwareType"
    );
  }

  function setFilterAvailability(available) {
    [dom.categoryFilters, dom.softwareTypeFilters].forEach((container) => {
      if (!container) {
        return;
      }
      container.classList.toggle("is-disabled", !available);
      container.setAttribute("aria-disabled", available ? "false" : "true");
      container.title = available ? "" : "Filters are unavailable for this catalog generation.";
    });
    [...dom.categoryButtons, ...dom.softwareTypeButtons].forEach((button) => {
      button.disabled = !available;
    });
  }

  let catalogBrowsing = new URLSearchParams(window.location.search).has("tab") || window.location.hash === "#catalog-results";
  let state = normalizeState(parseStateFromUrl());
  let lastTrackedSearchSignature = "";

  function debounce(fn, waitMs) {
    let timeoutId;
    return (...args) => {
      window.clearTimeout(timeoutId);
      timeoutId = window.setTimeout(() => fn(...args), waitMs);
    };
  }

  function trackAnalyticsEvent(eventName, payload = {}) {
    if (
      !window.umami ||
      typeof window.umami.track !== "function" ||
      typeof eventName !== "string" ||
      !eventName
    ) {
      return;
    }

    try {
      window.umami.track(eventName, payload);
    } catch (error) {
      console.warn("Analytics event failed", error);
    }
  }

  function sanitizeSearchQuery(rawValue) {
    if (typeof rawValue !== "string") {
      return "";
    }
    return rawValue
      .trim()
      .toLowerCase()
      .replace(/\s+/g, " ")
      .replace(/[^a-z0-9 _-]/g, "")
      .slice(0, MAX_TRACKED_QUERY_LENGTH);
  }

  function isPotentiallySensitiveQuery(rawValue) {
    if (typeof rawValue !== "string") {
      return false;
    }
    const value = rawValue.trim().toLowerCase();
    if (!value) {
      return false;
    }
    const emailPattern = /\b[^\s@]+@[^\s@]+\.[^\s@]+\b/;
    const urlPattern = /\bhttps?:\/\/|\bwww\./;
    return emailPattern.test(value) || urlPattern.test(value);
  }

  function trackSearchQuery(rawValue) {
    const sanitized = sanitizeSearchQuery(rawValue);
    if (!sanitized) {
      lastTrackedSearchSignature = "";
      return;
    }

    const safeQuery = isPotentiallySensitiveQuery(rawValue) ? "[redacted]" : sanitized;
    const signature = `${state.tab}|${safeQuery}`;
    if (signature === lastTrackedSearchSignature) {
      return;
    }

    lastTrackedSearchSignature = signature;
    trackAnalyticsEvent("search_query", {
      tab: state.tab,
      query: safeQuery,
      queryLength: sanitized.length,
    });
  }

  function extractHost(value) {
    if (typeof value !== "string" || !value) {
      return "";
    }
    try {
      return new URL(value, window.location.href).hostname;
    } catch (error) {
      return "";
    }
  }

  function isValidTab(tab) {
    return tab === "ontologies" || tab === "software" || tab === "jobs";
  }

  function isValidOrder(order) {
    return order === "asc" || order === "desc";
  }

  function isSortAllowed(tab, sort) {
    const allowed = SORT_FIELDS[tab];
    return allowed ? sort === "relevance" || allowed.has(sort) : false;
  }

  function isValidCategoryId(categoryId) {
    return typeof categoryId === "string" && CATEGORY_IDS.has(categoryId);
  }

  function isValidSoftwareTypeId(softwareTypeId) {
    return typeof softwareTypeId === "string" && SOFTWARE_TYPE_IDS.has(softwareTypeId);
  }

  function parseStateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    return {
      tab: params.get("tab"),
      q: params.get("q"),
      category: params.get("category"),
      softwareType: params.get("softwareType"),
      unconfirmed: params.get("unconfirmed"),
      sort: params.get("sort"),
      order: params.get("order"),
      page: params.get("page"),
    };
  }

  function normalizeState(rawState) {
    const normalizedTab = isValidTab(rawState.tab) ? rawState.tab : DEFAULT_STATE.tab;
    const tabDefaults = TAB_DEFAULT_SORT[normalizedTab];
    const requestedSort = typeof rawState.sort === "string" ? rawState.sort : "";
    const requestedOrder = typeof rawState.order === "string" ? rawState.order : "";
    const requestedPage = Number.parseInt(String(rawState.page || ""), 10);

    const normalized = {
      tab: normalizedTab,
      q: String(rawState.q || ""),
      category: isValidCategoryId(rawState.category)
        ? rawState.category
        : DEFAULT_STATE.category,
      softwareType: isValidSoftwareTypeId(rawState.softwareType)
        ? rawState.softwareType
        : DEFAULT_STATE.softwareType,
      includeUnconfirmed: rawState.includeUnconfirmed === true || rawState.unconfirmed === "include",
      sort: requestedSort,
      order: requestedOrder,
      page: Number.isInteger(requestedPage) && requestedPage > 0 ? requestedPage : 1,
    };

    if (!normalized.sort || !isSortAllowed(normalized.tab, normalized.sort) ||
        (normalized.sort === "relevance" && !normalized.q.trim())) {
      normalized.sort = normalized.q.trim() ? "relevance" : tabDefaults.sort;
      normalized.order = normalized.q.trim() ? "desc" : tabDefaults.order;
    } else if (!isValidOrder(normalized.order)) {
      normalized.order = "asc";
    }

    return normalized;
  }

  function updateUrlFromState(historyAction = "replace") {
    const params = new URLSearchParams();
    params.set("tab", state.tab);
    params.set("q", state.q);
    params.set("category", state.category);
    params.set("softwareType", state.softwareType);
    if (state.includeUnconfirmed) params.set("unconfirmed", "include");
    params.set("sort", state.sort);
    params.set("order", state.order);
    params.set("page", String(state.page));

    for (const dim of ["tools", "activities", "domains"]) for (const id of tagSelections[dim]) params.append(dim, id);
    const nextQuery = params.toString();
    const nextUrl = nextQuery
      ? `${window.location.pathname}?${nextQuery}`
      : window.location.pathname;
    const method = historyAction === "push" ? "pushState" : "replaceState";
    window.history[method]({}, "", nextUrl);
  }

  async function fetchJsonWithFallback(paths, options = {}) {
    let lastError = null;

    for (const path of paths) {
      try {
        const response = await window.fetch(path, {
          ...options,
          headers: { Accept: "application/json" },
        });
        if (!response.ok) {
          lastError = new Error(`Request failed (${response.status}) for ${path}`);
          continue;
        }
        return { path, payload: await response.json() };
      } catch (error) {
        lastError = error;
      }
    }

    throw lastError || new Error("Unable to fetch JSON payload");
  }

  function updateTtlLinksFromJsonPath(jsonPath) {
    const fromSiteFolder = jsonPath.startsWith("../");
    const prefix = fromSiteFolder ? "../data/" : "./data/";
    if (dom.ontologiesTtlLink) {
      dom.ontologiesTtlLink.setAttribute("href", `${prefix}ontologies.ttl`);
    }
    if (dom.softwareTtlLink) {
      dom.softwareTtlLink.setAttribute("href", `${prefix}software.ttl`);
    }
  }

  function normalizeItem(item) {
    const safeItem = { ...item };
    safeItem.types = Array.isArray(item.types) ? item.types : [];
    safeItem.licenses = Array.isArray(item.licenses) ? item.licenses : [];
    safeItem.programmingLanguages = Array.isArray(item.programmingLanguages)
      ? item.programmingLanguages
      : [];
    safeItem.creators = Array.isArray(item.creators) ? item.creators : [];
    safeItem.relatedTools = Array.isArray(item.relatedTools) ? item.relatedTools : [];
    safeItem.category = typeof item.category === "string" ? item.category.trim() : "";
    safeItem.softwareType =
      typeof item.softwareType === "string" ? item.softwareType.trim() : "";
    safeItem._searchText = buildSearchText(safeItem);
    return safeItem;
  }

  function getDetailPageUrl(item, tab) {
    const dataset = tab === "software" ? "software" : "resource";
    const qid = (item.wikidataId || "").split("/").pop();
    const slug = qid && store.pageSlugs[dataset][qid];
    if (!slug) return null;
    return `./${dataset}/${slug}/`;
  }

  function buildSearchText(item) {
    const creatorValues = item.creators.flatMap((creator) =>
      creator && typeof creator === "object"
        ? [creator.name, creator.wikidataId]
        : [creator]
    );
    const relatedValues = item.relatedTools.flatMap((related) =>
      related && typeof related === "object"
        ? [related.title, related.canonicalUrl]
        : [related]
    );
    const parts = [
      item.title,
      ...(Array.isArray(item.aliases) ? item.aliases : []),
      item.description,
      item.wikidataId,
      item.canonicalUrl,
      item.homepage,
      item.sourceRepo,
      item.namespaceURI,
      item.partOf,
      item.category,
      item.softwareType,
      item.latestVersion,
      item.releaseDate,
      ...(Array.isArray(item.types) ? item.types : []),
      ...(Array.isArray(item.licenses) ? item.licenses.flatMap(label => [label, shortLicenseName(label)]) : []),
      ...item.programmingLanguages,
      ...creatorValues,
      ...relatedValues,
    ];
    parts.push(...["tools", "activities", "domains"].flatMap(dim => (item.sharedTags?.[dim] || []).map(tag => tag.label)));
    return parts
      .filter((value) => typeof value === "string" && value.trim())
      .join(" ")
      .toLowerCase();
  }

  // remote is true / false / undefined and each means something different --
  // Himalayas/Jobicy/Remotive are remote-only boards (always true), Arbeitnow
  // reports a real remote/on-site flag, and Jooble only ever sets remote:true
  // when its location field literally says "Remote" and otherwise leaves it
  // unset. Never collapse false and undefined into one label.
  function jobRemoteLabel(item) {
    if (item.workplaceMode === "remote") return "Remote available";
    if (item.workplaceMode === "hybrid") return "Hybrid";
    if (item.workplaceMode === "onsite") return "On-site";
    return "Not reported";
  }

  // true (Remote available) sorts before false (On-site), which sorts before
  // undefined (not reported) -- an explicit "no" is still more informative
  // than no answer at all.
  function jobRemoteRank(item) {
    return { remote: 0, hybrid: 1, onsite: 2, unknown: 3 }[item.workplaceMode] ?? 3;
  }

  function jobSalaryLabel(item) {
    const value = item.combinedCompensation;
    if (value && typeof value === "object") {
      const formatter = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
      return `${value.currency} ${formatter.format(value.minValue)}–${formatter.format(value.maxValue)} annual combined compensation (base salary + target variable incentive)`;
    }
    return item.salary || "—";
  }

  // Normalizes a structured baseSalary to an annual-equivalent midpoint so
  // postings quoted on different cadences (annual vs monthly, etc.) rank
  // sensibly against each other. Does not attempt currency conversion --
  // every source observed so far reports USD only; a mixed-currency ranking
  // would need live FX rates, which is out of scope here.
  const SALARY_ANNUALIZE_MULTIPLIER = {
    annual: 1,
    yearly: 1,
    monthly: 12,
    weekly: 52,
    daily: 260,
    hourly: 2080,
  };

  function jobSalaryRank(item) {
    const baseSalary = item.combinedCompensation || item.baseSalary;
    if (!baseSalary || typeof baseSalary !== "object") {
      return null;
    }
    const min = Number(baseSalary.minValue);
    const max = Number(baseSalary.maxValue);
    const values = [min, max].filter((value) => Number.isFinite(value));
    if (!values.length) {
      return null;
    }
    const midpoint = values.reduce((sum, value) => sum + value, 0) / values.length;
    const unit = typeof baseSalary.unitText === "string" ? baseSalary.unitText.toLowerCase() : "";
    const multiplier = SALARY_ANNUALIZE_MULTIPLIER[unit] ?? 1;
    return midpoint * multiplier;
  }

  function normalizeJobItem(record) {
    const safeItem = { ...record };
    safeItem.catalogMentions = Array.isArray(record.catalogMentions)
      ? record.catalogMentions.filter(
          (mention) =>
            mention &&
            typeof mention === "object" &&
            typeof mention.title === "string" &&
            mention.title.trim() &&
            typeof mention.matchedPhrase === "string" &&
            mention.matchedPhrase.trim() &&
            typeof mention.canonicalUrl === "string" &&
            mention.canonicalUrl.trim()
        )
      : [];
    safeItem.workplaceMode = ["remote", "hybrid", "onsite", "unknown"].includes(record.workplaceMode)
      ? record.workplaceMode
      : record.remote === true ? "remote"
      : record.remote === false && Object.prototype.hasOwnProperty.call(record, "remote") ? "onsite"
      : "unknown";
    safeItem.jobTags = Array.isArray(record.jobTags)
      ? record.jobTags.filter((tag) => tag && typeof tag.label === "string" && typeof tag.matchedPhrase === "string")
      : [];
    safeItem.unconfirmed = isUnconfirmedJob(record);
    safeItem._searchText = buildJobSearchText(safeItem);
    return safeItem;
  }

  function buildJobSearchText(item) {
    const parts = [
      item.title,
      item.description,
      item.hiringOrganization,
      item.location,
      item.sourceName,
      item.salary,
    ];
    parts.push(...["tools", "activities", "domains"].flatMap(dim => (item.sharedTags?.[dim] || []).map(tag => tag.label)));
    return parts
      .filter((value) => typeof value === "string" && value.trim())
      .join(" ")
      .toLowerCase();
  }

  function formatDate(dateInput) {
    if (!dateInput) {
      return "";
    }
    if (/^\d{4}$/.test(dateInput)) return dateInput;
    if (/^\d{4}-\d{2}$/.test(dateInput)) {
      return new Date(`${dateInput}-01T00:00:00Z`).toLocaleDateString(undefined, {
        year: "numeric", month: "short", timeZone: "UTC",
      });
    }
    const parsed = new Date(dateInput);
    if (Number.isNaN(parsed.getTime())) {
      return String(dateInput);
    }
    return parsed.toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  }

  function formatDateTime(dateInput) {
    const parsed = new Date(dateInput);
    if (Number.isNaN(parsed.getTime())) {
      return String(dateInput);
    }
    return parsed.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function setFreshnessMetadata(manifest) {
    const generationId = typeof manifest?.generationId === "string" ? manifest.generationId : "";
    const sourceRetrievedAt =
      typeof manifest?.sourceRetrievedAt === "string" ? manifest.sourceRetrievedAt : "";
    if (!generationId || !sourceRetrievedAt || Number.isNaN(Date.parse(sourceRetrievedAt))) {
      store.manifest = null;
      if (dom.freshness) {
        dom.freshness.hidden = true;
      }
      return;
    }
    store.manifest = { generationId, sourceRetrievedAt };
    if (dom.generationId) {
      dom.generationId.textContent = generationId;
    }
    if (dom.lastUpdated) {
      dom.lastUpdated.textContent = formatDateTime(sourceRetrievedAt);
      dom.lastUpdated.setAttribute("datetime", sourceRetrievedAt);
    }
    if (dom.freshness) {
      dom.freshness.hidden = false;
    }
  }

  function itemSortValue(item, key) {
    if (key === "documentationScore") {
      const hasHomepage = item.homepage ? 2 : 0;
      const hasSourceRepo = item.sourceRepo ? 2 : 0;
      const hasLicense = Array.isArray(item.licenses) && item.licenses.length ? 1 : 0;
      return hasHomepage + hasSourceRepo + hasLicense;
    }
    if (key === "types") {
      return Array.isArray(item.types) && item.types.length ? item.types.join(", ") : "";
    }
    if (key === "licenses") {
      return Array.isArray(item.licenses) && item.licenses.length ? item.licenses.map(licenseDisplayName).join(", ") : "";
    }
    if (key === "employer") {
      return item.hiringOrganization || "";
    }
    if (key === "remote") {
      return jobRemoteRank(item);
    }
    if (key === "salary") {
      const rank = jobSalaryRank(item);
      return rank === null ? "" : rank;
    }
    return item[key] || "";
  }

  function isMissingSortValue(value) {
    if (Array.isArray(value)) {
      return value.length === 0;
    }
    return value === null || value === undefined || String(value).trim() === "";
  }

  function compareValues(aValue, bValue, key) {
    if (key === "documentationScore" || key === "remote" || key === "salary") {
      return Number(aValue) - Number(bValue);
    }
    if (key === "releaseDate" || key === "datePosted" || key === "firstSeenAt") {
      const aTime = Date.parse(String(aValue));
      const bTime = Date.parse(String(bValue));
      return aTime - bTime;
    }

    return String(aValue).localeCompare(String(bValue), undefined, {
      numeric: true,
      sensitivity: "base",
    });
  }

  function normalizedSearchText(value) {
    return String(value || "").toLowerCase().trim().replace(/\s+/g, " ");
  }

  function searchRelevance(item, query) {
    const terms = query.split(" ");
    const names = [item.title, ...(Array.isArray(item.aliases) ? item.aliases : [])]
      .map(normalizedSearchText).filter(Boolean);
    if (names.some(name => name === query)) return 5;
    if (names.some(name => name.includes(query))) return 4;
    if (names.some(name => terms.every(term => name.includes(term)))) return 3;
    const description = normalizedSearchText(item.description);
    if (terms.every(term => description.includes(term))) return 2;
    return 1; // Matches in other indexed metadata remain discoverable.
  }

  function searchState(rawValue) {
    return { ...state, q: rawValue, sort: "relevance", order: "desc", page: 1 };
  }

  function sortItems(items) {
    const sorted = [...items];
    const { sort, order } = state;

    if (sort === "relevance") {
      const query = normalizedSearchText(state.q);
      const scores = new Map(items.map(item => [item, searchRelevance(item, query)]));
      return sorted.sort((a, b) => scores.get(b) - scores.get(a) ||
        String(a.title).localeCompare(String(b.title), undefined, { numeric: true, sensitivity: "base" }) ||
        String(a.wikidataId || a.id || a.canonicalUrl || "").localeCompare(
          String(b.wikidataId || b.id || b.canonicalUrl || "")));
    }

    sorted.sort((a, b) => {
      const aValue = itemSortValue(a, sort);
      const bValue = itemSortValue(b, sort);
      const aMissing = isMissingSortValue(aValue);
      const bMissing = isMissingSortValue(bValue);

      if (aMissing && bMissing) {
        return String(a.title).localeCompare(String(b.title), undefined, {
          numeric: true,
          sensitivity: "base",
        });
      }
      if (aMissing) {
        return 1;
      }
      if (bMissing) {
        return -1;
      }

      const compared = compareValues(aValue, bValue, sort);
      if (compared === 0) {
        return String(a.title).localeCompare(String(b.title), undefined, {
          numeric: true,
          sensitivity: "base",
        });
      }
      return order === "desc" ? -compared : compared;
    });

    return sorted;
  }

  function filterItems(allItems) {
    const items = state.tab === "jobs" && !state.includeUnconfirmed
      ? allItems.filter((item) => !item.unconfirmed)
      : allItems;
    const categoryFiltered =
      state.tab === "ontologies" && state.category !== DEFAULT_STATE.category
        ? items.filter((item) => {
            if (tagIndex && item.sharedTags) {
              const term = [...tagIndex.values()].find(t => t.dimension === "domains" && t.slug === state.category);
              return term ? globalThis.OKGTags.matches(item, {domains: [term.id]}, tagIndex) : false;
            }
            return item.category === CATEGORY_ID_TO_LABEL.get(state.category);
          })
        : items;

    const softwareTypeFiltered =
      state.tab === "software" && state.softwareType !== DEFAULT_STATE.softwareType
        ? categoryFiltered.filter(
            (item) => item.softwareType === SOFTWARE_TYPE_ID_TO_LABEL.get(state.softwareType)
          )
        : categoryFiltered;

    if (!state.q) {
      return softwareTypeFiltered;
    }
    const tokens = state.q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!tokens.length) {
      return softwareTypeFiltered;
    }
    return softwareTypeFiltered.filter((item) =>
      tokens.every((token) => item._searchText.includes(token))
    );
  }

  function getActiveItems() {
    const active = store[state.tab] || [];
    return sortItems(filterItems(active));
  }

  function paginateItems(items) {
    const totalPages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
    const page = Math.min(state.page, totalPages);
    if (page !== state.page) {
      state.page = page;
      updateUrlFromState("replace");
    }
    const start = (page - 1) * PAGE_SIZE;
    return {
      items: items.slice(start, start + PAGE_SIZE),
      page,
      totalPages,
      start,
    };
  }

  function isCardView() {
    return Boolean(responsiveMedia.matches);
  }

  function hasActiveCategoryFilter() {
    return state.tab === "ontologies" && state.category !== DEFAULT_STATE.category;
  }

  function hasActiveSoftwareTypeFilter() {
    return state.tab === "software" && state.softwareType !== DEFAULT_STATE.softwareType;
  }

  function clearChildren(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function createLink(href, text, analyticsData) {
    const link = document.createElement("a");
    link.href = href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = text;
    if (analyticsData && typeof analyticsData === "object") {
      link.dataset.trackOutbound = "true";
      if (typeof analyticsData.linkType === "string" && analyticsData.linkType) {
        link.dataset.linkType = analyticsData.linkType;
      }
      if (
        typeof analyticsData.resourceTitle === "string" &&
        analyticsData.resourceTitle
      ) {
        link.dataset.resourceTitle = analyticsData.resourceTitle;
      }
      if (typeof analyticsData.tab === "string" && analyticsData.tab) {
        link.dataset.tab = analyticsData.tab;
      }
    }
    return link;
  }

  function renderNoResultsTableRow(columnCount, message) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.className = "placeholder-cell";
    cell.colSpan = columnCount;
    cell.textContent = message;
    row.appendChild(cell);
    return row;
  }

  function renderOntologyRow(item) {
    const row = document.createElement("tr");
    row.dataset.record = "true";

    const titleCell = document.createElement("td");
    const detailUrl = getDetailPageUrl(item, "ontologies");
    if (detailUrl) {
      const link = document.createElement("a");
      link.href = detailUrl;
      link.textContent = item.title;
      titleCell.appendChild(link);
    } else {
      titleCell.textContent = item.title;
    }
    row.appendChild(titleCell);

    const descriptionCell = document.createElement("td");
    descriptionCell.className = "description-cell";
    descriptionCell.textContent = item.description || "—";
    row.appendChild(descriptionCell);

    const typeCell = document.createElement("td");
    typeCell.textContent = item.types.join(", ");
    row.appendChild(typeCell);

    const licenseCell = document.createElement("td");
    fillLicenseCell(licenseCell, item.licenses);
    row.appendChild(licenseCell);

    const partOfCell = document.createElement("td");
    partOfCell.textContent = item.partOf || "—";
    row.appendChild(partOfCell);

    const releaseCell = document.createElement("td");
    releaseCell.textContent = [item.latestVersion, item.releaseDate ? formatDate(item.releaseDate) : ""].filter(Boolean).join(" · ") || "—";
    row.appendChild(releaseCell);

    const linksCell = document.createElement("td");
    linksCell.className = "link-cell";
    linksCell.appendChild(
      createLink(item.wikidataId, "Wikidata", {
        linkType: "wikidata",
        resourceTitle: item.title,
        tab: "ontologies",
      })
    );
    if (hasUsableHomepage(item)) {
      const separator = document.createElement("span");
      separator.textContent = " | ";
      linksCell.appendChild(separator);
      linksCell.appendChild(
        createLink(item.homepage, "Website", {
          linkType: "homepage",
          resourceTitle: item.title,
          tab: "ontologies",
        })
      );
    }
    if (item.sourceRepo) {
      const separator = document.createElement("span");
      separator.textContent = " | ";
      linksCell.appendChild(separator);
      linksCell.appendChild(
        createLink(item.sourceRepo, "Source", {
          linkType: "source_repo",
          resourceTitle: item.title,
          tab: "ontologies",
        })
      );
    }
    row.appendChild(linksCell);

    return row;
  }

  function softwareVersionText(item) {
    if (!item.latestVersion) return "";
    return `${item.latestVersion}${item.releaseStatus === "prerelease" ? " (prerelease)" : ""}`;
  }

  function renderSoftwareRow(item) {
    const row = document.createElement("tr");
    row.dataset.record = "true";

    const titleCell = document.createElement("td");
    const detailUrl = getDetailPageUrl(item, "software");
    if (detailUrl) {
      const link = document.createElement("a");
      link.href = detailUrl;
      link.textContent = item.title;
      titleCell.appendChild(link);
    } else {
      titleCell.textContent = item.title;
    }
    row.appendChild(titleCell);

    const descriptionCell = document.createElement("td");
    descriptionCell.className = "description-cell";
    descriptionCell.textContent = item.description || "—";
    row.appendChild(descriptionCell);

    const licenseCell = document.createElement("td");
    fillLicenseCell(licenseCell, item.licenses);
    row.appendChild(licenseCell);

    const versionCell = document.createElement("td");
    versionCell.textContent = softwareVersionText(item) || "—";
    row.appendChild(versionCell);

    const dateCell = document.createElement("td");
    dateCell.textContent = item.releaseDate ? formatDate(item.releaseDate) : "—";
    row.appendChild(dateCell);

    const linksCell = document.createElement("td");
    linksCell.className = "link-cell";
    linksCell.appendChild(
      createLink(item.wikidataId, "Wikidata", {
        linkType: "wikidata",
        resourceTitle: item.title,
        tab: "software",
      })
    );
    if (hasUsableHomepage(item)) {
      const separator = document.createElement("span");
      separator.textContent = " | ";
      linksCell.appendChild(separator);
      linksCell.appendChild(
        createLink(item.homepage, "Website", {
          linkType: "homepage",
          resourceTitle: item.title,
          tab: "software",
        })
      );
    }
    if (item.sourceRepo) {
      const separator = document.createElement("span");
      separator.textContent = " | ";
      linksCell.appendChild(separator);
      linksCell.appendChild(
        createLink(item.sourceRepo, "Source", {
          linkType: "source_repo",
          resourceTitle: item.title,
          tab: "software",
        })
      );
    }
    row.appendChild(linksCell);

    return row;
  }

  function renderJobRow(item) {
    const row = document.createElement("tr");
    row.dataset.record = "true";

    const titleCell = document.createElement("td");
    titleCell.className = "job-title-cell";
    const titleText = document.createElement("span");
    titleText.className = "job-title-text";
    titleText.textContent = item.title;
    titleCell.appendChild(titleText);
    if (item.requisitionStatus === "unresolved-duplicate-candidate" || item.requisitionScope === "reviewed-remote") {
      const provenance = document.createElement("small");
      provenance.className = "job-provenance";
      provenance.textContent = item.requisitionStatus === "unresolved-duplicate-candidate"
        ? "May repeat another ad; distinct opening unverified"
        : `One employer requisition · ${item.sourceOccurrenceCount || 1} source ads retained`;
      titleCell.appendChild(provenance);
    }
    if (item.unconfirmed) {
      const unconfirmed = document.createElement("small");
      unconfirmed.className = "job-provenance job-unconfirmed";
      unconfirmed.textContent = unconfirmedJobText(item);
      titleCell.appendChild(unconfirmed);
    }
    appendJobCatalogMentions(titleCell, item);
    appendJobTags(titleCell, item);
    row.appendChild(titleCell);

    const employerCell = document.createElement("td");
    employerCell.textContent = item.hiringOrganization || "—";
    row.appendChild(employerCell);

    const locationCell = document.createElement("td");
    locationCell.textContent = item.location || "—";
    row.appendChild(locationCell);

    const remoteCell = document.createElement("td");
    remoteCell.textContent = jobRemoteLabel(item);
    row.appendChild(remoteCell);

    const addedCell = document.createElement("td");
    addedCell.textContent = item.firstSeenAt ? formatDate(item.firstSeenAt) : "—";
    row.appendChild(addedCell);

    const postedCell = document.createElement("td");
    postedCell.textContent = item.datePosted ? formatDate(item.datePosted) : "—";
    if (!item.datePosted && item.sourceListedDate) {
      const listed = document.createElement("small");
      listed.className = "job-provenance";
      listed.textContent = `Aggregator listed ${formatDate(item.sourceListedDate)}`;
      postedCell.appendChild(listed);
    }
    row.appendChild(postedCell);

    const salaryCell = document.createElement("td");
    salaryCell.textContent = jobSalaryLabel(item);
    row.appendChild(salaryCell);

    const linksCell = document.createElement("td");
    linksCell.className = "link-cell";
    if (item.canonicalUrl) {
      linksCell.appendChild(
        createLink(item.canonicalUrl, "View posting", {
          linkType: "job_posting",
          resourceTitle: item.title,
          tab: "jobs",
        })
      );
      // For most sources canonicalUrl is always validated against the
      // source's own allowed host, so a separate attribution link would be
      // redundant. Arbeitnow is the one exception: its feed sometimes
      // supplies the employer's own listing URL instead of an arbeitnow.com
      // one (see the comment on canonical_url in arbeitnow_adapter.py), and
      // Arbeitnow's API terms require a link back to arbeitnow.com
      // regardless of where the posting itself links. Show a fallback
      // attribution link whenever the posting link doesn't already satisfy
      // that -- verified against real data: this affects roughly 1 in 300
      // current Arbeitnow postings, but it is a real per-source contractual
      // requirement, not a hypothetical.
      const canonicalHost = extractHost(item.canonicalUrl);
      const attributionHost = extractHost(item.sourceAttributionUrl);
      if (
        item.sourceAttributionUrl &&
        canonicalHost &&
        attributionHost &&
        canonicalHost !== attributionHost
      ) {
        const separator = document.createElement("span");
        separator.textContent = " | ";
        linksCell.appendChild(separator);
        linksCell.appendChild(
          createLink(
            item.sourceAttributionUrl,
            `Source: ${item.sourceName || "original board"}`,
            {
              linkType: "source_attribution",
              resourceTitle: item.title,
              tab: "jobs",
            }
          )
        );
      }
    } else {
      linksCell.textContent = "—";
    }
    row.appendChild(linksCell);

    return row;
  }

  function appendJobCatalogMentions(container, item) {
    if (item.sharedTags && globalThis.OKGTags) { globalThis.OKGTags.tagChips(container, item, document, new Set(Object.entries(store.pageSlugs).flatMap(([dataset, slugs]) => Object.values(slugs).map(slug => `https://openknowledgegraphs.com/${dataset}/${slug}/`)))); return; }
    if (!item.catalogMentions.length) {
      return;
    }
    const list = document.createElement("ul");
    list.className = "catalog-mentions";
    list.setAttribute("aria-label", "Catalog resources mentioned in this posting");
    item.catalogMentions.forEach((mention) => {
      const listItem = document.createElement("li");
      listItem.className = "catalog-mention-chip";
      const link = document.createElement("a");
      link.href = mention.canonicalUrl;
      link.textContent = mention.matchedPhrase;
      const typeLabel = mention.dataset === "software" ? "software" : "resource";
      const accessibleName =
        mention.matchedPhrase === mention.title
          ? `${mention.title}, ${typeLabel} catalog page`
          : `${mention.matchedPhrase}, ${mention.title}, ${typeLabel} catalog page`;
      link.setAttribute("aria-label", accessibleName);
      link.title = `${mention.title} — ${typeLabel} catalog page`;
      listItem.appendChild(link);
      list.appendChild(listItem);
    });
    container.appendChild(list);
  }

  function appendJobTags(container, item) {
    if (item.sharedTags && globalThis.OKGTags) return;
    const linkedTags = item.jobTags.filter(tag => tag.relatedCatalogPage);
    if (!linkedTags.length) return;
    const list = document.createElement("ul");
    list.className = "catalog-mentions";
    list.setAttribute("aria-label", "Job language tags");
    linkedTags.forEach((tag) => {
      const entry = document.createElement("li");
      entry.className = "catalog-mention-chip";
      if (tag.relatedCatalogPage) {
        const link = document.createElement("a");
        link.href = tag.relatedCatalogPage;
        link.textContent = tag.label;
        entry.appendChild(link);
      }
      list.appendChild(entry);
    });
    container.appendChild(list);
  }

  function appendCardMetaLine(card, label, value) {
    if (!value) {
      return;
    }
    const line = document.createElement("p");
    line.className = "card-row";
    const strong = document.createElement("strong");
    strong.textContent = `${label}: `;
    line.appendChild(strong);
    line.appendChild(document.createTextNode(value));
    card.appendChild(line);
  }

  function appendCardDescription(card, value) {
    if (!value) {
      return;
    }
    const description = document.createElement("p");
    description.className = "card-description";
    description.textContent = value;
    card.appendChild(description);
  }

  function renderOntologyCard(item) {
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.record = "true";

    const title = document.createElement("h3");
    const detailUrl = getDetailPageUrl(item, "ontologies");
    if (detailUrl) {
      const link = document.createElement("a");
      link.href = detailUrl;
      link.textContent = item.title;
      title.appendChild(link);
    } else {
      title.textContent = item.title;
    }
    card.appendChild(title);
    appendCardDescription(card, item.description || "");

    appendCardMetaLine(card, "Type", item.types.join(", "));
    appendCardMetaLine(
      card,
      "License",
      item.licenses.length ? item.licenses.map(licenseDisplayName).join(", ") : ""
    );
    appendCardMetaLine(card, "Part Of", item.partOf || "");
    appendCardMetaLine(card, "Version", softwareVersionText(item));
    appendCardMetaLine(card, "Released", item.releaseDate ? formatDate(item.releaseDate) : "");

    const links = document.createElement("p");
    links.className = "card-links";
    links.appendChild(
      createLink(item.wikidataId, "Wikidata", {
        linkType: "wikidata",
        resourceTitle: item.title,
        tab: "ontologies",
      })
    );
    if (hasUsableHomepage(item)) {
      links.appendChild(document.createTextNode(" | "));
      links.appendChild(
        createLink(item.homepage, "Website", {
          linkType: "homepage",
          resourceTitle: item.title,
          tab: "ontologies",
        })
      );
    }
    if (item.sourceRepo) {
      links.appendChild(document.createTextNode(" | "));
      links.appendChild(
        createLink(item.sourceRepo, "Source", {
          linkType: "source_repo",
          resourceTitle: item.title,
          tab: "ontologies",
        })
      );
    }
    card.appendChild(links);

    return card;
  }

  function renderSoftwareCard(item) {
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.record = "true";

    const title = document.createElement("h3");
    const detailUrl = getDetailPageUrl(item, "software");
    if (detailUrl) {
      const link = document.createElement("a");
      link.href = detailUrl;
      link.textContent = item.title;
      title.appendChild(link);
    } else {
      title.textContent = item.title;
    }
    card.appendChild(title);
    appendCardDescription(card, item.description || "");

    appendCardMetaLine(
      card,
      "License",
      item.licenses.length ? item.licenses.map(licenseDisplayName).join(", ") : ""
    );
    appendCardMetaLine(card, "Version", softwareVersionText(item));
    appendCardMetaLine(
      card,
      "Release Date",
      item.releaseDate ? formatDate(item.releaseDate) : ""
    );

    const links = document.createElement("p");
    links.className = "card-links";
    links.appendChild(
      createLink(item.wikidataId, "Wikidata", {
        linkType: "wikidata",
        resourceTitle: item.title,
        tab: "software",
      })
    );
    if (hasUsableHomepage(item)) {
      links.appendChild(document.createTextNode(" | "));
      links.appendChild(
        createLink(item.homepage, "Website", {
          linkType: "homepage",
          resourceTitle: item.title,
          tab: "software",
        })
      );
    }
    if (item.sourceRepo) {
      links.appendChild(document.createTextNode(" | "));
      links.appendChild(
        createLink(item.sourceRepo, "Source", {
          linkType: "source_repo",
          resourceTitle: item.title,
          tab: "software",
        })
      );
    }
    card.appendChild(links);

    return card;
  }

  function unconfirmedJobText(item) {
    return `Not confirmed by its source since ${formatDate(item.lastSeenAt)}; it may have closed`;
  }

  function renderJobCard(item) {
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.record = "true";

    const title = document.createElement("h3");
    title.textContent = item.title;
    card.appendChild(title);
    if (item.requisitionStatus === "unresolved-duplicate-candidate") {
      appendCardMetaLine(card, "Posting identity", "May repeat another ad; distinct opening unverified");
    } else if (item.requisitionScope === "reviewed-remote") {
      appendCardMetaLine(card, "Posting identity", `One employer requisition · ${item.sourceOccurrenceCount || 1} source ads retained`);
    }
    if (!item.datePosted && item.sourceListedDate) {
      appendCardMetaLine(card, "Aggregator listed", formatDate(item.sourceListedDate));
    }
    if (item.unconfirmed) {
      appendCardMetaLine(card, "Unconfirmed", unconfirmedJobText(item));
    }
    appendJobCatalogMentions(card, item);
    appendJobTags(card, item);

    appendCardMetaLine(card, "Employer", item.hiringOrganization || "");
    appendCardMetaLine(card, "Location", item.location || "");
    appendCardMetaLine(card, "Workplace", jobRemoteLabel(item));
    appendCardMetaLine(card, "Added to OKG", item.firstSeenAt ? formatDate(item.firstSeenAt) : "");
    appendCardMetaLine(
      card,
      "Posted",
      item.datePosted ? formatDate(item.datePosted) : ""
    );
    appendCardMetaLine(card, "Salary", jobSalaryLabel(item));

    const links = document.createElement("p");
    links.className = "card-links";
    if (item.canonicalUrl) {
      links.appendChild(
        createLink(item.canonicalUrl, "View posting", {
          linkType: "job_posting",
          resourceTitle: item.title,
          tab: "jobs",
        })
      );
      // See the matching comment in renderJobRow: Arbeitnow is the one
      // source whose canonicalUrl can point off arbeitnow.com, so it needs
      // a separate attribution link to satisfy its API terms.
      const canonicalHost = extractHost(item.canonicalUrl);
      const attributionHost = extractHost(item.sourceAttributionUrl);
      if (
        item.sourceAttributionUrl &&
        canonicalHost &&
        attributionHost &&
        canonicalHost !== attributionHost
      ) {
        links.appendChild(document.createTextNode(" | "));
        links.appendChild(
          createLink(
            item.sourceAttributionUrl,
            `Source: ${item.sourceName || "original board"}`,
            {
              linkType: "source_attribution",
              resourceTitle: item.title,
              tab: "jobs",
            }
          )
        );
      }
      card.appendChild(links);
    }

    return card;
  }

  function renderTable(items) {
    const tableBody = document.getElementById(TABLE_BODY_IDS[state.tab]);
    if (!tableBody) {
      return;
    }
    clearChildren(tableBody);

    if (items.length === 0) {
      const noResultsMessage =
        state.q || hasActiveCategoryFilter()
          ? "No matching resources for the current filters."
          : state.tab === "jobs"
          ? "No KG job postings are available right now."
          : "No resources available.";
      tableBody.appendChild(
        renderNoResultsTableRow(
          COLUMN_COUNTS[state.tab] || 6,
          noResultsMessage
        )
      );
      return;
    }

    const rowRenderer =
      state.tab === "ontologies"
        ? renderOntologyRow
        : state.tab === "jobs"
        ? renderJobRow
        : renderSoftwareRow;
    items.forEach((item) => {
      tableBody.appendChild(rowRenderer(item));
    });
  }

  function renderCards(items) {
    const cardContainer = document.getElementById(CARD_CONTAINER_IDS[state.tab]);
    if (!cardContainer) {
      return;
    }

    clearChildren(cardContainer);

    if (items.length === 0) {
      const placeholder = document.createElement("article");
      placeholder.className = "card card-placeholder";
      const heading = document.createElement("h3");
      heading.textContent =
        state.q || hasActiveCategoryFilter()
          ? "No matching resources for the current filters."
          : "No resources available.";
      placeholder.appendChild(heading);
      cardContainer.appendChild(placeholder);
      return;
    }

    const cardRenderer =
      state.tab === "ontologies"
        ? renderOntologyCard
        : state.tab === "jobs"
        ? renderJobCard
        : renderSoftwareCard;
    items.forEach((item) => {
      cardContainer.appendChild(cardRenderer(item));
    });
  }

  function clearAllPresentations() {
    TAB_ORDER.forEach((tabName) => {
      const tableBody = document.getElementById(TABLE_BODY_IDS[tabName]);
      const cardContainer = document.getElementById(CARD_CONTAINER_IDS[tabName]);
      if (tableBody) {
        clearChildren(tableBody);
      }
      if (cardContainer) {
        clearChildren(cardContainer);
      }
    });
  }

  function updateResultsMeta(pageInfo, matchingCount, totalCount) {
    const label =
      state.tab === "ontologies"
        ? "resources"
        : state.tab === "jobs"
        ? "job postings"
        : "software entries";
    const firstShown = matchingCount ? pageInfo.start + 1 : 0;
    const lastShown = pageInfo.start + pageInfo.items.length;
    const rangeText =
      firstShown === lastShown
        ? firstShown.toLocaleString()
        : `${firstShown.toLocaleString()}–${lastShown.toLocaleString()}`;
    const matchingText = matchingCount.toLocaleString();
    const totalText = totalCount.toLocaleString();
    const queryText = state.q ? ` for "${state.q}"` : "";
    const categoryText =
      hasActiveCategoryFilter() && CATEGORY_ID_TO_LABEL.has(state.category)
        ? ` in ${CATEGORY_ID_TO_LABEL.get(state.category)}`
        : hasActiveSoftwareTypeFilter() && SOFTWARE_TYPE_ID_TO_LABEL.has(state.softwareType)
        ? ` in ${SOFTWARE_TYPE_ID_TO_LABEL.get(state.softwareType)}`
        : "";
    const catalogText = matchingCount === totalCount ? "" : ` (${totalText} total)`;
    const rankingText = state.sort === "relevance" ? " Sorted by relevance." : "";
    dom.resultsMeta.textContent = `Showing ${rangeText} of ${matchingText} ${label}${categoryText}${queryText}${catalogText}.${rankingText}`;
  }

  function updatePagination(pageInfo, matchingCount) {
    if (!dom.pagination || !dom.previousPage || !dom.nextPage || !dom.pageStatus) {
      return;
    }
    dom.pagination.hidden = matchingCount === 0;
    dom.previousPage.disabled = pageInfo.page <= 1;
    dom.nextPage.disabled = pageInfo.page >= pageInfo.totalPages;
    dom.pageStatus.textContent = `Page ${pageInfo.page.toLocaleString()} of ${pageInfo.totalPages.toLocaleString()}`;
  }

  function updateTabUi() {
    TAB_ORDER.forEach((tabName) => {
      const tabButton = document.getElementById(TAB_IDS[tabName]);
      const panel = document.getElementById(PANEL_IDS[tabName]);
      const isActive = tabName === state.tab;

      if (!tabButton || !panel) {
        return;
      }

      tabButton.classList.toggle("is-active", isActive);
      tabButton.setAttribute("aria-selected", isActive ? "true" : "false");
      tabButton.setAttribute("tabindex", isActive ? "0" : "-1");
      panel.hidden = !isActive;
    });
  }

  function updateCategoryUi() {
    const isOntologyTab = state.tab === "ontologies";
    if (dom.categoryFilters) {
      dom.categoryFilters.hidden = !isOntologyTab;
    }

    dom.categoryButtons.forEach((button) => {
      const categoryId = button.dataset.category;
      const isActive = isOntologyTab && categoryId === state.category;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  function updateSoftwareTypeUi() {
    const isSoftwareTab = state.tab === "software";
    if (dom.softwareTypeFilters) {
      dom.softwareTypeFilters.hidden = !isSoftwareTab;
    }

    dom.softwareTypeButtons.forEach((button) => {
      const softwareTypeId = button.dataset.softwareType;
      const isActive = isSoftwareTab && softwareTypeId === state.softwareType;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  function updateJobFreshnessUi() {
    const isJobsTab = state.tab === "jobs";
    if (dom.jobFreshnessFilters) {
      dom.jobFreshnessFilters.hidden = !isJobsTab;
    }
    if (dom.includeUnconfirmedJobs) {
      dom.includeUnconfirmedJobs.checked = state.includeUnconfirmed;
    }
    if (dom.unconfirmedJobsNote) {
      const count = store.jobs.filter((item) => item.unconfirmed).length;
      const one = count === 1;
      const hidden = state.includeUnconfirmed ? "" : one ? " and is hidden" : " and are hidden";
      dom.unconfirmedJobsNote.textContent = count
        ? `${count.toLocaleString()} ${one ? "posting has" : "postings have"} not been confirmed by ${one ? "its" : "their"} source in the last ${JOB_UNCONFIRMED_AFTER_DAYS} days${hidden}.`
        : "";
    }
  }

  function updateSortUi() {
    dom.sortButtons.forEach((button) => {
      const panel = button.closest("[data-panel]");
      if (!panel) {
        return;
      }
      const isPanelActive = panel.getAttribute("data-panel") === state.tab;
      const isActiveSort = isPanelActive && button.dataset.sort === state.sort;
      const header = button.closest("th");

      button.classList.toggle("is-active", isActiveSort);

      if (isActiveSort) {
        button.dataset.order = state.order;
        if (header) {
          header.setAttribute(
            "aria-sort",
            state.order === "asc" ? "ascending" : "descending"
          );
        }
      } else {
        button.removeAttribute("data-order");
        if (header) {
          header.setAttribute("aria-sort", "none");
        }
      }
    });
  }

  function shouldRenderCards() {
    return isCardView();
  }

  function render() {
    clearAllPresentations();
    updateTabUi();
    updateCategoryUi();
    updateSoftwareTypeUi();
    updateJobFreshnessUi();
    updateSortUi();

    const allItems = store[state.tab] || [];
    if (store.loadStatus[state.tab] === "error") {
      const message =
        state.tab === "ontologies"
          ? "Unable to load ontologies and vocabularies. The rest of the catalog remains available."
          : state.tab === "jobs"
          ? "Unable to load KG job postings. The rest of the catalog remains available."
          : "Unable to load software. The rest of the catalog remains available.";
      if (shouldRenderCards()) {
        renderCards([]);
      } else {
        renderTable([]);
      }
      dom.resultsMeta.textContent = message;
      if (dom.pagination) {
        dom.pagination.hidden = true;
      }
      return;
    }

    const matchingItems = getActiveItems();
    const pageInfo = paginateItems(matchingItems);
    if (shouldRenderCards()) {
      renderCards(pageInfo.items);
    } else {
      renderTable(pageInfo.items);
    }
    updateResultsMeta(pageInfo, matchingItems.length, allItems.length);
    updatePagination(pageInfo, matchingItems.length);
  }

  function setLoadingState() {
    dom.resultsMeta.textContent = "Loading catalog data...";
  }

  function syncSearchInput() {
    const activity = document.getElementById("recent-activity");
    if (activity) activity.hidden = catalogBrowsing || Boolean(state.q.trim());
    if (dom.searchInput) {
      dom.searchInput.value = state.q;
    }
  }

  function applyState(nextState, historyAction = "push") {
    state = normalizeState(nextState);
    syncSearchInput();
    if (historyAction !== "none") {
      updateUrlFromState(historyAction);
    }
    render();
  }

  function toggleSort(sortKey) {
    const nextState = { ...state, page: 1 };
    const previousSort = state.sort;
    const previousOrder = state.order;
    if (nextState.sort === sortKey) {
      nextState.order = nextState.order === "asc" ? "desc" : "asc";
    } else {
      nextState.sort = sortKey;
      nextState.order = "asc";
    }
    const normalizedNextState = normalizeState(nextState);
    applyState(normalizedNextState);
    trackAnalyticsEvent("sort_change", {
      tab: normalizedNextState.tab,
      sort: normalizedNextState.sort,
      order: normalizedNextState.order,
      previousSort,
      previousOrder,
    });
  }

  function switchTab(nextTab) {
    if (!isValidTab(nextTab)) return;
    catalogBrowsing = true;
    syncSearchInput();
    if (nextTab === state.tab) return;
    const previousTab = state.tab;
    const nextState = { ...state, tab: nextTab, page: 1 };
    if (!isSortAllowed(nextState.tab, nextState.sort)) {
      nextState.sort = nextState.q.trim() ? "relevance" : TAB_DEFAULT_SORT[nextState.tab].sort;
      nextState.order = nextState.q.trim() ? "desc" : TAB_DEFAULT_SORT[nextState.tab].order;
    }
    applyState(nextState);
    trackAnalyticsEvent("tab_switch", {
      fromTab: previousTab,
      toTab: nextTab,
    });
  }

  function moveTabFocus(currentTab, direction) {
    const currentIndex = TAB_ORDER.indexOf(currentTab);
    if (currentIndex === -1) {
      return;
    }
    const nextIndex = (currentIndex + direction + TAB_ORDER.length) % TAB_ORDER.length;
    const nextTab = TAB_ORDER[nextIndex];
    switchTab(nextTab);
    const targetButton = document.getElementById(TAB_IDS[nextTab]);
    if (targetButton) {
      targetButton.focus();
    }
  }

  function bindEvents() {
    dom.tabs.forEach((tabButton) => {
      tabButton.addEventListener("click", () => {
        const nextTab = tabButton.dataset.tab;
        if (nextTab) {
          switchTab(nextTab);
        }
      });

      tabButton.addEventListener("keydown", (event) => {
        const currentTab = tabButton.dataset.tab;
        if (!currentTab) {
          return;
        }

        if (event.key === "ArrowRight") {
          event.preventDefault();
          moveTabFocus(currentTab, 1);
          return;
        }
        if (event.key === "ArrowLeft") {
          event.preventDefault();
          moveTabFocus(currentTab, -1);
          return;
        }
        if (event.key === "Home") {
          event.preventDefault();
          switchTab(TAB_ORDER[0]);
          const first = document.getElementById(TAB_IDS[TAB_ORDER[0]]);
          if (first) {
            first.focus();
          }
          return;
        }
        if (event.key === "End") {
          event.preventDefault();
          const lastTab = TAB_ORDER[TAB_ORDER.length - 1];
          switchTab(lastTab);
          const last = document.getElementById(TAB_IDS[lastTab]);
          if (last) {
            last.focus();
          }
        }
      });
    });

    dom.sortButtons.forEach((button) => {
      button.addEventListener("click", () => {
        const sortKey = button.dataset.sort;
        const panel = button.closest("[data-panel]");
        if (!sortKey || !panel) {
          return;
        }
        const panelTab = panel.getAttribute("data-panel");
        if (panelTab !== state.tab) {
          return;
        }
        if (!isSortAllowed(state.tab, sortKey)) {
          return;
        }
        toggleSort(sortKey);
      });
    });

    dom.categoryButtons.forEach((button) => {
      button.addEventListener("click", () => {
        const categoryId = button.dataset.category;
        if (!isValidCategoryId(categoryId)) {
          return;
        }
        if (categoryId === state.category) {
          return;
        }
        applyState({ ...state, category: categoryId, page: 1 });
        trackAnalyticsEvent("category_filter", {
          tab: state.tab,
          category: categoryId,
          categoryLabel: CATEGORY_ID_TO_LABEL.get(categoryId) || "Unknown",
        });
      });
    });

    dom.softwareTypeButtons.forEach((button) => {
      button.addEventListener("click", () => {
        const softwareTypeId = button.dataset.softwareType;
        if (!isValidSoftwareTypeId(softwareTypeId)) {
          return;
        }
        if (softwareTypeId === state.softwareType) {
          return;
        }
        applyState({ ...state, softwareType: softwareTypeId, page: 1 });
        trackAnalyticsEvent("software_type_filter", {
          tab: state.tab,
          softwareType: softwareTypeId,
          softwareTypeLabel: SOFTWARE_TYPE_ID_TO_LABEL.get(softwareTypeId) || "Unknown",
        });
      });
    });

    if (dom.includeUnconfirmedJobs) {
      dom.includeUnconfirmedJobs.addEventListener("change", (event) => {
        const includeUnconfirmed = Boolean(event.target.checked);
        if (includeUnconfirmed === state.includeUnconfirmed) {
          return;
        }
        applyState({ ...state, includeUnconfirmed, page: 1 });
        trackAnalyticsEvent("job_freshness_filter", { tab: state.tab, includeUnconfirmed });
      });
    }

    const searchForm = document.getElementById("catalog-search-form");
    if (searchForm) {
      searchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        applyState(searchState(dom.searchInput.value));
        document.getElementById("catalog-results")?.scrollIntoView({ block: "start" });
      });
    }

    if (dom.searchInput) {
      const debounced = debounce((rawValue) => {
        applyState(searchState(rawValue));
        trackSearchQuery(rawValue);
      }, SEARCH_DEBOUNCE_MS);

      dom.searchInput.addEventListener("input", (event) => {
        const target = event.target;
        debounced(target.value);
      });
    }

    if (dom.previousPage) {
      dom.previousPage.addEventListener("click", () => {
        if (state.page > 1) {
          applyState({ ...state, page: state.page - 1 });
        }
      });
    }

    if (dom.nextPage) {
      dom.nextPage.addEventListener("click", () => {
        const matchingCount = getActiveItems().length;
        const totalPages = Math.max(1, Math.ceil(matchingCount / PAGE_SIZE));
        if (state.page < totalPages) {
          applyState({ ...state, page: state.page + 1 });
        }
      });
    }

    document.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof Element)) {
        return;
      }

      const link = target.closest('a[data-track-outbound="true"]');
      if (!link) {
        return;
      }

      const href = link.getAttribute("href") || "";
      if (!/^https?:\/\//i.test(href)) {
        return;
      }

      trackAnalyticsEvent("outbound_link_click", {
        tab: link.dataset.tab || state.tab,
        linkType: link.dataset.linkType || "external",
        destinationHost: extractHost(href),
        resourceTitle: (link.dataset.resourceTitle || "").slice(0, 120),
      });
    });

    window.addEventListener("popstate", () => {
      catalogBrowsing = new URLSearchParams(window.location.search).has("tab") || window.location.hash === "#catalog-results";
      if (tagIndex) {
        tagSelections = globalThis.OKGTags.selections(new URLSearchParams(window.location.search));
        for (const dim of globalThis.OKGTags.dimensions) {
          const select = document.getElementById(`shared-${dim}`);
          if (select) for (const option of select.options) option.selected = tagSelections[dim].includes(option.value);
        }
      }
      applyState(parseStateFromUrl(), "none");
    });

    const rebuildResponsivePresentation = () => render();
    if (typeof responsiveMedia.addEventListener === "function") {
      responsiveMedia.addEventListener("change", rebuildResponsivePresentation);
    } else if (typeof responsiveMedia.addListener === "function") {
      responsiveMedia.addListener(rebuildResponsivePresentation);
    }
  }

  // Rank by the supported date, never the time OKG fetched an event.
  // Coarse dates enter the window only once their full period has elapsed.
  function activityDateEnd(value) {
    if (typeof value !== "string" || !/^\d{4}(-\d{2})?(-\d{2})?$/.test(value)) return NaN;
    const parts = value.split("-").map(Number);
    const [year, month = 12, day] = parts;
    if (month < 1 || month > 12) return NaN;
    const end = day === undefined
      ? Date.UTC(year, month, 0)
      : Date.UTC(year, month - 1, day);
    if (day !== undefined && new Date(end).toISOString().slice(0, 10) !== value) return NaN;
    return end;
  }

  function selectRecentActivity(entries, now = new Date()) {
    const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    const cutoff = today - 90 * 86400000;
    const seen = new Set();
    return entries.filter((entry) => {
      const date = activityDateEnd(entry.date);
      return entry.eligible === true && entry.title && entry.identity &&
        /^https?:\/\//.test(entry.url || "") && date >= cutoff && date <= today;
    }).sort((a, b) => activityDateEnd(b.date) - activityDateEnd(a.date) ||
      a.identity.localeCompare(b.identity) || a.type.localeCompare(b.type))
      .filter((entry) => {
        if (seen.has(entry.identity)) return false;
        seen.add(entry.identity);
        return true;
      }).slice(0, 5);
  }

  // Editorial selections are independent of catalog refreshes.
  let featured = { resources: [], software: [] };
  const FEATURED_BADGES = {
    popular: ["popular", "↗", "Popular"],
    metadata: ["metadata", "✎", "Metadata updated"],
    release: ["release", "✦", "New release"],
  };

  function renderFeaturedEntries(list, tab) {
    const software = tab === "software";
    const selections = software ? featured.software : featured.resources;
    const records = new Map(store[tab].map((item) =>
      [(item.wikidataId || "").split("/").pop(), item]));
    list.textContent = "";
    for (const selection of selections) {
      const qid = selection.qid;
      const item = records.get(qid);
      if (!item) continue;
      const li = document.createElement("li");
      const link = document.createElement("a");
      link.href = getDetailPageUrl(item, tab) || `https://www.wikidata.org/wiki/${qid}`;
      link.className = "activity-item";
      const title = document.createElement("span");
      title.className = "activity-title";
      title.textContent = item.title;
      link.appendChild(title);
      if (software) {
        const metadata = document.createElement("div");
        metadata.className = "activity-meta";
        if (item.latestVersion) {
          const version = document.createElement("p");
          version.className = "card-description";
          version.textContent = softwareVersionText(item);
          metadata.appendChild(version);
        }
        if (item.releaseDate && !Number.isNaN(activityDateEnd(item.releaseDate))) {
          const date = document.createElement("p");
          date.className = "card-description";
          date.appendChild(document.createTextNode("Released "));
          const time = document.createElement("time");
          time.setAttribute("datetime", item.releaseDate);
          time.textContent = formatDate(item.releaseDate);
          date.appendChild(time);
          metadata.appendChild(date);
        }
        link.appendChild(metadata);
      } else if (item.description) {
        const description = document.createElement("p");
        description.className = "card-description";
        description.textContent = item.description;
        link.appendChild(description);
      }
      const badge = FEATURED_BADGES[selection.badge];
      if (badge) {
        const signals = document.createElement("div");
        signals.className = "activity-signals";
        const label = document.createElement("span");
        label.className = `activity-signal activity-signal-${badge[0]}`;
        const symbol = document.createElement("span");
        symbol.setAttribute("aria-hidden", "true");
        symbol.textContent = badge[1];
        label.appendChild(symbol);
        label.appendChild(document.createTextNode(` ${badge[2]}`));
        signals.appendChild(label);
        link.appendChild(signals);
      }
      li.appendChild(link);
      list.appendChild(li);
    }
    if (!list.children.length) {
      const empty = document.createElement("li");
      empty.className = "card-description";
      empty.textContent = `Featured ${software ? "software" : "resources"} are temporarily unavailable.`;
      list.appendChild(empty);
    }
  }

  function renderRecentActivity(eventsResult) {
    const events = eventsResult.status === "fulfilled" && Array.isArray(eventsResult.value.payload?.events)
      ? eventsResult.value.payload.events : null;
    for (const tab of TAB_ORDER) {
      const list = document.getElementById(`new-${tab}`);
      if (!list) continue;
      if (tab === "ontologies" || tab === "software") {
        renderFeaturedEntries(list, tab);
        continue;
      }
      const jobs = tab === "jobs";
      const kind = tab === "software" ? "software" : "resource";
      const available = store.loadStatus[tab] === "ready" && (jobs || tab === "software" || events !== null);
      const records = new Map(store[tab].map((item) => [(item.wikidataId || "").split("/").pop(), item]));
      // Software still has legacy version/date projections without ledger events.
      // Display those same catalog release dates without inventing history events.
      // Never override an explicit ineligible event or structured release evidence.
      const releaseEvents = [...(events || [])];
      if (tab === "software") {
        const recorded = new Set(releaseEvents.filter((event) => event.kind === "software" && event.type === "release")
          .map((event) => (event.wikidataId || "").split("/").pop()));
        for (const item of store.software) {
          const qid = (item.wikidataId || "").split("/").pop();
          if (!recorded.has(qid) && !item.latestRelease && item.latestVersion && item.releaseDate) {
            releaseEvents.push({ kind: "software", type: "release", eligible: true,
              identity: `software/${qid}`, wikidataId: item.wikidataId,
              date: item.releaseDate, release: { version: item.latestVersion } });
          }
        }
      }
      const candidates = jobs ? store.jobs.map((job) => ({
        identity: job.canonicalUrl || job.id,
        title: job.title,
        url: job.canonicalUrl,
        date: job.datePosted,
        type: "job",
        eligible: job.classification === "qualified" && job.active !== false && !job.unconfirmed,
        context: [job.hiringOrganization, job.location].filter(Boolean).join(" · "),
      })) : releaseEvents.filter((event) => event.kind === kind &&
        event.type === "release" && records.has((event.wikidataId || "").split("/").pop()))
        .map((event) => {
          const item = records.get((event.wikidataId || "").split("/").pop());
          const qid = (item.wikidataId || "").split("/").pop();
          return { ...event, title: item.title,
            url: /^Q\d+$/.test(qid) ? `https://www.wikidata.org/wiki/${qid}` : "",
            detailUrl: getDetailPageUrl(item, tab),
            context: event.release?.version || item.latestVersion || "",
          };
        });
      const selected = selectRecentActivity(candidates);
      list.textContent = "";
      for (const entry of selected) {
        const li = document.createElement("li");
        const link = document.createElement("a");
        link.href = entry.detailUrl || entry.url;
        link.textContent = entry.title;
        link.className = "activity-item";
        link.title = entry.title;
        const title = document.createElement("span");
        title.className = "activity-title";
        title.textContent = entry.title;
        link.textContent = "";
        link.appendChild(title);
        li.appendChild(link);
        const metadata = document.createElement("div");
        metadata.className = "activity-meta";
        link.appendChild(metadata);
        if (entry.context) {
          const context = document.createElement("p");
          context.className = "card-description";
          context.textContent = entry.context;
          metadata.appendChild(context);
        }
        const date = document.createElement("p");
        date.className = "card-description";
        const label = entry.type === "job" ? "Posted" : "Released";
        date.appendChild(document.createTextNode(`${label} `));
        const time = document.createElement("time");
        time.setAttribute("datetime", entry.date);
        time.textContent = formatDate(entry.date);
        date.appendChild(time);
        metadata.appendChild(date);
        list.appendChild(li);
      }
      if (!selected.length) {
        const empty = document.createElement("li");
        empty.className = "card-description";
        empty.textContent = available ? "No recent activity in the past 90 days." : "Recent activity is temporarily unavailable.";
        list.appendChild(empty);
      }
    }
  }

  async function init() {
    setLoadingState();

    const [ontologyResult, softwareResult, vocabularyResult, qidResult, manifestResult, jobsResult, eventsResult, featuredResult] =
      await Promise.allSettled([
        fetchJsonWithFallback(DATA_PATHS.ontologies),
        fetchJsonWithFallback(DATA_PATHS.software),
        fetchJsonWithFallback(DATA_PATHS.controlledVocabularies),
        fetchJsonWithFallback(DATA_PATHS.pageQids),
        fetchJsonWithFallback(DATA_PATHS.manifest),
        // Jobs refresh independently of the catalog generation. Revalidate
        // its ETag on every page load so a previously cached snapshot cannot
        // survive a successful jobs publication.
        fetchJsonWithFallback(DATA_PATHS.jobs, { cache: "no-cache" }),
        fetchJsonWithFallback(DATA_PATHS.events),
        fetchJsonWithFallback(["./featured.json"], { cache: "no-cache" }),
      ]);

    if (featuredResult.status === "fulfilled") {
      const config = featuredResult.value.payload;
      for (const kind of ["resources", "software"]) {
        featured[kind] = Array.isArray(config?.[kind])
          ? config[kind].filter(entry => /^Q[1-9][0-9]*$/.test(entry?.qid)).slice(0, 5) : [];
      }
    }

    if (vocabularyResult.status === "fulfilled") {
      configureControlledVocabularies(vocabularyResult.value.payload);
      setFilterAvailability(true);
    } else {
      configureControlledVocabularies({ categories: [], softwareTypes: [] });
      setFilterAvailability(false);
      console.warn("Controlled vocabularies unavailable", vocabularyResult.reason);
    }

    for (const [tabName, result] of [
      ["ontologies", ontologyResult],
      ["software", softwareResult],
    ]) {
      if (result.status === "fulfilled" && Array.isArray(result.value.payload?.items)) {
        store[tabName] = result.value.payload.items.map(normalizeItem);
        store.loadStatus[tabName] = "ready";
      } else {
        store[tabName] = [];
        store.loadStatus[tabName] = "error";
        console.warn(`${tabName} catalog unavailable`, result.reason || "Invalid payload");
      }
    }

    const pathSource =
      ontologyResult.status === "fulfilled"
        ? ontologyResult.value.path
        : softwareResult.status === "fulfilled"
        ? softwareResult.value.path
        : null;
    if (pathSource) {
      updateTtlLinksFromJsonPath(pathSource);
    }

    if (qidResult.status === "fulfilled") {
      const slugs = qidResult.value.payload;
      homepageHealth = slugs?.homepageHealth || {};
      historicalResources = slugs?.historicalResources || {};
      store.pageSlugs.resource = slugs?.resource || {};
      store.pageSlugs.software = slugs?.software || {};
    } else {
      console.warn("Detail-page registry unavailable", qidResult.reason);
    }

    if (manifestResult.status === "fulfilled") {
      setFreshnessMetadata(manifestResult.value.payload);
    } else {
      setFreshnessMetadata(null);
      console.warn("Catalog freshness metadata unavailable", manifestResult.reason);
    }

    // jobs.json is a bare array of records (all classifications), not the
    // {items, generatedAt} shape ontologies/software use, so it needs its
    // own handling rather than joining the generic per-tab loop above.
    if (jobsResult.status === "fulfilled" && Array.isArray(jobsResult.value.payload)) {
      store.jobs = jobsResult.value.payload
        .filter((record) => record.active !== false && (!record.validThrough || record.validThrough.slice(0, 10) >= new Date().toISOString().slice(0, 10)) && (record.classification === "qualified" || record.classification === "review"))
        .map(normalizeJobItem);
      store.loadStatus.jobs = "ready";
    } else {
      store.jobs = [];
      store.loadStatus.jobs = "error";
      console.warn("jobs catalog unavailable", jobsResult.reason || "Invalid payload");
    }

    renderRecentActivity(eventsResult);

    if (globalThis.OKGTags) {
      try {
        const result = await fetchJsonWithFallback(["./data/tag-vocabularies.json", "../data/tag-vocabularies.json"]);
        tagIndex = globalThis.OKGTags.termIndex(result.payload);
        tagSelections = globalThis.OKGTags.selections(new URLSearchParams(window.location.search));
      } catch (error) { console.warn("Shared tag filters unavailable", error); }
    }
    state = normalizeState(parseStateFromUrl());
    bindEvents();
    // Render without rewriting the arrival URL: Umami counts history changes
    // as pageviews. User interactions still update the URL normally.
    applyState(state, "none");
  }

  init();
})();

// Progressively enhance the cover; the catalog works without this animation.
(() => {
 const stage = document.querySelector('.cover-stage');
 if (!stage) return;
 const cover = stage.querySelector('.cover-sticky');
 const reduced = matchMedia('(prefers-reduced-motion: reduce)');
 let pending = false;
 function paint() {
  pending = false;
  const distance = stage.offsetHeight - window.innerHeight;
  const progress = reduced.matches ? 0 : Math.max(0, Math.min(1, -stage.getBoundingClientRect().top / Math.max(1, distance)));
  cover.style.opacity = String(1 - progress);
  cover.style.transform = `translateY(${-progress * 65}px)`;
  cover.inert = progress > .95;
 }
 addEventListener('scroll', () => { if (!pending) { pending = true; requestAnimationFrame(paint); } }, {passive:true});
 addEventListener('resize', paint);
 reduced.addEventListener('change', paint);
 paint();
 stage.querySelector('.hero .button').addEventListener('click', event => {
  event.preventDefault();
  document.getElementById('catalog').scrollIntoView({behavior: reduced.matches ? 'instant' : 'smooth'});
  document.getElementById('catalog-search').focus({preventScroll:true});
 });
 // Existing shared search/filter URLs land directly at their results.
 if (location.search || location.hash === '#catalog-results') {
  document.getElementById('catalog').scrollIntoView({behavior:'instant'});
 }
})();
