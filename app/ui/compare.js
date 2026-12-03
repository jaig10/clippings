(() => {
  const get = id => document.getElementById(id);
  const engineName = key => ({
    fixture: "Controlled fixture", clips_kitty: "Clips Kitty", openshorts: "OpenShorts",
  })[key] || key;
  const sourceOption = source => [
    source.id, source.original_name + (source.category === "unknown" ? "" : " · " + source.category.replaceAll("_", " ")),
  ];
  const jsonRequest = (method, payload) => ({
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const make = (tag, value) => {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    return node;
  };
  const button = (label, action) => {
    const node = make("button", label);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  };
  function options(select, entries, preferred = select.value) {
    select.replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
    if (entries.some(([value]) => value === preferred)) select.value = preferred;
  }

  const orderedEngines = [];
  const picked = new Set();
  let clipsGeneration = 0;
  let evaluationGeneration = 0;
  const mode = get("job-mode");
  const primary = get("job-primary");
  const clipCards = get("clip-cards");
  const evaluationContent = get("evaluation-content");

  function updateMode() {
    const shadow = mode.value === "shadow";
    primary.hidden = !shadow;
    get("job-primary-label").hidden = !shadow;
    options(primary, orderedEngines.map(key => [key, engineName(key)]));
    get("job-order").hidden = mode.value !== "fallback";
    get("job-order").textContent = orderedEngines.length
      ? "Fallback order: " + orderedEngines.map(engineName).join(" → ")
      : "Select engines in your preferred fallback order.";
  }

  async function loadJobForm() {
    try {
      const [{ body: sources }, { body: engines }] = await Promise.all([api("/api/v1/sources"), api("/api/v1/engines")]);
      options(get("job-source"), sources.map(sourceOption));
      get("job-engines").replaceChildren(...engines.map(item => {
        const label = make("label");
        const input = make("input");
        input.type = "checkbox";
        input.checked = orderedEngines.includes(item.key);
        input.addEventListener("change", () => {
          if (input.checked) orderedEngines.push(item.key);
          else orderedEngines.splice(orderedEngines.indexOf(item.key), 1);
          updateMode();
        });
        label.append(input, engineName(item.key) + (item.enabled ? "" : " (disabled in settings)"));
        return label;
      }));
      updateMode();
    } catch (error) {
      get("job-action-status").textContent = error.message;
    }
  }
  mode.addEventListener("change", updateMode);
  get("queue-job").addEventListener("submit", async event => {
    event.preventDefault();
    const control = event.submitter;
    control.disabled = true;
    try {
      await api("/api/v1/jobs", jsonRequest("POST", {
        source_id: get("job-source").value, mode: mode.value, engines: orderedEngines,
        primary_engine: mode.value === "shadow" ? primary.value || null : null,
        fallback_order: mode.value === "fallback" ? orderedEngines : [],
      }));
      get("job-action-status").textContent = "Job queued.";
      await refreshJobs();
    } catch (error) {
      get("job-action-status").textContent = error.message;
    } finally {
      control.disabled = false;
    }
  });

  function video(url, label) {
    const node = make("video");
    node.controls = true;
    node.preload = "metadata";
    node.src = url;
    node.setAttribute("aria-label", label);
    return node;
  }
  function scoreForm(url, current) {
    const fields = {
      story: "Story and context", hook: "Opening hook", framing: "Framing and speaker visibility",
      captions: "Caption accuracy", ending: "Ending and payoff", editing: "Editing effort remaining",
    };
    const form = make("form");
    const rubric = make("div");
    rubric.className = "score-grid";
    for (const [key, labelText] of Object.entries(fields)) {
      const label = make("label", labelText);
      const input = make("input");
      input.type = "number";
      input.min = 0;
      input.max = 10;
      input.step = 1;
      input.name = key;
      input.value = current?.[key] ?? "";
      label.append(input);
      rubric.append(label);
    }
    const notesLabel = make("label", "Notes");
    const notes = make("textarea");
    notes.name = "notes";
    notes.maxLength = 4000;
    notes.value = current?.notes || "";
    notesLabel.append(notes);
    const decisionLabel = make("label", "Decision");
    const decision = make("select");
    decision.name = "decision";
    options(decision, ["unreviewed", "selected", "rejected", "maybe"].map(value => [value, value]), current?.decision);
    decisionLabel.append(decision);
    const feedback = make("p", scoreText(current));
    feedback.setAttribute("role", "status");
    const save = make("button", "Save evaluation");
    form.append(rubric, notesLabel, decisionLabel, save, feedback);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      save.disabled = true;
      const payload = { notes: notes.value, decision: decision.value };
      for (const key of Object.keys(fields)) {
        const value = form.elements.namedItem(key).value;
        payload[key] = value === "" ? null : Number(value);
      }
      try {
        const { body } = await api(url, jsonRequest("PUT", payload));
        feedback.textContent = "Saved. " + scoreText(body);
      } catch (error) {
        feedback.textContent = error.message;
      } finally {
        save.disabled = false;
      }
    });
    return form;
  }
  function scoreText(result) {
    return result?.weighted_score == null ? "Weighted score needs all six ratings." :
      "Weighted score: " + result.weighted_score.toFixed(2) + " / 10";
  }
  async function openEvaluation(clip) {
    const generation = ++evaluationGeneration;
    sessionStorage.removeItem("clippings-blind-review");
    evaluationContent.replaceChildren();
    location.hash = "evaluation";
    const root = "/api/v1/clips/" + encodeURIComponent(clip.id);
    try {
      const { body } = await api(root + "/evaluation");
      if (generation !== evaluationGeneration) return;
      get("evaluation-status").textContent = engineName(clip.engine_key);
      evaluationContent.append(make("h2", clip.title || "Clip evaluation"), video(root + "/media", "Clip playback"),
                               scoreForm(root + "/evaluation", body));
    } catch (error) {
      get("evaluation-status").textContent = error.message;
    }
  }
  function showReview(review) {
    ++evaluationGeneration;
    evaluationContent.replaceChildren();
    const route = "/api/v1/review-sessions/" + encodeURIComponent(review.id);
    get("evaluation-status").textContent = review.status === "ACTIVE" ? "Blind review" : "Engine identities revealed.";
    if (review.status === "ACTIVE") evaluationContent.append(button("Reveal engines", async () => {
      try {
        const { body } = await api(route + "/reveal", { method: "POST" });
        showReview(body);
      } catch (error) {
        get("evaluation-status").textContent = error.message;
      }
    }));
    const cards = make("div");
    cards.className = "clip-grid";
    for (const [index, item] of review.items.entries()) {
      const card = make("article");
      const label = "Candidate " + (index + 1);
      card.append(make("h2", label));
      if (review.status === "ACTIVE") {
        card.append(video(item.media_url, label), scoreForm(
          route + "/items/" + encodeURIComponent(item.label) + "/evaluation", item.evaluation));
      } else {
        card.append(make("p", engineName(item.engine_key)), make("p", scoreText(item.evaluation)));
      }
      cards.append(card);
    }
    evaluationContent.append(cards);
  }

  async function renderClips() {
    const generation = ++clipsGeneration;
    const source = get("clip-source").value;
    clipCards.replaceChildren();
    get("comparison-groups").replaceChildren();
    if (!source) {
      get("clip-status").textContent = "Register a source to see its clips.";
      return;
    }
    const sourceRoute = "/api/v1/sources/" + encodeURIComponent(source);
    try {
      const [{ body: clips }, { body: groups }, { body: jobs }] = await Promise.all([
        api(sourceRoute + "/clips"), api(sourceRoute + "/candidate-groups"), api(sourceRoute + "/jobs"),
      ]);
      if (generation !== clipsGeneration || location.hash !== "#clips") return;
      options(get("clip-job"), [["", "All jobs"], ...jobs.map(job => [
        job.id, job.mode + " · " + job.status + " · " + new Date(job.created_at).toLocaleString(),
      ])]);
      const job = get("clip-job").value;
      const shown = clips.filter(clip => !job || clip.job_id === job);
      const ids = new Set(shown.map(clip => clip.id));
      for (const id of picked) if (!ids.has(id)) picked.delete(id);
      get("start-blind").disabled = picked.size === 0;
      get("clip-status").textContent = shown.length ? "" : "No validated clips for this selection.";
      for (const [index, clip] of shown.entries()) {
        const card = make("article");
        const title = clip.title || "Clip " + (index + 1);
        const range = clip.source_start_seconds == null || clip.source_end_seconds == null ? "" :
          " · source " + clip.source_start_seconds.toFixed(1) + "–" + clip.source_end_seconds.toFixed(1) + " s";
        const select = make("label", "Select for blind review");
        const input = make("input");
        input.type = "checkbox";
        input.checked = picked.has(clip.id);
        input.addEventListener("change", () => {
          if (input.checked) picked.add(clip.id);
          else picked.delete(clip.id);
          get("start-blind").disabled = picked.size === 0;
        });
        select.prepend(input);
        card.append(make("h2", title), make("p", engineName(clip.engine_key) + " · " +
          clip.duration_seconds.toFixed(1) + " s" + range),
          video("/api/v1/clips/" + encodeURIComponent(clip.id) + "/media", title),
          button("Evaluate", () => openEvaluation(clip)), select);
        clipCards.append(card);
      }
      const visibleGroups = groups.map(group => ({
        ...group, members: group.members.filter(member => ids.has(member.clip_id)),
      })).filter(group => group.members.length > 1);
      if (visibleGroups.length) {
        const list = make("ul");
        for (const group of visibleGroups) {
          const indices = group.members.map(member => shown.findIndex(clip => clip.id === member.clip_id) + 1);
          list.append(make("li", (group.group_type === "exact_duplicate" ? "Byte-identical clips" : "Source-time overlap") +
            " · clips " + indices.join(", ")));
        }
        get("comparison-groups").append(make("h2", "Related clips"), list);
      }
    } catch (error) {
      if (generation === clipsGeneration) get("clip-status").textContent = error.message;
    }
  }
  get("clip-source").addEventListener("change", () => {
    get("clip-job").value = "";
    renderClips();
  });
  get("clip-job").addEventListener("change", renderClips);
  get("refresh-clips").addEventListener("click", renderClips);
  get("start-blind").addEventListener("click", async event => {
    const control = event.currentTarget;
    control.disabled = true;
    try {
      const { body } = await api("/api/v1/review-sessions", jsonRequest("POST", { clip_ids: Array.from(picked) }));
      picked.clear();
      sessionStorage.setItem("clippings-blind-review", body.id);
      clipCards.replaceChildren();
      get("comparison-groups").replaceChildren();
      location.hash = "evaluation";
      showReview(body);
    } catch (error) {
      get("clip-status").textContent = error.message;
      control.disabled = false;
    }
  });
  async function pageChanged() {
    try {
      if (location.hash === "#jobs") await loadJobForm();
      if (location.hash === "#clips") {
        const { body } = await api("/api/v1/sources");
        options(get("clip-source"), body.map(sourceOption));
        await renderClips();
      } else {
        ++clipsGeneration;
        clipCards.replaceChildren();
      }
      const review = sessionStorage.getItem("clippings-blind-review");
      if (location.hash === "#evaluation" && review && !evaluationContent.hasChildNodes()) {
        const { body } = await api("/api/v1/review-sessions/" + encodeURIComponent(review));
        if (location.hash === "#evaluation") showReview(body);
      }
    } catch (error) {
      get(location.hash === "#clips" ? "clip-status" : "evaluation-status").textContent = error.message;
    }
  }
  window.addEventListener("hashchange", pageChanged);
  pageChanged();
})();
