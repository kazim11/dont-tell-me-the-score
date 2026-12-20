// Free Cloudflare timer for the highlights updater. Runs on Cloudflare's own cron and asks GitHub to start the "Update data" workflow.
// It holds one secret, GITHUB_TOKEN (a GitHub token limited to this repo's Actions). It reads nothing and stores nothing.
const FULL_RUNS = ['15 7 * * *', '45 15 * * *', '15 19 * * *', '45 23 * * *'];
const URL = 'https://api.github.com/repos/kazim11/dont-tell-me-the-score/actions/workflows/update-data.yml/dispatches';

// A cron with a fixed hour and minute (like '15 7 * * *') is a full run; anything with a step or star (like '*/20 * * * *') is the fast lane.
// This still works if the times in Cloudflare are changed and no longer match the list above.
const isFull = c => FULL_RUNS.includes(c) || /^\d+ \d+ /.test(c);

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(start(env, isFull(event.cron) ? 'full' : 'fast'));
  },
  async fetch() { return new Response('Highlights timer. Nothing to see here.'); },
};

async function start(env, mode) {
  const r = await fetch(URL, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'highlights-timer',
    },
    body: JSON.stringify({ ref: 'main', inputs: { mode } }),
  });
  console.log('GitHub answered', r.status, 'for a', mode, 'run'); // 204 means started
}
