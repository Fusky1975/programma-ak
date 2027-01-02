// The player's move sheet, opened from disk: orders given (typed numbers, a hired hero's own), saved, and opened again.
// Usage: node player_sheet.js <sheet url> <where to save> <codes JSON>
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const [url, saveAs, json] = process.argv.slice(2);
  const codes = JSON.parse(json);
  let browser;
  try {
    browser = await chromium.launch();
  } catch (error) {
    console.error(String(error));
    process.exit(3);
  }
  const errors = [];
  const open = async () => {
    const page = await browser.newPage({ acceptDownloads: true });
    page.on('pageerror', (e) => errors.push(String(e)));
    page.on('request', (r) => { if (/^https?:/.test(r.url())) errors.push('network: ' + r.url()); });
    await page.goto(url);
    return page;
  };
  const page = await open();
  const k = codes.leader;
  const set = (name, value) => page.selectOption(`select[name="${name}"]`, String(value));
  const type = (name, value) => page.fill(`input[name="${name}"]`, String(value));
  await set(`action_${k}_0`, codes.move);
  await type(`move_target_number_${k}_0`, codes.province);
  await set(`action_${k}_1`, codes.hire);
  await type(`hire_target_number_${k}_1`, codes.hero);
  await set(`hire_gold_${k}_1`, 2);
  await page.waitForSelector(`select[name="hire_nested_action_${k}_1_2"]`);
  await set(`hire_nested_action_${k}_1_2`, codes.move);
  await type(`hire_nested_move_target_number_${k}_1_2`, codes.province);
  await set(`action_${k}_2`, codes.challenge);
  await page.fill(`select[name="challenge_target_${k}_2"] + input.player-number`, String(codes.other));
  await set(`challenge_tactic_${k}_2_0`, codes.melee);
  const [download] = await Promise.all([page.waitForEvent('download'), page.click('button[type=submit]')]);
  await download.saveAs(saveAs);

  const again = await open();
  await again.setInputFiles('#player-open', saveAs);
  await again.waitForFunction(() => document.getElementById('compose-form').getAttribute('data-modify-state') === 'done',
    null, { timeout: 90000 });
  const back = await again.evaluate(() => {
    const out = {};
    new FormData(document.getElementById('compose-form')).forEach((v, n) => { out[n] = v; });
    return out;
  });
  const saved = JSON.parse(fs.readFileSync(saveAs, 'utf8').split('\n').slice(1).join('\n')).form;
  console.log(JSON.stringify({
    file: download.suggestedFilename(),
    differ: Object.keys(saved).filter((n) => saved[n] !== back[n]).slice(0, 10),
    missing: await again.getAttribute('#compose-form', 'data-modify-missing'),
    errors,
  }));
  await browser.close();
})();
