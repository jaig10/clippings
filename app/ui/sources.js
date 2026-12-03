const links = Array.from(document.querySelectorAll("nav a"));
const status = document.querySelector("#status");
const items = document.querySelector("#items");
const empty = document.querySelector("#empty");
const ingestionsList = document.querySelector("#ingestions-list");
const ingestionsEmpty = document.querySelector("#ingestions-empty");
const jobsList = document.querySelector("#jobs-list");
const jobsStatus = document.querySelector("#jobs-status");
let displayedJobs;
let jobTimer;
let ingestionTimer;

function navigate() {
  const target = links.find(link => link.hash === location.hash) || links[0];
  for (const link of links) {
    document.getElementById(link.hash.slice(1)).hidden = link !== target;
    if (link === target) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  clearInterval(jobTimer);
  clearInterval(ingestionTimer);
  if (target.hash === "#jobs") {
    refreshJobs();
    jobTimer = setInterval(refreshJobs, 2000);
  } else if (target.hash === "#sources") {
    refreshIngestions();
    ingestionTimer = setInterval(refreshIngestions, 2000);
  }
}

async function api(url, options) {
  const response = await fetch(url, options);
  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.error?.message || "The request could not be completed.");
  }
  return { body, created: response.status === 201 };
}

async function refresh() {
  const { body: sources } = await api("/api/v1/sources");
  items.replaceChildren();
  empty.hidden = sources.length > 0;
  empty.textContent = "No videos registered yet.";
  for (const source of sources) {
    const row = document.createElement("li");
    const title = document.createElement("strong");
    const metadata = document.createElement("span");
    const hash = document.createElement("code");
    title.textContent = source.original_name;
    metadata.textContent = source.duration_seconds.toFixed(1) + " s · " + source.width + " × " +
      source.height + " · " + source.video_codec + " · " + source.source_type.replace("_", " ");
    hash.textContent = source.sha256;
    hash.title = "SHA-256";
    row.append(title, metadata, hash);
    items.append(row);
  }
}

let lastIngestionHadActive = false;

async function refreshIngestions() {
  try {
    const { body: list } = await api("/api/v1/source-ingestions");
    ingestionsList.replaceChildren();
    ingestionsEmpty.hidden = list.length > 0;
    ingestionsEmpty.textContent = "No YouTube downloads queued yet.";
    let hasActive = false;
    for (const item of list) {
      const row = document.createElement("li");
      const title = document.createElement("strong");
      const meta = document.createElement("span");
      title.textContent = (item.youtube_video_id || item.source_url) + " — " + item.status;
      if (item.source_id) {
        meta.textContent = "Source: " + item.source_id;
      } else if (item.error_message) {
        meta.textContent = item.error_message;
      } else {
        meta.textContent = item.source_url;
      }
      row.append(title, meta);
      if (item.status === "QUEUED" || item.status === "RUNNING") {
        hasActive = true;
        const cancelBtn = document.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.textContent = item.cancel_requested_at ? "Cancelling…" : "Cancel";
        cancelBtn.disabled = Boolean(item.cancel_requested_at);
        cancelBtn.addEventListener("click", async () => {
          cancelBtn.disabled = true;
          try {
            await api("/api/v1/source-ingestions/" + encodeURIComponent(item.id) + "/cancel", { method: "POST" });
            await refreshIngestions();
          } catch (error) {
            status.textContent = error.message;
          }
        });
        row.append(cancelBtn);
      }
      ingestionsList.append(row);
    }
    if (lastIngestionHadActive && !hasActive) {
      await refresh();
    }
    lastIngestionHadActive = hasActive;
  } catch (error) {
    ingestionsEmpty.hidden = false;
    ingestionsEmpty.textContent = error.message;
  }
}

async function refreshJobs() {
  try {
    const { body: jobs } = await api("/api/v1/jobs");
    const snapshot = JSON.stringify(jobs);
    if (snapshot === displayedJobs) return;
    displayedJobs = snapshot;
    jobsList.replaceChildren();
    jobsStatus.textContent = jobs.length ? "" : "No jobs queued yet.";
    for (const job of jobs) {
      const row = document.createElement("li");
      const state = document.createElement("strong");
      const details = document.createElement("span");
      state.textContent = job.mode + " · " + job.status.replaceAll("_", " ");
      if (job.primary_status) state.textContent += " · primary " + job.primary_status.replaceAll("_", " ");
      details.textContent = job.executions.map(item =>
        item.engine_key + " (" + item.role + ") · " + item.status.replaceAll("_", " ") +
        (item.duration_seconds == null ? "" : " · " + item.duration_seconds.toFixed(1) + " s") +
        (item.transcript_source ? " · transcript " + item.transcript_source.replaceAll("_", " ") : "") +
        (item.engine_version ? " · " + item.engine_version.slice(0, 12) : "") +
        (item.error_code ? " · " + item.error_code : "")).join(", ");
      row.append(state, " ", details);
      const actions = document.createElement("div");
      actions.className = "actions";
      const active = ["QUEUED", "PREPARING", "RUNNING", "CANCELLING"].includes(job.status);
      if (active) {
        const cancel = document.createElement("button");
        cancel.textContent = job.cancel_requested_at ? "Cancelling…" : "Cancel job";
        cancel.disabled = Boolean(job.cancel_requested_at);
        cancel.addEventListener("click", () => jobAction(cancel, job.id, "cancel"));
        actions.append(cancel);
      } else if (job.executions.some(item => ["FAILED", "TIMED_OUT", "UNAVAILABLE", "INTERRUPTED",
                                               "PARTIAL_SUCCESS", "CANCEL_UNCONFIRMED"].includes(item.status))) {
        const retry = document.createElement("button");
        retry.textContent = "Retry unfinished attempts";
        retry.addEventListener("click", () => jobAction(retry, job.id, "retry"));
        actions.append(retry);
      }
      row.append(actions);
      jobsList.append(row);
    }
  } catch (error) {
    jobsStatus.textContent = error.message;
  }
}

async function jobAction(button, jobId, action) {
  button.disabled = true;
  try {
    await api("/api/v1/jobs/" + encodeURIComponent(jobId) + "/" + action, { method: "POST" });
    await refreshJobs();
  } catch (error) {
    jobsStatus.textContent = error.message;
    button.disabled = false;
  }
}

function handle(form, submit, pendingText, doneMessage) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    status.textContent = pendingText || "Validating video…";
    try {
      const result = await submit();
      form.reset();
      status.textContent = doneMessage
        ? doneMessage(result)
        : (result.created ? "Video registered." : "This video is already registered.");
      await Promise.all([refresh(), refreshIngestions()]);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}

handle(document.querySelector("#upload"), () => {
  const file = document.querySelector("#video").files[0];
  return api("/api/v1/sources/upload?filename=" + encodeURIComponent(file.name), {
    method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
  });
});

handle(document.querySelector("#register"), () => api("/api/v1/sources/register", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ path: document.querySelector("#path").value }),
}));

handle(
  document.querySelector("#youtube"),
  () => api("/api/v1/sources/youtube", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url: document.querySelector("#youtube-url").value }),
  }),
  "Queueing YouTube download…",
  () => "YouTube download queued.",
);

window.addEventListener("hashchange", navigate);
navigate();
refresh().catch(error => { empty.textContent = error.message; });
