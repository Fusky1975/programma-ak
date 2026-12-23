// Drives the Compose Moves page in a real browser (see ../test_compose_browser.py).
//   node compose_moves.js compose|modify <page url> <json: the values of the codes used>
// "compose" fills orders that need fields the page only makes on demand and saves them; "modify" reopens the saved
// moves, waits until the page has put them back and saves them again. Prints one line of JSON; exit code 3 = no browser.
const { chromium } = require('playwright');

(async () => {
  const [mode, url, codesText] = process.argv.slice(2);
  const codes = JSON.parse(codesText);
  let browser;
  try {
    browser = await chromium.launch();
  } catch (error) {
    console.error(String(error));
    process.exit(3);
  }
  const page = await browser.newPage();
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on('pageerror', (error) => errors.push(String(error)));
  await page.goto(url, { waitUntil: mode === 'modify' ? 'domcontentloaded' : 'load' });
  const result = { errors };

  const field = (name) => page.locator(`[name="${name}"]`);
  const firstChoice = async (name) => {
    await page.waitForFunction((n) => document.querySelector(`[name="${n}"]`)?.options.length > 1, name);
    return field(name).evaluate((select) => select.options[1].value);
  };
  const choose = async (name, value) => field(name).selectOption(String(value));
  const chooseFirst = async (name) => choose(name, await firstChoice(name));

  if (mode === 'compose') {
    result.editorsAtLoad = await page.locator('.compose-nested-plan').count();
    const leader = codes.leader;
    // Hire, with the hired Hero's own orders, and a Hire of his own one level further down
    await choose(`action_${leader}_0`, codes.hire);
    await field(`hire_nested_action_${leader}_0_1`).waitFor();
    await choose(`hire_target_${leader}_0`, codes.hero);
    await choose(`hire_gold_${leader}_0`, 3);
    await choose(`hire_nested_action_${leader}_0_1`, codes.move);
    await chooseFirst(`hire_nested_move_target_${leader}_0_1`);
    await choose(`hire_nested_nsep_tactic_${leader}_0_0`, codes.melee);
    await choose(`hire_nested_action_${leader}_0_2`, codes.hire);
    await choose(`hire_nested_hire_target_${leader}_0_2`, codes.other);
    await choose(`hire_nested_hire_gold_${leader}_0_2`, 2);
    await choose(`hire_nested_hire_nested_action_${leader}_0_2_3`, codes.explore);
    // a plan longer than the rows the page comes with, in a phase and in the standing plan
    await choose(`action_${leader}_1`, codes.challenge);
    await chooseFirst(`challenge_target_${leader}_1`);
    const addTactic = field(`challenge_tactic_${leader}_1_0`).locator('xpath=ancestor::table[1]/following-sibling::button[1]');
    const addSep = field(`sep_tactic_${leader}_0_0`).locator('xpath=ancestor::table[1]/following-sibling::button[1]');
    for (let i = 0; i < 2; i += 1) {
      await addTactic.click();
      await addSep.click();
    }
    for (let slot = 0; slot < 9; slot += 1) {
      await choose(`challenge_tactic_${leader}_1_${slot}`, codes.melee);
      await choose(`sep_tactic_${leader}_0_${slot}`, codes.melee);
    }
  } else {
    result.saveOffAtFirst = await page.locator('#compose-form button[type="submit"]').isDisabled();
    await page.waitForSelector('#compose-form[data-modify-state="done"]', { timeout: 90000 });
    result.missing = Number(await page.locator('#compose-form').getAttribute('data-modify-missing'));
    result.banner = await page.locator('#compose-error').textContent();
  }

  // the answer is read on its way in: a clean save leaves the page at once, and takes the response with it
  let answer;
  const answered = new Promise((resolve) => { answer = resolve; });
  await page.route('**/compose', async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    const response = await route.fetch();
    answer(await response.json());
    await route.fulfill({ response });
  });
  await page.click('#compose-form button[type="submit"]');
  const saved = await answered;
  result.ok = saved.ok;
  result.warnings = saved.warnings;
  console.log(JSON.stringify(result));
  await browser.close();
})().catch((error) => {
  console.error(String(error));
  process.exit(1);
});
