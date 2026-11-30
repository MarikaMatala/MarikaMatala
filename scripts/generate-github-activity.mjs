// Generate self-hosted GitHub profile charts.
const username = "MarikaMatala";
const token = process.env.GITHUB_TOKEN;
if (!token) throw new Error("GITHUB_TOKEN is required.");

const headers = {
  Authorization: `Bearer ${token}`,
  Accept: "application/vnd.github+json",
  "X-GitHub-Api-Version": "2022-11-28",
};

async function graphql(query, variables) {
  const response = await fetch("https://api.github.com/graphql", {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables }),
  });
  const result = await response.json();
  if (!response.ok || result.errors) {
    throw new Error(`GitHub GraphQL request failed: ${JSON.stringify(result.errors || result)}`);
  }
  return result.data;
}

async function rest(path) {
  const response = await fetch(`https://api.github.com${path}`, { headers });
  if (!response.ok) throw new Error(`GitHub API request failed (${response.status}): ${path}`);
  return response.json();
}

function escapeXml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;",
  })[char]);
}

function contributionColor(count) {
  if (count === 0) return "#21262d";
  if (count <= 2) return "#0e4429";
  if (count <= 5) return "#006d32";
  if (count <= 9) return "#26a641";
  return "#39d353";
}

function makeCalendarSvg(weeks, total) {
  const cell = 11;
  const gap = 3;
  const step = cell + gap;
  const left = 42;
  const top = 43;
  const width = left + weeks.length * step + 14;
  const height = 153;
  const months = [];
  let previousMonth = "";
  weeks.forEach((week, index) => {
    const first = week.contributionDays[0];
    if (!first) return;
    const date = new Date(`${first.date}T12:00:00Z`);
    const month = date.toLocaleString("en", { month: "short", timeZone: "UTC" });
    const key = `${date.getUTCFullYear()}-${date.getUTCMonth()}`;
    if (key !== previousMonth) {
      months.push(`<text x="${left + index * step}" y="29" fill="#9da7b3" font-size="10">${month}</text>`);
      previousMonth = key;
    }
  });
  const labels = ["Mon", "Wed", "Fri"].map((label, index) =>
    `<text x="5" y="${top + (index * 2 + 1) * step + 8}" fill="#9da7b3" font-size="9">${label}</text>`
  ).join("");
  const squares = weeks.map((week, weekIndex) =>
    week.contributionDays.map((day) => {
      const date = new Date(`${day.date}T12:00:00Z`);
      const weekday = (date.getUTCDay() + 6) % 7;
      const x = left + weekIndex * step;
      const y = top + weekday * step;
      return `<rect x="${x}" y="${y}" width="${cell}" height="${cell}" rx="2" fill="${contributionColor(day.contributionCount)}"><title>${escapeXml(day.date)}: ${day.contributionCount} contributions</title></rect>`;
    }).join("")
  ).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <rect width="100%" height="100%" rx="8" fill="#0d1117"/>
  <text x="5" y="16" fill="#e6edf3" font-size="12" font-weight="600">Contribution calendar · ${total.toLocaleString("en")} contributions in the past year</text>
  ${months.join("")}${labels}${squares}
  <text x="${left}" y="145" fill="#9da7b3" font-size="9">Less</text>
  ${[0, 1, 2, 3, 4].map((n) => `<rect x="${left + 30 + n * 16}" y="136" width="11" height="11" rx="2" fill="${contributionColor([0, 1, 3, 6, 10][n])}"/>`).join("")}
  <text x="${left + 116}" y="145" fill="#9da7b3" font-size="9">More</text>
</svg>`;
}

function makeActivitySvg(days) {
  const width = 840;
  const height = 230;
  const left = 48;
  const right = 18;
  const top = 40;
  const bottom = 38;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const max = Math.max(1, ...days.map((day) => day.contributionCount));
  const points = days.map((day, index) => {
    const x = left + (index / Math.max(1, days.length - 1)) * plotWidth;
    const y = top + plotHeight - (day.contributionCount / max) * plotHeight;
    return { x, y, day };
  });
  const line = points.map((point) => `${point.x},${point.y}`).join(" ");
  const area = `${left},${top + plotHeight} ${line} ${left + plotWidth},${top + plotHeight}`;
  const grid = [0, 0.5, 1].map((ratio) => {
    const y = top + plotHeight - ratio * plotHeight;
    return `<line x1="${left}" y1="${y}" x2="${width - right}" y2="${y}" stroke="#30363d" stroke-width="1"/><text x="8" y="${y + 4}" fill="#9da7b3" font-size="10">${Math.round(max * ratio)}</text>`;
  }).join("");
  const dots = points.map(({ x, y, day }) =>
    `<circle cx="${x}" cy="${y}" r="3" fill="#79b8b8"><title>${escapeXml(day.date)}: ${day.contributionCount} contributions</title></circle>`
  ).join("");
  const first = days[0]?.date || "";
  const last = days[days.length - 1]?.date || "";
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <rect width="100%" height="100%" rx="8" fill="#0d1117"/>
  <text x="18" y="23" fill="#e6edf3" font-size="13" font-weight="600">GitHub activity · Last 31 days</text>
  ${grid}
  <polygon points="${area}" fill="#cc5500" opacity="0.22"/>
  <polyline points="${line}" fill="none" stroke="#cc5500" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  ${dots}
  <text x="${left}" y="${height - 10}" fill="#9da7b3" font-size="10">${first}</text>
  <text x="${width - right}" y="${height - 10}" fill="#9da7b3" font-size="10" text-anchor="end">${last}</text>
</svg>`;
}

const now = new Date();
const from = new Date(now.getTime() - 365 * 24 * 60 * 60 * 1000);
const contributionData = await graphql(`
  query($login: String!, $from: DateTime!, $to: DateTime!) {
    user(login: $login) {
      contributionsCollection(from: $from, to: $to) {
        contributionCalendar {
          totalContributions
          weeks {
            contributionDays { date contributionCount }
          }
        }
      }
    }
  }
`, { login: username, from: from.toISOString(), to: now.toISOString() });

const calendar = contributionData.user.contributionsCollection.contributionCalendar;
const allDays = calendar.weeks.flatMap((week) => week.contributionDays);
const recentDays = allDays.slice(-31);

const repos = [];
for (let page = 1; page <= 10; page += 1) {
  const batch = await rest(`/users/${username}/repos?type=owner&per_page=100&page=${page}`);
  repos.push(...batch);
  if (batch.length < 100) break;
}
const publicRepos = repos.filter((repo) => !repo.fork && !repo.archived);
const languageTotals = new Map();
for (let index = 0; index < publicRepos.length; index += 10) {
  const batch = publicRepos.slice(index, index + 10);
  const languageMaps = await Promise.all(batch.map((repo) => rest(`/repos/${username}/${repo.name}/languages`)));
  for (const languages of languageMaps) {
    for (const [language, bytes] of Object.entries(languages)) {
      languageTotals.set(language, (languageTotals.get(language) || 0) + bytes);
    }
  }
}
const sortedLanguages = [...languageTotals.entries()].sort((a, b) => b[1] - a[1]);
const totalBytes = sortedLanguages.reduce((sum, [, bytes]) => sum + bytes, 0);
const topLanguages = sortedLanguages.slice(0, 12);
const palette = ["#e34c26", "#3178c6", "#f1e05a", "#563d7c", "#3572a5", "#89e051", "#b07219", "#2b7489", "#4f5d95", "#f34b7d", "#00ADD8", "#dea584"];

function makeLanguagesSvg() {
  const width = 840;
  const rowHeight = 24;
  const top = 58;
  const height = Math.max(130, top + topLanguages.length * rowHeight + 20);
  let offset = 0;
  const rows = topLanguages.map(([name, bytes], index) => {
    const percent = totalBytes ? (bytes / totalBytes) * 100 : 0;
    const barWidth = 320 * percent / 100;
    const y = top + index * rowHeight;
    const color = palette[index % palette.length];
    const row = `<text x="18" y="${y + 13}" fill="#e6edf3" font-size="12">${escapeXml(name)}</text>
      <rect x="190" y="${y}" width="320" height="12" rx="4" fill="#21262d"/>
      <rect x="190" y="${y}" width="${barWidth}" height="12" rx="4" fill="${color}"/>
      <text x="525" y="${y + 11}" fill="#e6edf3" font-size="11">${percent.toFixed(1)}%</text>`;
    offset += percent;
    return row;
  }).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
  <rect width="100%" height="100%" rx="8" fill="#0d1117"/>
  <text x="18" y="25" fill="#e6edf3" font-size="13" font-weight="600">Most used languages · Public repositories</text>
  <text x="18" y="43" fill="#9da7b3" font-size="10">Based on language bytes across ${publicRepos.length} non-fork, non-archived repositories</text>
  ${rows || '<text x="18" y="80" fill="#9da7b3" font-size="12">No public language data available yet.</text>'}
</svg>`;
}

await import("node:fs/promises").then(async ({ mkdir, writeFile }) => {
  await mkdir("assets", { recursive: true });
  await writeFile("assets/github-contributions.svg", makeCalendarSvg(calendar.weeks, calendar.totalContributions));
  await writeFile("assets/github-activity.svg", makeActivitySvg(recentDays));
  await writeFile("assets/github-languages.svg", makeLanguagesSvg());
});
console.log("Generated GitHub contribution, activity, and language charts.");
