const links = Array.from(document.querySelectorAll("nav a"));
const status = document.querySelector("#status");
const items = document.querySelector("#items");
const empty = document.querySelector("#empty");
const jobsList = document.querySelector("#jobs-list");
const jobsStatus = document.querySelector("#jobs-status");
let jobTimer;

function navigate() {
  const target = links.find(link => link.hash === location.hash) || links[0];
  for (const link of links) {
    document.getElementById(link.hash.slice(1)).hidden = link !== target;
    if (link === target) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  clearInterval(jobTimer);
  if (target.hash === "#jobs") {
    refreshJobs();
    jobTimer = setInterval(refreshJobs, 2000);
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

async function refreshJobs() {
  try {
    const { body: jobs } = await api("/api/v1/jobs");
    jobsList.replaceChildren();
    jobsStatus.textContent = jobs.length ? "" : "No jobs queued yet.";
    for (const job of jobs) {
      const row = document.createElement("li");
      const state = document.createElement("strong");
      const details = document.createElement("span");
      state.textContent = job.status.replaceAll("_", " ");
      details.textContent = job.executions.map(item =>
        item.engine_key + " · " + item.status.replaceAll("_", " ")).join(", ");
      row.append(state, " ", details);
      jobsList.append(row);
    }
  } catch (error) {
    jobsStatus.textContent = error.message;
  }
}

function handle(form, submit) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    status.textContent = "Validating video…";
    try {
      const result = await submit();
      form.reset();
      status.textContent = result.created ? "Video registered." : "This video is already registered.";
      await refresh();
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

window.addEventListener("hashchange", navigate);
navigate();
refresh().catch(error => { empty.textContent = error.message; });
